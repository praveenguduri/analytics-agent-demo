"""Approved schema and physical-hint lookup tool."""

from pydantic import BaseModel, Field

from northwind_agent.data.schema_registry import SchemaRegistry
from northwind_agent.graph.repository import GraphRepository


class SchemaLookupRequest(BaseModel):
    tables: set[str] = Field(default_factory=set)
    include_hints: bool = True


class ApprovedTable(BaseModel):
    qualified_name: str
    columns: list[str]


class SchemaLookupResult(BaseModel):
    tables: list[ApprovedTable]
    joins: list[str]
    hints: dict[str, dict[str, object]] = Field(default_factory=dict)


async def schema_lookup(
    request: SchemaLookupRequest,
    registry: SchemaRegistry,
    repository: GraphRepository | None = None,
) -> SchemaLookupResult:
    """Return only mapped tables and non-restricted columns."""

    mapped_tables = {
        f"{metric.source_schema}.{table}"
        for metric in registry.metrics.values()
        for table in metric.required_tables
    }
    mapped_tables.update(
        f"{dimension.source_schema}.{table}"
        for dimension in registry.dimensions.values()
        for table in dimension.required_tables
    )
    selected = request.tables or mapped_tables
    unknown = selected - mapped_tables
    if unknown:
        raise ValueError(f"Schema lookup requested non-governed tables: {sorted(unknown)}")
    tables = [
        ApprovedTable(
            qualified_name=qualified,
            columns=sorted(
                column.column_name
                for column in registry.catalog.columns
                if f"{column.schema_name}.{column.table_name}" == qualified
                and column.qualified_name not in registry.restricted_fields
            ),
        )
        for qualified in sorted(selected)
    ]
    hints = (
        await repository.table_hints(selected)
        if request.include_hints and repository is not None
        else {}
    )
    return SchemaLookupResult(
        tables=tables,
        joins=sorted(registry.joins),
        hints=hints,
    )
