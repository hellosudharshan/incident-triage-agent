"""The tool logic, as plain Python functions over a World.

mcp_server.py exposes these over MCP. Keeping the logic here means the tests
can call the functions directly without starting an MCP server.
"""

import json
import re
from datetime import datetime, timedelta

import httpx

from incident_triage import anomaly, config
from incident_triage.data import World


def parse_window(window: str) -> int:
    """'30m' -> 30, '2h' -> 120 (minutes)."""
    match = re.fullmatch(r"(\d+)\s*([mh])", window.strip().lower())
    if not match:
        raise ValueError(f"window must look like '30m' or '2h', got {window!r}")
    value, unit = int(match.group(1)), match.group(2)
    return value * 60 if unit == "h" else value


def search_logs(world: World, query: str, time_range: str = "30m",
                service: str | None = None, limit: int = 20) -> dict:
    """Case-insensitive regex search over logs in the last `time_range`. Newest first."""
    since = world.now - timedelta(minutes=parse_window(time_range))
    pattern = re.compile(query, re.IGNORECASE)
    hits = [
        r for r in world.logs
        if r["ts"] >= since
        and (service is None or r["service"] == service)
        and (pattern.search(r["message"]) or pattern.fullmatch(r["level"]))
    ]
    hits.reverse()
    return {
        "total_matches": len(hits),
        "lines": [{**r, "ts": r["ts"].isoformat()} for r in hits[:limit]],
    }


def get_metrics(world: World, service: str, window: str = "30m") -> dict:
    """Summary of each metric over the window, compared with the hour before it."""
    if service not in world.metrics:
        raise ValueError(f"unknown service {service!r}; known: {sorted(world.metrics)}")
    n = parse_window(window)
    summary = {}
    for name, values in world.metrics[service].items():
        recent, before = values[-n:], values[-(n + 60) : -n]
        summary[name] = {
            "current": round(float(values[-1]), 2),
            "window_mean": round(float(recent.mean()), 2),
            "window_max": round(float(recent.max()), 2),
            "previous_hour_mean": round(float(before.mean()), 2) if len(before) else None,
        }
    return {"service": service, "window": window, "metrics": summary}


def detect_anomalies(world: World, service: str) -> dict:
    if service not in world.metrics:
        raise ValueError(f"unknown service {service!r}; known: {sorted(world.metrics)}")
    found = anomaly.detect(world.metrics[service])
    for a in found:
        idx = a.pop("start_index")
        a["started_at"] = world.timestamps[idx].isoformat() if idx is not None else None
    method = "rolling z-score (last 10m vs a 60m baseline ending 30m earlier, |z|>=3)"
    return {"service": service, "method": method, "anomalies": found}


def send_alert(severity: str, summary: str, suggested_fix: str,
               service: str | None = None) -> dict:
    """Append the alert to a JSON-lines file and optionally POST it to a webhook."""
    alert = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "service": service,
        "severity": severity,
        "summary": summary,
        "suggested_fix": suggested_fix,
    }
    path = config.alerts_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(alert) + "\n")

    webhook = config.webhook_url()
    delivered = None
    if webhook:
        try:
            response = httpx.post(webhook, json={"text": f"[{severity}] {summary}", **alert},
                                  timeout=5)
            delivered = response.status_code < 300
        except httpx.HTTPError:
            delivered = False
    return {"stored": str(path), "webhook_delivered": delivered, "alert": alert}
