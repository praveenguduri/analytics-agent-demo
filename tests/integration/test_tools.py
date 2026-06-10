"""Tool registry and MCP protocol integration tests."""

import os
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import pytest

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1",
    reason="Set RUN_INTEGRATION=1 to use configured external services",
)


@pytest.mark.asyncio
async def test_mcp_stdio_tools_return_governed_structured_results() -> None:
    parameters = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "scripts/run_mcp_server.py")],
        cwd=ROOT,
    )
    async with stdio_client(parameters) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            tools = await session.list_tools()
            semantic = await session.call_tool(
                "semantic_lookup",
                {"phrase": "sales"},
            )
            schema = await session.call_tool(
                "schema_lookup",
                {"tables": ["public.orders"]},
            )

    assert {tool.name for tool in tools.tools} == {
        "semantic_lookup",
        "schema_lookup",
    }
    assert semantic.isError is False
    assert semantic.structuredContent is not None
    semantic_result = semantic.structuredContent["result"]
    assert semantic_result["candidates"][0]["iri"] == (
        "https://example.com/northwind/NetRevenue"
    )
    assert schema.isError is False
    assert schema.structuredContent is not None
    schema_result = schema.structuredContent["result"]
    assert schema_result["tables"][0]["qualified_name"] == "public.orders"
    assert schema_result["hints"]["public.orders"]["authority"] == "catalog"
