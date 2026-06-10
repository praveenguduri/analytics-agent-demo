"""Read-only SQL execution."""

from time import perf_counter

import asyncpg

from northwind_agent.data.models import QueryColumn, QueryResult
from northwind_agent.sql.models import CompiledQuery


async def execute_sql(
    connection: asyncpg.Connection,
    query: CompiledQuery,
    *,
    timeout_ms: int = 5_000,
    database_role: str | None = None,
) -> QueryResult:
    """Execute validated SQL in a read-only transaction."""

    started = perf_counter()
    async with connection.transaction(readonly=True):
        if database_role is not None:
            await connection.execute(f"SET LOCAL ROLE {database_role}")
        await connection.execute(f"SET LOCAL statement_timeout = {int(timeout_ms)}")
        statement = await connection.prepare(query.statement)
        records = await statement.fetch(*query.parameters)
        attributes = statement.get_attributes()
    rows = [dict(record) for record in records]
    return QueryResult(
        columns=[
            QueryColumn(name=attribute.name, data_type=str(attribute.type))
            for attribute in attributes
        ],
        rows=rows,
        row_count=len(rows),
        elapsed_ms=(perf_counter() - started) * 1000,
    )
