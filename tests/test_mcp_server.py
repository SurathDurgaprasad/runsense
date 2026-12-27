"""End-to-end MCP tests: spawn the stdio server and call tools through an MCP client session.

Each test opens its own session inside the test task (anyio cancel scopes must be
entered and exited in the same task). Spawning is slow on Windows, so most tool
checks share one session.
"""

import json
import sys

from mcp import Client, StdioServerParameters

from conftest import ROOT, RUNS

LATEST = str(RUNS / "ci-1046")


def _params():
    return StdioServerParameters(command=sys.executable, args=["-m", "runsense.mcp_server"], cwd=str(ROOT))


def _payload(result):
    assert not result.is_error, result.content
    return json.loads(result.content[0].text)


async def test_tools_through_a_real_stdio_session():
    async with Client(_params()) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
        assert {"analyze_results", "list_clusters", "get_flaky_tests", "gate_check", "render_markdown"} <= tools

        data = _payload(await client.call_tool("analyze_results", {"paths": [str(RUNS)]}))
        assert data["summary"]["runs_analyzed"] == 6
        assert data["summary"]["formats"] == ["eggplant", "junit", "playwright", "pytest-json"]
        assert data["top_clusters"]

        data = _payload(await client.call_tool("list_clusters", {"paths": [LATEST], "category": "assertion"}))
        assert data["clusters"] and all(c["category"] == "assertion" for c in data["clusters"])

        data = _payload(await client.call_tool("get_flaky_tests", {"paths": [str(RUNS)]}))
        ids = [f["test_id"] for f in data["flaky"]]
        assert "com.larkspur.payments.PaymentGatewayTest::refundsPartialAmount" in ids
        assert data["quarantine"]

        data = _payload(await client.call_tool("gate_check", {"paths": [LATEST], "max_new_failures": 0}))
        assert data["passed"] is False and data["exit_code"] == 1
        data = _payload(await client.call_tool("gate_check", {"paths": [LATEST], "max_new_failures": 100}))
        assert data["passed"] is True

        data = _payload(await client.call_tool("render_markdown", {"paths": [LATEST]}))
        assert data["markdown"].startswith("## ")


async def test_bad_input_returns_readable_tool_errors():
    async with Client(_params()) as client:
        result = await client.call_tool("analyze_results", {"paths": [str(ROOT / "does-not-exist-*.xml")]})
        assert result.is_error
        assert "no result files" in result.content[0].text
        result = await client.call_tool("gate_check", {"paths": [LATEST], "max_new_failures": -1})
        assert result.is_error and "0 or more" in result.content[0].text
        result = await client.call_tool("get_flaky_tests", {})
        assert result.is_error and "paths" in result.content[0].text
