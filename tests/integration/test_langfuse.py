"""Langfuse connectivity integration tests."""

import os

import pytest

from northwind_agent.api.dependencies import build_dependencies
from northwind_agent.core.config import load_settings
from northwind_agent.core.models import ServiceState

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION") != "1",
    reason="Set RUN_INTEGRATION=1 to use configured external services",
)


@pytest.mark.asyncio
async def test_langfuse_health_endpoint() -> None:
    dependencies = build_dependencies(load_settings())
    try:
        status = await dependencies.langfuse.ping()
    finally:
        await dependencies.close()

    assert status.state is ServiceState.UP
