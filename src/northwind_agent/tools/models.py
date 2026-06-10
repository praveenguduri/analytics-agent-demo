"""Tool permission and side-effect models."""

from enum import StrEnum

from pydantic import BaseModel, Field


class ToolName(StrEnum):
    SQL_ANALYSIS = "sql_analysis"
    CHART_GENERATION = "chart_generation"
    SEMANTIC_LOOKUP = "semantic_lookup"
    SCHEMA_LOOKUP = "schema_lookup"


class SideEffect(StrEnum):
    NONE = "none"
    READ = "read"


class ToolDefinition(BaseModel):
    name: ToolName
    purpose: str
    side_effect: SideEffect
    permission: str
    timeout_ms: int = Field(gt=0)
    max_results: int = Field(gt=0)
    validation_policy: str
    audit_fields: list[str] = Field(default_factory=list)
