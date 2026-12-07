"""The triage agent: an MCP client that runs a fixed loop over the server's tools.

    detect -> gather evidence -> retrieve runbooks -> decide (LLM) -> alert

The order of steps is fixed in code (predictable, cheap, easy to test). The LLM is
used for the one step that needs judgement: reading the evidence and deciding the
root cause, severity and fix. If no anomaly is detected we stop early and never
call the LLM, which keeps cost near zero for healthy services.

CLI:  python -m incident_triage.agent --service checkout-api --scenario s05
"""

import argparse
import asyncio
import json
import os
import re
import sys
import time
from collections import Counter

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from incident_triage import config, llm

METRIC_WORDS = {"cpu_pct": "CPU usage", "memory_pct": "memory usage",
                "latency_p95_ms": "latency", "error_rate_pct": "error rate"}
LOG_QUERY = "error|exception|fail|timeout|refused|warn|denied|killed"


def group_log_lines(lines: list[dict], top: int = 5) -> list[dict]:
    """Group similar messages by replacing numbers with N, most frequent first."""
    counts = Counter(re.sub(r"\d+", "N", line["message"]) for line in lines)
    return [{"pattern": p, "count": c} for p, c in counts.most_common(top)]


def retrieval_query(anomalies: list[dict], log_patterns: list[dict]) -> str:
    """Turn the evidence into a natural-language question for the runbook search."""
    changes = [f"{METRIC_WORDS[a['metric']]} {'rising' if a['direction'] == 'up' else 'dropping'}"
               for a in anomalies]
    return ". ".join(changes + [p["pattern"] for p in log_patterns])


async def _call(session: ClientSession, tool: str, **args) -> dict:
    result = await session.call_tool(tool, args)
    if result.is_error:
        raise RuntimeError(f"tool {tool} failed: {result.content[0].text}")
    return json.loads(result.content[0].text)


async def triage(service: str, scenario: str | None = None) -> dict:
    started = time.perf_counter()
    env = {**os.environ, "SCENARIO": scenario or config.scenario_id()}
    server = StdioServerParameters(command=sys.executable,
                                   args=["-m", "incident_triage.mcp_server"], env=env)

    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        await session.initialize()

        # 1. Detect
        anomalies = (await _call(session, "detect_anomalies", service=service))["anomalies"]
        result = {"service": service, "scenario": env["SCENARIO"], "anomalies": anomalies}

        if not anomalies:
            result.update(root_cause="none", severity="none", alert_sent=False,
                          summary=f"No anomalies detected for {service}.", suggested_fix="",
                          retrieval_query=None, retrieved_runbooks=[], llm_called=False)
        else:
            # 2. Gather evidence
            metrics = await _call(session, "get_metrics", service=service, window="10m")
            logs = await _call(session, "search_logs", query=LOG_QUERY, time_range="30m",
                               service=service, limit=200)
            patterns = group_log_lines(logs["lines"])

            # 3. Retrieve runbooks (RAG)
            query = retrieval_query(anomalies, patterns)
            runbooks = (await _call(session, "search_runbooks", question=query, k=3))["results"]

            # 4. Decide
            evidence = {"service": service, "anomalies": anomalies, "metrics": metrics,
                        "log_patterns": patterns, "runbooks": runbooks}
            decision = llm.decide(evidence)

            # 5. Alert
            await _call(session, "send_alert", severity=decision["severity"],
                        summary=decision["summary"], suggested_fix=decision["suggested_fix"],
                        service=service)

            result.update(decision, log_patterns=patterns, retrieval_query=query,
                          retrieved_runbooks=[{"runbook_id": r["runbook_id"], "score": r["score"]}
                                              for r in runbooks],
                          alert_sent=True, llm_called=True)

    result["llm_provider"] = config.llm_provider()
    result["latency_ms"] = round((time.perf_counter() - started) * 1000)
    return result


def main():
    parser = argparse.ArgumentParser(description="Triage one service.")
    parser.add_argument("--service", required=True)
    parser.add_argument("--scenario", default=None)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(triage(args.service, args.scenario)), indent=2))


if __name__ == "__main__":
    main()
