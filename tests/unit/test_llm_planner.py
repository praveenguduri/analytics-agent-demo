"""Constrained LLM planner fallback tests."""

import pytest

from northwind_agent.agent.llm_planner import (
    LLMPlanProposal,
    PLANNER_PROMPT,
    PlannerClarification,
    create_plan_with_fallback,
)
from northwind_agent.agent.models import (
    AgentContext,
    IntentExtraction,
    IntentType,
)
from northwind_agent.agent.planner import PlanningError
from northwind_agent.semantic.query import SortDirection
from tests.unit.test_agent import CATEGORY, NET_REVENUE, resolution
from tests.unit.test_sql import build_registry


def test_planner_prompt_is_loaded_from_package_resources() -> None:
    assert "bounded analytical proposal" in PLANNER_PROMPT
    assert "Never create SQL" in PLANNER_PROMPT


class FakePlannerModel:
    def __init__(
        self,
        proposal: LLMPlanProposal,
        *,
        enabled: bool = True,
    ) -> None:
        self.proposal = proposal
        self.llm_planner_enabled = enabled
        self.calls = 0

    async def complete_structured(self, **_: object) -> LLMPlanProposal:
        self.calls += 1
        return self.proposal


def proposal(**overrides: object) -> LLMPlanProposal:
    values: dict[str, object] = {
        "action": "analysis",
        "metric_iri": NET_REVENUE,
        "dimension_iris": [CATEGORY],
        "year": 1997,
        "chart_requested": True,
        "chart_mark": "line",
        "sort_direction": SortDirection.DESC,
        "limit": 25,
        "explanation": "Revenue by product category.",
    }
    values.update(overrides)
    return LLMPlanProposal.model_validate(values)


@pytest.mark.asyncio
async def test_deterministic_plan_does_not_call_llm_fallback() -> None:
    context = AgentContext(
        request_message="Show revenue by category.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Revenue by category",
        ),
        resolutions={
            "revenue": resolution(
                "revenue",
                NET_REVENUE,
                "Metric",
                "Net revenue",
            ),
            "category": resolution(
                "category",
                CATEGORY,
                "Dimension",
                "Category",
            ),
        },
    )
    model = FakePlannerModel(proposal())

    plan = await create_plan_with_fallback(
        context,
        build_registry(),
        model,  # type: ignore[arg-type]
    )

    assert plan.planner_source == "deterministic"
    assert model.calls == 0


@pytest.mark.asyncio
async def test_llm_fallback_builds_governed_plan() -> None:
    context = AgentContext(
        request_message="Compare category performance in 1997.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Compare category performance",
        ),
    )
    model = FakePlannerModel(proposal())

    plan = await create_plan_with_fallback(
        context,
        build_registry(),
        model,  # type: ignore[arg-type]
    )

    assert plan.planner_source == "llm_fallback"
    assert plan.semantic_query is not None
    assert plan.semantic_query.metric_iri == NET_REVENUE
    assert plan.semantic_query.dimension_iris == [CATEGORY]
    assert plan.semantic_query.limit == 25
    assert plan.chart_mark == "line"
    assert model.calls == 1


@pytest.mark.asyncio
async def test_llm_fallback_rejects_unknown_metric() -> None:
    context = AgentContext(
        request_message="Compare category performance.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Compare category performance",
        ),
    )
    model = FakePlannerModel(
        proposal(metric_iri="https://example.com/northwind/InventedMetric")
    )

    with pytest.raises(PlanningError, match="exactly one governed metric"):
        await create_plan_with_fallback(
            context,
            build_registry(),
            model,  # type: ignore[arg-type]
        )


@pytest.mark.asyncio
async def test_llm_fallback_can_be_disabled() -> None:
    context = AgentContext(
        request_message="Compare category performance.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Compare category performance",
        ),
    )
    model = FakePlannerModel(proposal(), enabled=False)

    with pytest.raises(PlanningError, match="exactly one governed metric"):
        await create_plan_with_fallback(
            context,
            build_registry(),
            model,  # type: ignore[arg-type]
        )

    assert model.calls == 0


@pytest.mark.asyncio
async def test_llm_fallback_preserves_specific_clarification() -> None:
    context = AgentContext(
        request_message="Compare category performance.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Compare category performance",
        ),
    )
    model = FakePlannerModel(
        proposal(
            action="clarify",
            metric_iri=None,
            dimension_iris=[],
            explanation="Which metric should define category performance?",
        )
    )

    with pytest.raises(
        PlannerClarification,
        match="Which metric should define category performance",
    ):
        await create_plan_with_fallback(
            context,
            build_registry(),
            model,  # type: ignore[arg-type]
        )
