"""MCP server exposing the triage tools (official Python MCP SDK, stdio transport).

Run it directly:  python -m incident_triage.mcp_server
The agent starts it as a subprocess and talks to it over stdin/stdout.
The scenario it serves comes from the SCENARIO env var.
"""

from functools import cache

from mcp.server.mcpserver import MCPServer

from incident_triage import config, rag, tools
from incident_triage.data import build_world

server = MCPServer(
    name="incident-triage",
    instructions="Tools to inspect logs and metrics, detect anomalies, look up runbooks "
    "and send alerts for a set of services.",
)


@cache
def world():
    return build_world(config.scenario_id())


@server.tool()
def search_logs(query: str, time_range: str = "30m", service: str | None = None,
                limit: int = 20) -> dict:
    """Search logs with a case-insensitive regex (e.g. 'error|exception') over the last
    time_range ('15m', '2h'). Optionally filter by service. Newest lines first."""
    return tools.search_logs(world(), query, time_range, service, limit)


@server.tool()
def get_metrics(service: str, window: str = "30m") -> dict:
    """Summary of cpu_pct, memory_pct, latency_p95_ms and error_rate_pct for a service
    over the window, compared with the previous hour."""
    return tools.get_metrics(world(), service, window)


@server.tool()
def detect_anomalies(service: str) -> dict:
    """Rolling z-score anomaly detection on all metrics of a service."""
    return tools.detect_anomalies(world(), service)


@server.tool()
def search_runbooks(question: str, k: int = 3) -> dict:
    """Retrieve the k most relevant runbooks (RAG over markdown runbooks)."""
    return {"results": rag.search(question, k)}


@server.tool()
def send_alert(severity: str, summary: str, suggested_fix: str,
               service: str | None = None) -> dict:
    """Send an alert: appended to the local alerts file and, if configured, a webhook."""
    return tools.send_alert(severity, summary, suggested_fix, service)


if __name__ == "__main__":
    server.run()  # stdio
