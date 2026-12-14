# incident-triage-agent

[![CI](https://github.com/hellosudharshan/incident-triage-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/hellosudharshan/incident-triage-agent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

An **MCP-based AI agent** that watches application logs and metrics, detects incidents, finds the
likely root cause using runbooks (**RAG**) and sends an alert with a suggested fix. An
**evaluation suite** measures how good its answers are.
 
All data is public ([Loghub](https://github.com/logpai/loghub) log samples) or synthetic.

## The problem

When something breaks in production, an on-call engineer has to look at dashboards, grep logs,
find the right runbook and decide how bad it is, often at 3 a.m. Most of that first pass is
mechanical. This project automates the first pass:

> *"checkout-api error rate jumped to 25% at 11:40 right after release v2.14.0. NullPointerExceptions
> in the logs. Likely a bad deploy, **critical**. Suggested fix: roll back to the previous version."*

## Architecture

```mermaid
flowchart LR
    U[User / scheduler] -->|POST /triage| API[FastAPI<br/>api.py]
    API --> AG[Triage agent<br/>agent.py<br/>MCP client]
    AG <-->|MCP over stdio| S[MCP server<br/>mcp_server.py]

    subgraph S_tools [MCP tools]
      T1[search_logs]
      T2[get_metrics]
      T3[detect_anomalies<br/>rolling z-score]
      T4[search_runbooks<br/>RAG: TF-IDF + FAISS]
      T5[send_alert]
    end
    S --- S_tools

    T1 --- L[(Loghub HDFS/Apache logs<br/>+ injected incident logs)]
    T2 --- M[(Synthetic metrics<br/>cpu, memory, latency, errors)]
    T3 --- M
    T4 --- R[(10 markdown runbooks)]
    T5 --> F[(alerts.jsonl<br/>+ optional webhook)]

    AG -->|evidence + runbooks| LLM{{LLM<br/>Claude or mock}}
    LLM -->|root cause, severity, fix| AG
```

**The triage loop** (`incident_triage/agent.py`), fixed order, one LLM call:

1. **Detect**: `detect_anomalies(service)`. If nothing is anomalous, stop here (no LLM call, no alert).
2. **Gather evidence**: `get_metrics(service, "10m")` and `search_logs("error|exception|...", "30m")`,
   with log lines grouped into patterns (numbers replaced by `N`).
3. **Retrieve**: turn the evidence into a question and call `search_runbooks(question, k=3)`.
4. **Decide**: the LLM gets the evidence + the 3 runbooks and returns JSON:
   `root_cause`, `severity`, `summary`, `suggested_fix`, `confidence`.
5. **Alert**: `send_alert(severity, summary, suggested_fix)`.

Why a fixed loop instead of letting the LLM choose tools freely? It is predictable, cheap (one LLM
call per incident, zero for healthy services) and easy to test and evaluate. The tools are still
exposed over MCP, so any MCP client (Claude Desktop, an IDE, another agent) can use them directly.

## Demo

```bash
curl -s -X POST localhost:8000/triage -H 'Content-Type: application/json' \
  -d '{"service": "hdfs-datanode", "scenario": "s07"}'
```

Output (real output in mock mode, shortened):

```json
{
  "service": "hdfs-datanode",
  "anomalies": [{"metric": "error_rate_pct", "direction": "up", "z_score": 194.3,
                 "baseline_mean": 0.5, "recent_mean": 31.27, "started_at": "2026-01-15T11:40:00"}],
  "root_cause": "disk_full",
  "severity": "critical",
  "summary": "hdfs-datanode: error_rate_pct up (z=194.3). Most likely cause: Disk full.",
  "suggested_fix": "Free space now: delete or compress old logs and temp files, then expand the volume or add capacity. For storage nodes, rebalance data to nodes with free space.",
  "log_patterns": [
    {"pattern": "disk usage on /data at N%, NMB free", "count": 24},
    {"pattern": "failed to write block file to /data/diskN: No space left on device", "count": 23}
  ],
  "retrieved_runbooks": [{"runbook_id": "disk_full", "score": 0.504},
                         {"runbook_id": "bad_deploy", "score": 0.062},
                         {"runbook_id": "traffic_spike", "score": 0.05}],
  "alert_sent": true,
  "llm_provider": "mock",
  "latency_ms": 2282
}
```

`GET /alerts` then returns the alert, and `GET /health` shows the configured provider and model.
You can also run the agent from the command line:
`python -m incident_triage.agent --service checkout-api --scenario s05`.

## Run it in 3 commands

```bash
git clone https://github.com/hellosudharshan/incident-triage-agent && cd incident-triage-agent
pip install -r requirements.txt        # Python 3.12+
make run                               # API on http://localhost:8000 (docs at /docs)
```

Or with Docker: `docker compose up --build`.

Other commands: `make test` (pytest), `make eval` (evaluation, writes `eval/results.md`), `make lint`.

**Using Claude instead of the mock:** `cp .env.example .env`, set `LLM_PROVIDER=anthropic` and
add your own `ANTHROPIC_API_KEY` in `.env` (never committed). The model comes from `LLM_MODEL`
(default `claude-sonnet-5-5`).

## Evaluation

The golden set (`eval/golden_set.yaml`) has **18 scenarios**: 15 incidents across 10 root-cause
types (some at low intensity, some on top of noisy real Loghub logs) and 3 healthy services
to measure false alerts. Expected labels were written from the incident design and the severity
policy before looking at the agent's answers.

Latest measured results (`make eval`, **mock provider**, from [`eval/results.md`](eval/results.md)):

| Metric | Value |
|---|---|
| Root-cause accuracy | 100% (18/18) |
| Severity accuracy | 94% (17/18) |
| Retrieval hit-rate@1 | 100% |
| Retrieval hit-rate@3 | 100% |
| Detection recall | 100% (15/15) |
| False alerts on healthy services | 0 / 3 |
| Average latency per triage | 2034 ms |
| p95 latency per triage | 2214 ms |

**How to read these numbers honestly:**

- They are high because the benchmark is **easy**: the incidents are synthetic, each has a
  distinct log signature, and I wrote both the incident log lines and the runbooks, so they share
  vocabulary. They show the pipeline works end to end, not that it would score 100% on real incidents.
- The one miss is real: **s09 (CPU saturation)** was rated `medium` instead of `high`. The latency
  ratio compares the last 10 minutes with the "previous hour", and that previous hour already
  contains 10 minutes of the incident, so the ratio came out below 3x. Same lesson as the anomaly
  detector (see design notes): baselines must not overlap the incident.
- Numbers for `LLM_PROVIDER=anthropic` are **not reported yet** because they need an API key.
  Run `LLM_PROVIDER=anthropic make eval` to measure them.
- Latency is ~2 s per triage, mostly from starting the MCP server subprocess and importing
  scikit-learn/FAISS. A long-running MCP server would remove most of it.

CI runs the eval in mock mode on every push and **fails the build if root-cause accuracy drops
below 90%**, so the eval works as a regression test.

## Design notes

- **Anomaly detection**: rolling z-score, last 10 minutes vs. a 60-minute baseline that ends
  30 minutes earlier, `|z| >= 3`. The first version used the hour right before the recent
  window and **missed the slow memory leak**: the leak's ramp was inside the baseline, inflated
  its standard deviation and hid itself. The 30-minute gap fixed it; `tests/test_anomaly.py`
  has a regression test for it.
- **RAG**: runbooks are split by `##` section, embedded with TF-IDF (local, deterministic, no
  model download, which keeps CI fast) and stored in a FAISS inner-product index (cosine
  similarity on normalised vectors). Results are de-duplicated per runbook.
- **Mock LLM**: rules, not a fake. It picks the top retrieved runbook and applies the severity
  policy to the metrics. It gives a baseline the real LLM has to beat.
- **Severity policy**: critical = error rate >= 20%; high = error rate >= 5% or p95 latency >= 3x;
  medium = resource anomaly without an outage; none = no incident.

## Project layout

```
incident_triage/
  config.py       settings from environment variables / .env
  data.py         Loghub loader + synthetic metrics generator + incident injection
  anomaly.py      rolling z-score detector
  rag.py          runbook chunking, TF-IDF embeddings, FAISS index, search
  tools.py        tool logic as plain functions (easy to test)
  mcp_server.py   exposes the tools over MCP (official Python SDK v2)
  llm.py          decision step: Anthropic or mock, severity policy
  agent.py        MCP client running the triage loop
  api.py          FastAPI: /triage, /alerts, /health
data/             Loghub samples + scenarios.yaml (the synthetic "worlds")
runbooks/         10 markdown runbooks
eval/             golden set, eval runner, results.md
tests/            pytest: data, anomaly, tools, RAG, MCP protocol, LLM, agent, API
```

## Tech stack

Python 3.12 · MCP Python SDK (v2) · Anthropic API (Claude) · FastAPI · FAISS · scikit-learn ·
NumPy · pytest · ruff · Docker · GitHub Actions

## Limitations

- Synthetic incidents with clean, distinct signatures; real incidents are messier and often overlap.
- One service and one incident at a time; no correlation across services (e.g. a database
  incident showing up in three APIs).
- TF-IDF retrieval only matches words; it would miss a runbook that describes the same problem
  with different words.
- Detection needs a metric anomaly; an incident visible only in logs is not detected.
- No alert de-duplication or rate limiting, so a long incident would alert on every run.
- The Claude path is unit-tested with a fake client but has no measured eval numbers yet.

## Next steps

- Measure the Claude provider on the golden set and compare it with the mock baseline.
- Harder eval: overlapping incidents, red herrings, runbooks written by someone else, and real
  incident write-ups.
- Neural embeddings (e.g. sentence-transformers) and a check of hit-rate vs. TF-IDF.
- Use a clean baseline window for the severity latency ratio (fixes s09).
- Alert de-duplication, a long-running MCP server over HTTP, and real data sources
  (Prometheus, Loki/Elasticsearch) behind the same tool interfaces.

## Data credits

Log samples (`data/logs/HDFS_2k.log`, `data/logs/Apache_2k.log`) come from
[Loghub](https://github.com/logpai/loghub) (Zhu et al., *Loghub: A Large Collection of System Log
Datasets for AI-driven Log Analytics*, ISSRE 2023). Metrics and incident log lines are synthetic.

## License

[MIT](LICENSE)
