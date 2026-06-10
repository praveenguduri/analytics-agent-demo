"""Project PostgreSQL physical metadata into the runtime graph."""

import asyncio

from northwind_agent.api.dependencies import build_dependencies
from northwind_agent.core.config import load_settings
from northwind_agent.data.catalog import inspect_catalog
from northwind_agent.graph.enrichment import enrich_runtime_graph


async def enrich() -> None:
    dependencies = build_dependencies(load_settings())
    try:
        async with dependencies.postgres.acquire() as connection:
            catalog = await inspect_catalog(connection)
        report = await enrich_runtime_graph(dependencies.graph, catalog)
        print(report.model_dump_json())
    finally:
        await dependencies.close()


if __name__ == "__main__":
    asyncio.run(enrich())
