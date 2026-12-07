"""Builds the 'world' the agent observes: logs + metrics for one scenario.

- Background logs: real public samples from Loghub (HDFS and Apache) for the
  `hdfs-datanode` and `web-frontend` services, plus generated access logs for
  the other (synthetic) services.
- Metrics: a synthetic generator (cpu_pct, memory_pct, latency_p95_ms,
  error_rate_pct) at 1-minute resolution for the last 120 minutes.
- Incidents: a scenario can inject an incident into one service. This changes
  its metrics from `start_minute` onwards and adds matching log lines.

Everything is seeded, so the same scenario always produces the same data.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np
import yaml

from incident_triage import config

NOW = datetime(2026, 1, 15, 12, 0, 0)  # fixed "current time" so runs are reproducible
MINUTES = 120
METRICS = ["cpu_pct", "memory_pct", "latency_p95_ms", "error_rate_pct"]

SERVICES = [
    "checkout-api",
    "payments-api",
    "auth-service",
    "search-api",
    "inventory-api",
    "web-frontend",  # background logs from Loghub Apache
    "hdfs-datanode",  # background logs from Loghub HDFS
]

BASELINE = {"cpu_pct": 35.0, "memory_pct": 55.0, "latency_p95_ms": 120.0, "error_rate_pct": 0.5}
NOISE = {"cpu_pct": 3.0, "memory_pct": 1.0, "latency_p95_ms": 8.0, "error_rate_pct": 0.15}

# What each incident type does at intensity 1.0: target metric values and log lines.
INCIDENTS = {
    "memory_leak": {
        "targets": {"memory_pct": 93.0, "latency_p95_ms": 160.0},
        "ramp": "linear",  # grows slowly over the whole incident
        "logs": [
            ("WARN", "GC overhead high: {n}% of time spent in garbage collection"),
            ("WARN", "heap usage {n}% after full GC, old generation not reclaimed"),
            ("ERROR", "java.lang.OutOfMemoryError: Java heap space"),
        ],
    },
    "pod_crashloop": {
        "targets": {"error_rate_pct": 15.0, "cpu_pct": 20.0},
        "logs": [
            ("ERROR", "Back-off restarting failed container {svc} in pod {svc}-7d9f{n}"),
            ("ERROR", "container {svc} exited with code 1, restart count {n}"),
            ("WARN", "Readiness probe failed: connection refused on :8080/healthz"),
        ],
    },
    "cpu_saturation": {
        "targets": {"cpu_pct": 97.0, "latency_p95_ms": 420.0, "error_rate_pct": 2.0},
        "logs": [
            ("WARN", "worker thread pool exhausted, queue size {n}"),
            ("WARN", "request processing took {n}00ms, exceeds 2000ms budget"),
            ("ERROR", "CPU throttling detected for container {svc}"),
        ],
    },
    "traffic_spike": {
        "targets": {"cpu_pct": 85.0, "latency_p95_ms": 380.0, "error_rate_pct": 9.0},
        "logs": [
            ("WARN", "request rate {n}x above normal for /api/v1/login"),
            ("ERROR", "429 Too Many Requests: rate limit exceeded for client 10.0.{n}.7"),
            ("WARN", "autoscaler: desired replicas {n} exceeds max replicas 10"),
        ],
    },
    "disk_full": {
        "targets": {"error_rate_pct": 30.0},
        "logs": [
            ("ERROR", "java.io.IOException: No space left on device"),
            ("ERROR", "failed to write block file to /data/disk{n}: No space left on device"),
            ("WARN", "disk usage on /data at 99%, {n}MB free"),
        ],
    },
    "db_pool_exhausted": {
        "targets": {"latency_p95_ms": 950.0, "error_rate_pct": 12.0},
        "logs": [
            ("ERROR", "Timeout waiting for connection from pool after 30000ms"),
            ("WARN", "db pool stats: active=50 idle=0 waiting={n}"),
            ("ERROR", "SQLTransientConnectionException: Connection is not available"),
        ],
    },
    "bad_deploy": {
        "targets": {"error_rate_pct": 25.0, "latency_p95_ms": 150.0},
        "start_log": ("INFO", "Deployment completed: {svc} version v2.14.0 (previous v2.13.4)"),
        "logs": [
            ("ERROR", "NullPointerException at OrderService.applyDiscount (OrderService.java:{n})"),
            ("ERROR", "HTTP 500 Internal Server Error on POST /api/v1/orders"),
            ("ERROR", "unhandled exception in request handler, release v2.14.0"),
        ],
    },
    "dependency_outage": {
        "targets": {"latency_p95_ms": 720.0, "error_rate_pct": 16.0},
        "logs": [
            ("ERROR", "upstream request to payment-gateway failed: 503 Service Unavailable"),
            ("WARN", "circuit breaker OPEN for downstream payment-gateway after {n} failures"),
            ("ERROR", "timeout after 5000ms calling downstream dependency payment-gateway"),
        ],
    },
    "cert_expired": {
        "targets": {"error_rate_pct": 60.0},
        "logs": [
            ("ERROR", "SSL handshake failed: certificate has expired"),
            ("ERROR", "x509: certificate has expired or is not yet valid"),
            ("WARN", "TLS certificate for api.example.com expired {n} minutes ago"),
        ],
    },
    "dns_failure": {
        "targets": {"error_rate_pct": 40.0, "latency_p95_ms": 300.0},
        "logs": [
            ("ERROR", "getaddrinfo ENOTFOUND inventory.internal"),
            ("ERROR", "Temporary failure in name resolution for db.internal"),
            ("WARN", "DNS lookup for cache.internal timed out after {n}ms"),
        ],
    },
}


@dataclass
class World:
    """Everything the MCP tools can see for one scenario."""

    scenario_id: str
    now: datetime
    timestamps: list[datetime]
    metrics: dict[str, dict[str, np.ndarray]]  # service -> metric -> values
    logs: list[dict] = field(default_factory=list)  # {ts, service, level, message}


def load_scenarios() -> dict[str, dict]:
    with open(config.DATA_DIR / "scenarios.yaml") as f:
        return {s["id"]: s for s in yaml.safe_load(f)["scenarios"]}


# ---------- background logs ----------


def _read_loghub_hdfs() -> list[tuple[str, str]]:
    """'081109 203615 148 INFO dfs.DataNode: msg' -> (level, message)."""
    lines = []
    for line in (config.DATA_DIR / "logs" / "HDFS_2k.log").read_text().splitlines():
        parts = line.split(" ", 4)
        if len(parts) == 5:
            lines.append((parts[3], parts[4]))
    return lines


def _read_loghub_apache() -> list[tuple[str, str]]:
    """'[Sun Dec 04 04:47:44 2005] [error] msg' -> (level, message)."""
    lines = []
    for line in (config.DATA_DIR / "logs" / "Apache_2k.log").read_text().splitlines():
        try:
            _, rest = line.split("] [", 1)
            level, message = rest.split("] ", 1)
        except ValueError:
            continue
        level = {"notice": "INFO", "error": "ERROR", "warn": "WARN"}.get(level, level.upper())
        lines.append((level, message))
    return lines


def _synthetic_access_logs(rng: np.random.Generator, n: int) -> list[tuple[str, str]]:
    paths = ["/api/v1/orders", "/api/v1/cart", "/api/v1/users/me", "/api/v1/search", "/healthz"]
    lines = []
    for _ in range(n):
        if rng.random() < 0.03:  # a little benign noise
            lines.append(("WARN", f"slow query on table orders took {rng.integers(250, 400)}ms"))
        else:
            path = paths[rng.integers(len(paths))]
            lines.append(("INFO", f"GET {path} 200 {rng.integers(20, 110)}ms"))
    return lines


def _background_logs(service: str, rng: np.random.Generator, timestamps) -> list[dict]:
    if service == "hdfs-datanode":
        source = _read_loghub_hdfs()
    elif service == "web-frontend":
        source = _read_loghub_apache()
    else:
        source = _synthetic_access_logs(rng, 600)
    # Spread the (re-timestamped) lines evenly over the 120-minute window.
    step = len(source) / len(timestamps)
    logs = []
    for i, (level, message) in enumerate(source):
        minute = min(int(i / step), len(timestamps) - 1)
        ts = timestamps[minute] + timedelta(seconds=int(rng.integers(0, 60)))
        logs.append({"ts": ts, "service": service, "level": level, "message": message})
    return logs


# ---------- metrics + incident injection ----------


def _baseline_metrics(rng: np.random.Generator) -> dict[str, np.ndarray]:
    return {m: BASELINE[m] + rng.normal(0, NOISE[m], MINUTES) for m in METRICS}


def _inject(series, incident, intensity, start, rng):
    """Move metrics from baseline towards the incident's targets, starting at `start`."""
    spec = INCIDENTS[incident]
    for metric, target in spec["targets"].items():
        delta = (target - BASELINE[metric]) * intensity
        n = MINUTES - start
        if spec.get("ramp") == "linear":
            shape = np.linspace(0, 1, n)
        else:  # reaches full effect within ~3 minutes
            shape = np.minimum(np.arange(1, n + 1) / 3, 1.0)
        bump = delta * shape + rng.normal(0, abs(delta) * 0.05 + 1e-9, n)
        series[metric][start:] += bump


