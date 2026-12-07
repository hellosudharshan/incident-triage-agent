import asyncio

from incident_triage import agent


def test_triage_finds_bad_deploy_and_alerts():
    result = asyncio.run(agent.triage("checkout-api", "s05"))
    assert result["root_cause"] == "bad_deploy"
    assert result["severity"] == "critical"
    assert result["alert_sent"] is True
    assert result["retrieved_runbooks"][0]["runbook_id"] == "bad_deploy"


def test_healthy_service_stops_early_without_llm():
    result = asyncio.run(agent.triage("checkout-api", "s17"))
    assert result["severity"] == "none"
    assert result["llm_called"] is False and result["alert_sent"] is False


def test_group_log_lines_merges_numbers():
    lines = [{"message": "timeout after 5000ms"}, {"message": "timeout after 3000ms"},
             {"message": "disk full"}]
    assert agent.group_log_lines(lines)[0] == {"pattern": "timeout after Nms", "count": 2}
