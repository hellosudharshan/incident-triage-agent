import json

import pytest

from incident_triage import tools
from incident_triage.data import build_world


@pytest.fixture(scope="module")
def world():
    return build_world("s07")  # disk full on hdfs-datanode


def test_parse_window():
    assert tools.parse_window("15m") == 15
    assert tools.parse_window("2h") == 120
    with pytest.raises(ValueError):
        tools.parse_window("yesterday")


def test_search_logs_regex_service_and_time_filter(world):
    result = tools.search_logs(world, "no space left", "15m", "hdfs-datanode", limit=5)
    assert result["total_matches"] > 5
    assert len(result["lines"]) == 5
    assert all("No space left" in line["message"] for line in result["lines"])
    # The incident started 20 minutes ago, so nothing matches in a window before it.
    assert tools.search_logs(world, "no space left", "1h", "web-frontend")["total_matches"] == 0


def test_get_metrics_shows_incident_vs_previous_hour(world):
    err = tools.get_metrics(world, "hdfs-datanode", "10m")["metrics"]["error_rate_pct"]
    assert err["window_mean"] > 20 > err["previous_hour_mean"]


def test_unknown_service_raises(world):
    with pytest.raises(ValueError):
        tools.get_metrics(world, "nope")


def test_detect_anomalies(world):
    found = tools.detect_anomalies(world, "hdfs-datanode")["anomalies"]
    assert found[0]["metric"] == "error_rate_pct"
    assert found[0]["started_at"].startswith("2026-01-15T11:4")
    assert tools.detect_anomalies(world, "checkout-api")["anomalies"] == []


def test_send_alert_appends_json_line(tmp_path):
    tools.send_alert("high", "disk full", "free space", service="hdfs-datanode")
    tools.send_alert("low", "second", "n/a")
    lines = (tmp_path / "alerts.jsonl").read_text().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["severity"] == "high"
