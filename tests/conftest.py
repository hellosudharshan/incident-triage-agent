import pytest


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Every test writes alerts to its own temp file and uses the offline mock LLM."""
    monkeypatch.setenv("ALERTS_FILE", str(tmp_path / "alerts.jsonl"))
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.delenv("ALERT_WEBHOOK_URL", raising=False)
