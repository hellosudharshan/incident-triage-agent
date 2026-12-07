"""The reasoning step: given the evidence, decide root cause, severity and fix.

Two providers, chosen with LLM_PROVIDER:
- "anthropic": asks Claude (model from LLM_MODEL) to return JSON.
- "mock": deterministic rules, no network. Used by tests, CI and the default eval.
  It picks the top retrieved runbook as the root cause and applies the severity
  policy below to the metrics. It is a baseline, not a fake: its numbers are
  real measurements of retrieval + rules.
"""

import json
import re

from incident_triage import config

SEVERITIES = ["none", "low", "medium", "high", "critical"]

SEVERITY_POLICY = """Severity policy (use the 10-minute window metrics):
- critical: user-facing outage, error_rate_pct >= 20
- high: significant degradation, error_rate_pct >= 5 OR latency_p95_ms >= 3x the previous hour
- medium: anomaly in resources (cpu/memory) or smaller degradation, no outage yet
- low: minor anomaly with no user impact expected
- none: no incident"""

SYSTEM_PROMPT = f"""You are an SRE incident triage assistant. You get evidence about one
service: metric anomalies, metric summaries, recent error/warning log lines (grouped), and
the most relevant runbooks. Decide the most likely root cause, the severity and a concrete
suggested fix. The root cause must be one of the given runbook ids, or "none" if there is no
incident. Base your answer only on the evidence.

{SEVERITY_POLICY}

Reply with ONLY a JSON object with these keys:
{{"root_cause": "<runbook id or none>", "severity": "<none|low|medium|high|critical>",
  "summary": "<one or two sentences>", "suggested_fix": "<concrete next action>",
  "confidence": <0.0-1.0>}}"""


def severity_from_metrics(metrics: dict) -> str:
    """The severity policy as code (used by the mock provider)."""
    err = metrics["error_rate_pct"]["window_mean"]
    lat = metrics["latency_p95_ms"]
    lat_ratio = lat["window_mean"] / max(lat["previous_hour_mean"] or 1, 1e-6)
    if err >= 20:
        return "critical"
    if err >= 5 or lat_ratio >= 3:
        return "high"
    return "medium"


def mock_decide(evidence: dict) -> dict:
    top = evidence["runbooks"][0]
    metrics = evidence["metrics"]["metrics"]
    changes = ", ".join(f"{a['metric']} {a['direction']} (z={a['z_score']})"
                        for a in evidence["anomalies"])
    return {
        "root_cause": top["runbook_id"],
        "severity": severity_from_metrics(metrics),
        "summary": f"{evidence['service']}: {changes}. Most likely cause: {top['title']}.",
        "suggested_fix": top["mitigation"],
        "confidence": top["score"],  # mock: cosine similarity of the top runbook
    }


def _parse_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)  # tolerate ```json fences or extra text
    if not match:
        raise ValueError(f"LLM did not return JSON: {text[:200]}")
    return json.loads(match.group(0))


def anthropic_decide(evidence: dict) -> dict:
    import anthropic  # imported here so mock mode never needs the package configured

    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    response = client.messages.create(
        model=config.llm_model(),
        max_tokens=600,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": json.dumps(evidence, indent=1, default=str)}],
    )
    decision = _parse_json(response.content[0].text)
    allowed = {r["runbook_id"] for r in evidence["runbooks"]} | {"none"}
    if decision.get("root_cause") not in allowed:
        decision["root_cause"] = "unknown"
    if decision.get("severity") not in SEVERITIES:
        decision["severity"] = "medium"
    decision["usage"] = {"input_tokens": response.usage.input_tokens,
                         "output_tokens": response.usage.output_tokens}
    return decision


def decide(evidence: dict) -> dict:
    provider = config.llm_provider()
    if provider == "mock":
        return mock_decide(evidence)
    if provider == "anthropic":
        return anthropic_decide(evidence)
    raise ValueError(f"Unknown LLM_PROVIDER {provider!r} (use 'mock' or 'anthropic')")
