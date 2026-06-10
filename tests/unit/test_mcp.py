"""MCP server registration tests."""

from northwind_agent.tools.mcp import create_mcp_server
from tests.unit.test_config import build_settings


async def test_mcp_server_exposes_only_governed_read_only_tools() -> None:
    server = create_mcp_server(build_settings())

    tools = await server.list_tools()

    assert {tool.name for tool in tools} == {
        "semantic_lookup",
        "schema_lookup",
    }
    for tool in tools:
        assert tool.annotations is not None
        assert tool.annotations.readOnlyHint is True
        assert tool.annotations.destructiveHint is False
