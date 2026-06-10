"""Typed tool registration and policy metadata."""

from pathlib import Path

import yaml

from northwind_agent.tools.models import SideEffect, ToolDefinition, ToolName

ROOT = Path(__file__).resolve().parents[3]


class ToolRegistry:
    """Allow only explicitly registered tools."""

    def __init__(self, definitions: list[ToolDefinition]) -> None:
        self._definitions = {definition.name: definition for definition in definitions}

    def require(self, name: ToolName) -> ToolDefinition:
        try:
            return self._definitions[name]
        except KeyError as exc:
            raise PermissionError(f"Tool is not registered: {name}") from exc


def create_tool_registry() -> ToolRegistry:
    """Create the read-only initial tool registry."""

    payload = yaml.safe_load(
        (ROOT / "config/tools.yaml").read_text(encoding="utf-8")
    )
    definitions = [
        ToolDefinition.model_validate(item) for item in payload.get("tools", [])
    ]
    if any(definition.side_effect not in {SideEffect.NONE, SideEffect.READ} for definition in definitions):
        raise ValueError("The agent tool registry may contain only read-only tools")
    return ToolRegistry(definitions)
