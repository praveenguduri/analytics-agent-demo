"""Reset volatile demo state and optionally reload the Northwind dataset."""

import argparse
import asyncio
import subprocess
import sys
from pathlib import Path

import asyncpg

from northwind_agent.core.config import load_settings

ROOT = Path(__file__).resolve().parents[1]


async def clear_runtime_state() -> None:
    settings = load_settings()
    connection = await asyncpg.connect(
        settings.postgres_dsn.get_secret_value(),
        timeout=settings.service_timeout_seconds,
    )
    try:
        await connection.execute(
            """
            TRUNCATE TABLE
                agent_runtime.session_context,
                agent_runtime.request_audit
            """
        )
    finally:
        await connection.close()
    print("Cleared session context and request audit records.")


def run(script: str) -> None:
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script)],
        cwd=ROOT,
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reload-data",
        action="store_true",
        help="Drop and recreate the public Northwind tables from northwind.sql.",
    )
    args = parser.parse_args()

    run("apply_migrations.py")
    if args.reload_data:
        run("load_northwind.py")
    asyncio.run(clear_runtime_state())
    run("compile_ontology.py")
    run("enrich_catalog.py")
    print("Demo state is clean and ready.")


if __name__ == "__main__":
    main()
