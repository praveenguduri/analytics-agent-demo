"""PostgreSQL catalog and semantic-query integration tests."""

import os
from datetime import date
from decimal import Decimal
from pathlib import Path

import asyncpg
import pytest

from northwind_agent.core.config import load_settings
from northwind_agent.data.catalog import inspect_catalog
from northwind_agent.data.schema_registry import load_schema_registry
from northwind_agent.ontology.compiler import load_mapping_bundle
from northwind_agent.semantic.query import TimeRange, build_semantic_query
from northwind_agent.tools.sql_analysis import sql_analysis

ROOT = Path(__file__).resolve().parents[2]
NET_REVENUE = "https://example.com/northwind/NetRevenue"
CATEGORY = "https://example.com/northwind/Category"

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1",
    reason="Set RUN_INTEGRATION=1 to use configured external services",
)


@pytest.mark.asyncio
async def test_revenue_by_category_1997_against_postgres() -> None:
    settings = load_settings()
    connection = await asyncpg.connect(
        settings.postgres_dsn.get_secret_value(),
        timeout=settings.service_timeout_seconds,
    )
    try:
        catalog = await inspect_catalog(connection)
        registry = load_schema_registry(
            catalog,
            load_mapping_bundle(ROOT / "mappings"),
        )
        result = await sql_analysis(
            connection,
            build_semantic_query(
                NET_REVENUE,
                [CATEGORY],
                time_range=TimeRange(
                    start=date(1997, 1, 1),
                    end=date(1998, 1, 1),
                ),
            ),
            registry,
            database_role=settings.analytics_database_role,
        )
        async with connection.transaction(readonly=True):
            await connection.execute(
                f"SET LOCAL ROLE {settings.analytics_database_role}"
            )
            transaction_read_only = await connection.fetchval(
                "SELECT current_setting('transaction_read_only')"
            )
            with pytest.raises(asyncpg.ReadOnlySQLTransactionError):
                await connection.execute(
                    "UPDATE products SET product_name = product_name WHERE false"
                )
    finally:
        await connection.close()

    assert result.row_count == 8
    assert result.rows[0] == {
        "category": "Dairy Products",
        "net_revenue": Decimal("115387.64"),
    }
    assert transaction_read_only == "on"