def _incident_logs(service, incident, intensity, start, timestamps, rng) -> list[dict]:
    spec = INCIDENTS[incident]
    logs = []
    if "start_log" in spec:
        level, msg = spec["start_log"]
        logs.append({"ts": timestamps[start] - timedelta(seconds=30), "service": service,
                     "level": level, "message": msg.format(svc=service, n=0)})
    per_minute = max(1, round(3 * intensity))
    for minute in range(start, MINUTES):
        for _ in range(per_minute):
            level, template = spec["logs"][rng.integers(len(spec["logs"]))]
            ts = timestamps[minute] + timedelta(seconds=int(rng.integers(0, 60)))
            message = template.format(svc=service, n=int(rng.integers(2, 99)))
            logs.append({"ts": ts, "service": service, "level": level, "message": message})
    return logs


def build_world(scenario_id: str) -> World:
    scenario = load_scenarios()[scenario_id]
    rng = np.random.default_rng(scenario.get("seed", 42))
    timestamps = [NOW - timedelta(minutes=MINUTES - i) for i in range(MINUTES)]

    metrics, logs = {}, []
    for service in SERVICES:
        metrics[service] = _baseline_metrics(rng)
        logs += _background_logs(service, rng, timestamps)

    inc = scenario.get("incident")
    if inc:
        service, kind = inc["service"], inc["type"]
        intensity, start = inc.get("intensity", 1.0), inc.get("start_minute", 100)
        _inject(metrics[service], kind, intensity, start, rng)
        logs += _incident_logs(service, kind, intensity, start, timestamps, rng)

    for series in metrics.values():  # keep values physically sensible
        for m in METRICS:
            series[m] = np.clip(series[m], 0, 100 if m != "latency_p95_ms" else None)

    logs.sort(key=lambda r: r["ts"])
    return World(scenario_id, NOW, timestamps, metrics, logs)
