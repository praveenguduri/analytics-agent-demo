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
from northwind_agent.sql.compiler import compile_sql
from tests.unit.test_agent import (
    CATEGORY,
    NET_REVENUE,
    PRODUCT,
    UNITS_IN_STOCK,
    resolution,
)
from tests.unit.test_sql import build_registry

UNITS_SOLD = "https://example.com/northwind/UnitsSold"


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
async def test_llm_fallback_builds_named_member_filter() -> None:
    context = AgentContext(
        request_message=(
            "can you show me how many unit count are there for "
            "Aniseed Syrup in 1997"
        ),
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Units sold for Aniseed Syrup",
        ),
    )
    model = FakePlannerModel(
        proposal(
            metric_iri=UNITS_SOLD,
            dimension_iris=[PRODUCT],
            filters=[
                {
                    "dimension_iri": PRODUCT,
                    "value": "Aniseed Syrup",
                }
            ],
            year=1997,
            chart_mark="bar",
            limit=200,
            explanation="Units sold filtered to the named product.",
        )
    )
    registry = build_registry()

    plan = await create_plan_with_fallback(
        context,
        registry,
        model,  # type: ignore[arg-type]
    )

    assert plan.semantic_query is not None
    assert plan.semantic_query.metric_iri == UNITS_SOLD
    assert plan.semantic_query.dimension_iris == [PRODUCT]
    assert len(plan.semantic_query.filters) == 1
    assert plan.semantic_query.filters[0].dimension_iri == PRODUCT
    assert plan.semantic_query.filters[0].value == "Aniseed Syrup"

    compiled = compile_sql(plan.semantic_query, registry)
    assert "products.product_name = $3" in compiled.statement
    assert compiled.parameters[-1] == "Aniseed Syrup"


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
async def test_llm_fallback_rejects_unknown_filter_dimension() -> None:
    context = AgentContext(
        request_message="Show units sold for Aniseed Syrup.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Units sold for product",
        ),
    )
    model = FakePlannerModel(
        proposal(
            metric_iri=UNITS_SOLD,
            dimension_iris=[PRODUCT],
            filters=[
                {
                    "dimension_iri": "https://example.com/northwind/FakeProduct",
                    "value": "Aniseed Syrup",
                }
            ],
        )
    )

    with pytest.raises(PlanningError, match="exactly one governed metric"):
        await create_plan_with_fallback(
            context,
            build_registry(),
            model,  # type: ignore[arg-type]
        )


@pytest.mark.asyncio
async def test_llm_fallback_clarifies_timeless_metric_with_year() -> None:
    context = AgentContext(
        request_message="Show units in stock for Aniseed Syrup in 1997.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Units in stock for product in year",
        ),
    )
    model = FakePlannerModel(
        proposal(
            metric_iri=UNITS_IN_STOCK,
            dimension_iris=[PRODUCT],
            filters=[
                {
                    "dimension_iri": PRODUCT,
                    "value": "Aniseed Syrup",
                }
            ],
            year=1997,
            explanation="Units in stock filtered to the named product.",
        )
    )

    with pytest.raises(PlannerClarification, match="current available value"):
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
