from fastapi.testclient import TestClient

from incident_triage.api import app

client = TestClient(app)


def test_health():
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["llm_provider"] == "mock"


def test_triage_then_alerts():
    assert client.get("/alerts").json() == {"alerts": []}
    response = client.post("/triage", json={"service": "hdfs-datanode", "scenario": "s07"})
    assert response.status_code == 200
    assert response.json()["root_cause"] == "disk_full"
    [alert] = client.get("/alerts").json()["alerts"]
    assert alert["service"] == "hdfs-datanode"


def test_triage_validates_input():
    assert client.post("/triage", json={"service": "nope"}).status_code == 400
    bad = {"service": "checkout-api", "scenario": "s99"}
    assert client.post("/triage", json=bad).status_code == 404
