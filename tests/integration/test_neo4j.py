"""Neo4j projection, retrieval, and enrichment integration tests."""

import os

import pytest

from northwind_agent.api.dependencies import build_dependencies
from northwind_agent.core.config import load_settings
from northwind_agent.graph.repository import create_graph_repository

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1",
    reason="Set RUN_INTEGRATION=1 to use configured external services",
)


@pytest.mark.asyncio
async def test_active_semantics_and_catalog_hints_are_linked() -> None:
    dependencies = build_dependencies(load_settings())
    try:
        repository = create_graph_repository(dependencies.graph)
        candidates = await repository.exact_term("products need restocking")
        hints = await repository.table_hints({"public.orders"})
    finally:
        await dependencies.close()

    assert candidates[0].iri == (
        "https://example.com/northwind/ProductRestockRisk"
    )
    assert hints["public.orders"]["authority"] == "catalog"
    assert hints["public.orders"]["indexes"]
