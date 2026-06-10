"""Apply idempotent application migrations to PostgreSQL."""

import asyncio
from pathlib import Path

import asyncpg

from northwind_agent.core.config import load_settings

ROOT = Path(__file__).resolve().parents[1]


async def apply_migrations() -> None:
    """Apply SQL migration files in lexical order."""

    settings = load_settings()
    connection = await asyncpg.connect(
        settings.postgres_dsn.get_secret_value(),
        timeout=settings.service_timeout_seconds,
    )
    try:
        for migration in sorted((ROOT / "migrations").glob("*.sql")):
            await connection.execute(migration.read_text(encoding="utf-8"))
            print(f"Applied {migration.name}")
    finally:
        await connection.close()


if __name__ == "__main__":
    asyncio.run(apply_migrations())
