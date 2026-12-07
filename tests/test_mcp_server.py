"""End-to-end over the real MCP protocol: start the server as a subprocess and call it."""

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def _call(tool: str, args: dict):
    params = StdioServerParameters(command=sys.executable,
                                   args=["-m", "incident_triage.mcp_server"],
                                   env={**os.environ, "SCENARIO": "s05"})
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        names = [t.name for t in (await session.list_tools()).tools]
        result = await session.call_tool(tool, args)
        return names, json.loads(result.content[0].text)


def test_server_lists_tools_and_answers():
    names, result = asyncio.run(_call("detect_anomalies", {"service": "checkout-api"}))
    assert {"search_logs", "get_metrics", "detect_anomalies", "send_alert"} <= set(names)
    assert result["anomalies"][0]["metric"] == "error_rate_pct"
