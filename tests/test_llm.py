"""The Anthropic path is tested with a fake client, so no API key is needed."""

from types import SimpleNamespace

import anthropic

from incident_triage import llm

EVIDENCE = {
    "service": "checkout-api",
    "anomalies": [{"metric": "error_rate_pct", "direction": "up", "z_score": 50}],
    "metrics": {"metrics": {"error_rate_pct": {"window_mean": 25.0},
                            "latency_p95_ms": {"window_mean": 130, "previous_hour_mean": 120}}},
    "log_patterns": [],
    "runbooks": [{"runbook_id": "bad_deploy", "title": "Bad deploy", "score": 0.3,
                  "mitigation": "Roll back."}],
}


class FakeClient:
    reply = ""

    def __init__(self, *args, **kwargs):
        self.messages = self

    def create(self, **kwargs):
        FakeClient.last_kwargs = kwargs
        return SimpleNamespace(content=[SimpleNamespace(text=FakeClient.reply)],
                               usage=SimpleNamespace(input_tokens=900, output_tokens=80))


def test_severity_policy():
    m = EVIDENCE["metrics"]["metrics"]
    assert llm.severity_from_metrics(m) == "critical"
    m2 = {"error_rate_pct": {"window_mean": 1.0},
          "latency_p95_ms": {"window_mean": 400, "previous_hour_mean": 120}}
    assert llm.severity_from_metrics(m2) == "high"


def test_mock_uses_top_runbook():
    decision = llm.mock_decide(EVIDENCE)
    assert decision["root_cause"] == "bad_deploy" and decision["suggested_fix"] == "Roll back."


def test_anthropic_parses_fenced_json_and_uses_model_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("LLM_MODEL", "claude-test-model")
    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    FakeClient.reply = ('```json\n{"root_cause": "bad_deploy", "severity": "critical", '
                        '"summary": "s", "suggested_fix": "f", "confidence": 0.9}\n```')
    decision = llm.decide(EVIDENCE)
    assert decision["root_cause"] == "bad_deploy" and decision["usage"]["input_tokens"] == 900
    assert FakeClient.last_kwargs["model"] == "claude-test-model"


def test_anthropic_answer_outside_runbooks_is_marked_unknown(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    FakeClient.reply = '{"root_cause": "aliens", "severity": "apocalyptic", "summary": "", ' \
                       '"suggested_fix": "", "confidence": 1}'
    decision = llm.decide(EVIDENCE)
    assert decision["root_cause"] == "unknown" and decision["severity"] == "medium"
