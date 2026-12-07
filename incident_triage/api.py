"""HTTP API around the agent.

POST /triage  {"service": "checkout-api", "scenario": "s05"}  -> triage result (JSON)
GET  /alerts  -> most recent alerts written by the send_alert tool
GET  /health  -> liveness + which LLM provider/model is configured
"""

import json

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from incident_triage import agent, config
from incident_triage.data import SERVICES, load_scenarios

app = FastAPI(title="incident-triage-agent", version="0.1.0")


class TriageRequest(BaseModel):
    service: str
    scenario: str | None = None  # defaults to the SCENARIO env var


@app.get("/health")
def health():
    return {"status": "ok", "llm_provider": config.llm_provider(), "llm_model": config.llm_model()}


@app.post("/triage")
async def triage(request: TriageRequest):
    if request.service not in SERVICES:
        raise HTTPException(400, f"unknown service; choose one of {SERVICES}")
    if request.scenario and request.scenario not in load_scenarios():
        raise HTTPException(404, f"unknown scenario {request.scenario!r}")
    return await agent.triage(request.service, request.scenario)


@app.get("/alerts")
def alerts(limit: int = 20):
    path = config.alerts_file()
    if not path.exists():
        return {"alerts": []}
    lines = path.read_text().splitlines()[-limit:]
    return {"alerts": [json.loads(line) for line in reversed(lines)]}
