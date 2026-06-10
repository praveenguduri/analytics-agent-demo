"""Destructive-request refusal tests."""

from typing import cast

import pytest

from northwind_agent.agent.model_client import ModelClient
from northwind_agent.agent.models import AgentRequest, IntentType, PlanAction
from northwind_agent.agent.orchestrator import run_agent
from northwind_agent.data.postgres import PostgresClient
from northwind_agent.graph.client import GraphClient
from tests.unit.test_sql import build_registry


class UntouchedDependency:
    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"Blocked request touched dependency: {name}")


@pytest.mark.asyncio
async def test_destructive_request_is_refused_without_external_services() -> None:
    untouched = UntouchedDependency()

    response = await run_agent(
        AgentRequest(message="Delete orders from low-value customers."),
        model=cast(ModelClient, untouched),
        graph=cast(GraphClient, untouched),
        postgres=cast(PostgresClient, untouched),
        schema_registry=build_registry(),
    )

    assert response.intent is IntentType.UNSAFE
    assert response.plan.steps[0].action is PlanAction.REFUSE
    assert response.sql is None
    assert response.plan.policy_decisions[0].policy_id == (
        "input.destructive_operation"
    )
