"""Compiled SQL, policy, and validation models."""

from pydantic import BaseModel, Field


class CompiledQuery(BaseModel):
    statement: str
    parameters: list[object] = Field(default_factory=list)
    required_tables: set[str] = Field(default_factory=set)
    output_columns: list[str] = Field(default_factory=list)


class SqlPolicy(BaseModel):
    allowed_schemas: set[str] = Field(default_factory=lambda: {"public"})
    allowed_tables: set[str]
    restricted_columns: set[str] = Field(default_factory=set)
    max_rows: int = Field(default=200, ge=1, le=10_000)
    allowed_functions: set[str] = Field(
        default_factory=lambda: {"CAST", "ROUND", "SUM"}
    )


class SqlValidationResult(BaseModel):
    valid: bool
    tables: set[str] = Field(default_factory=set)
    columns: set[str] = Field(default_factory=set)
    row_limit: int
