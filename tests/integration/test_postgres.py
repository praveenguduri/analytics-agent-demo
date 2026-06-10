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
        role = await connection.fetchrow(
            """
            SELECT rolsuper, rolcreaterole, rolcreatedb
            FROM pg_roles
            WHERE rolname = $1
            """,
            settings.analytics_database_role,
        )
        can_write_public = await connection.fetchval(
            """
            SELECT EXISTS (
                SELECT 1
                FROM pg_tables
                WHERE schemaname = 'public'
                  AND has_table_privilege(
                      $1,
                      format('%I.%I', schemaname, tablename),
                      'INSERT,UPDATE,DELETE,TRUNCATE'
                  )
            )
            """,
            settings.analytics_database_role,
        )
    finally:
        await connection.close()

    assert result.row_count == 8
    assert result.rows[0] == {
        "category": "Dairy Products",
        "net_revenue": Decimal("115387.64"),
    }
    assert role is not None
    assert role["rolsuper"] is False
    assert role["rolcreaterole"] is False
    assert role["rolcreatedb"] is False
    assert can_write_public is False
