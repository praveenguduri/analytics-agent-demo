"""Validated SQL analysis tool."""

import asyncpg

from northwind_agent.data.models import QueryResult
from northwind_agent.data.schema_registry import SchemaRegistry
from northwind_agent.semantic.query import SemanticQuery
from northwind_agent.sql.compiler import compile_sql
from northwind_agent.sql.executor import execute_sql
from northwind_agent.sql.models import CompiledQuery, SqlPolicy
from northwind_agent.sql.validator import validate_sql


class SqlAnalysisResult(QueryResult):
    compiled_query: CompiledQuery


async def sql_analysis(
    connection: asyncpg.Connection,
    request: SemanticQuery,
    registry: SchemaRegistry,
    *,
    timeout_ms: int = 5_000,
    database_role: str | None = None,
) -> SqlAnalysisResult:
    """Compile, validate, and execute a governed semantic query."""

    compiled = compile_sql(request, registry)
    validate_sql(
        compiled.statement,
        SqlPolicy(
            allowed_tables=registry.catalog.table_names(),
            restricted_columns=registry.restricted_fields,
            max_rows=request.limit,
        ),
    )
    result = await execute_sql(
        connection,
        compiled,
        timeout_ms=timeout_ms,
        database_role=database_role,
    )
    return SqlAnalysisResult(
        **result.model_dump(),
        compiled_query=compiled,
    )
