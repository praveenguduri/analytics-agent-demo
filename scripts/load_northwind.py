"""Load and verify the Northwind PostgreSQL dataset."""

import asyncio
from pathlib import Path

import asyncpg

from northwind_agent.core.config import load_settings

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_COUNTS = {
    "categories": 8,
    "customers": 91,
    "employees": 9,
    "order_details": 2155,
    "orders": 830,
    "products": 77,
    "shippers": 6,
    "suppliers": 29,
}


async def load_and_verify() -> None:
    """Load the SQL dump transactionally and verify its core dataset."""

    settings = load_settings()
    sql = (ROOT / "northwind.sql").read_text(encoding="utf-8")
    connection = await asyncpg.connect(
        settings.postgres_dsn.get_secret_value(),
        timeout=settings.service_timeout_seconds,
    )
    try:
        async with connection.transaction():
            await connection.execute(sql)

        tables = await connection.fetch(
            """
            SELECT tablename
            FROM pg_catalog.pg_tables
            WHERE schemaname = 'public'
            ORDER BY tablename
            """
        )
        table_names = [str(row["tablename"]) for row in tables]
        counts: dict[str, int] = {}
        for table in EXPECTED_COUNTS:
            counts[table] = int(await connection.fetchval(f"SELECT count(*) FROM {table}"))

        constraint_rows = await connection.fetch(
            """
            SELECT contype, count(*) AS count
            FROM pg_constraint
            WHERE connamespace = 'public'::regnamespace
            GROUP BY contype
            ORDER BY contype
            """
        )
        constraints = {}
        for row in constraint_rows:
            constraint_type = row["contype"]
            key = (
                constraint_type.decode()
                if isinstance(constraint_type, bytes)
                else str(constraint_type)
            )
            constraints[key] = int(row["count"])
        date_range = await connection.fetchrow(
            "SELECT min(order_date) AS min_date, max(order_date) AS max_date FROM orders"
        )
    finally:
        await connection.close()

    mismatches = {
        table: (EXPECTED_COUNTS[table], actual)
        for table, actual in counts.items()
        if actual != EXPECTED_COUNTS[table]
    }
    if mismatches:
        raise RuntimeError(f"Northwind row-count verification failed: {mismatches}")

    print(f"Loaded {len(table_names)} public tables")
    print(f"Verified row counts: {counts}")
    print(f"Constraints: {constraints}")
    print(f"Order dates: {date_range['min_date']} to {date_range['max_date']}")


def main() -> None:
    asyncio.run(load_and_verify())


if __name__ == "__main__":
    main()
