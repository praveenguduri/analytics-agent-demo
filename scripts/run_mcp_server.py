"""Run the governed Northwind MCP server."""

import argparse
from typing import Literal, cast

from northwind_agent.core.config import load_settings
from northwind_agent.tools.mcp import create_mcp_server


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
    )
    args = parser.parse_args()
    transport = cast(
        Literal["stdio", "streamable-http"],
        args.transport,
    )
    create_mcp_server(load_settings()).run(transport=transport)


if __name__ == "__main__":
    main()
