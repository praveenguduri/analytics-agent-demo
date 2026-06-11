"""Session context merge tests."""

from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

import pytest

from northwind_agent.agent.model_client import ModelClient, StructuredCompletionError
from northwind_agent.agent.models import (
    AgentContext,
    IntentExtraction,
    IntentType,
    PlanAction,
)
from northwind_agent.agent.planner import create_plan
from northwind_agent.memory.context_manager import (
    CUSTOMER_COUNTRY_IRI,
    FollowUpOperationError,
    follow_up_query,
    resolve_follow_up_hybrid,
)
from northwind_agent.memory.models import SessionContext
from northwind_agent.semantic.query import (
    SemanticSort,
    SortDirection,
    TimeRange,
    build_semantic_query,
)
from northwind_agent.sql.compiler import compile_sql
from tests.unit.test_agent import resolution
from tests.unit.test_sql import CATEGORY, NET_REVENUE, build_registry

ORDER_COUNT = "https://example.com/northwind/OrderCount"
PRODUCT_CATEGORY_COUNT = (
    "https://example.com/northwind/ProductCategoryCount"
)


class StubStructuredModel:
    def __init__(
        self,
        response: dict[str, Any] | None = None,
        *,
        fail: bool = False,
    ) -> None:
        self.response = response or {}
        self.fail = fail
        self.calls = 0

    async def complete_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[Any],
    ) -> Any:
        del system_prompt, user_prompt
        self.calls += 1
        if self.fail:
            raise StructuredCompletionError("invalid model response")
        return response_model.model_validate(self.response)


def extraction_proposal(**changes: Any) -> dict[str, Any]:
    proposal: dict[str, Any] = {
        "is_follow_up": True,
        "clarification_needed": False,
        "clarification_question": "",
        "filter_changes": [],
        "period_start_year": 0,
        "period_end_year": 0,
        "period_shift_direction": "none",
        "period_shift_years": 0,
        "chart_change": "unchanged",
        "chart_type_change": "unchanged",
        "result_limit": 0,
        "metric_iri": "",
        "grouping_dimension_iris": [],
    }
    proposal.update(changes)
    return proposal


def session_context() -> SessionContext:
    now = datetime.now(UTC)
    return SessionContext(
        session_id="stakeholder-demo",
        last_semantic_query=build_semantic_query(
            NET_REVENUE,
            [CATEGORY],
            time_range=TimeRange(
                start=date(1997, 1, 1),
                end=date(1998, 1, 1),
            ),
            sort=[
                SemanticSort(
                    field="net_revenue",
                    direction=SortDirection.DESC,
                )
            ],
        ),
        last_objective="Show revenue by category for 1997.",
        created_at=now,
        updated_at=now,
        expires_at=now + timedelta(hours=1),
    )


def test_country_follow_up_clones_prior_query() -> None:
    session = session_context()
    context = AgentContext(
        request_message="Only show customers in Germany.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Customers in Germany",
        ),
        session=session,
    )

    result = follow_up_query(context, build_registry())

    assert result is not None
    query = result.semantic_query
    assert query.filters[0].dimension_iri == CUSTOMER_COUNTRY_IRI
    assert query.filters[0].value == "Germany"
    assert session.last_semantic_query is not None
    assert query.time_range == session.last_semantic_query.time_range
    assert "session-scoped" in result.disclosures[0]


def test_follow_up_plan_compiles_parameterized_country_filter() -> None:
    registry = build_registry()
    context = AgentContext(
        request_message="Only show customers in Germany.",
        intent=IntentExtraction(
            intent=IntentType.UNSUPPORTED,
            objective="Germany",
        ),
        session=session_context(),
    )

    plan = create_plan(context, registry)
    assert plan.semantic_query is not None
    compiled = compile_sql(plan.semantic_query, registry)

    assert "customers.country = $3" in compiled.statement
    assert compiled.parameters == [
        date(1997, 1, 1),
        date(1998, 1, 1),
        "Germany",
    ]
    assert len(plan.disclosures) == 1


def test_year_follow_up_replaces_prior_period() -> None:
    context = AgentContext(
        request_message="What about 1998?",
        intent=IntentExtraction(
            intent=IntentType.UNSUPPORTED,
            objective="1998",
        ),
        session=session_context(),
    )

    plan = create_plan(context, build_registry())

    assert plan.semantic_query is not None
    assert plan.semantic_query.time_range == TimeRange(
        start=date(1998, 1, 1),
        end=date(1999, 1, 1),
    )
    assert plan.disclosures == [
        "Applied 1998 as the session-scoped analysis period."
    ]


def test_category_value_and_relative_period_follow_up_preserve_prior_query() -> None:
    context = AgentContext(
        request_message="Dairy Products revenue for next 3 years",
        intent=IntentExtraction(
            intent=IntentType.UNSUPPORTED,
            objective="Dairy Products revenue for next 3 years",
        ),
        session=session_context(),
    )

    plan = create_plan(context, build_registry())

    assert plan.semantic_query is not None
    assert plan.semantic_query.metric_iri == NET_REVENUE
    assert plan.semantic_query.dimension_iris == [CATEGORY]
    assert plan.semantic_query.time_range == TimeRange(
        start=date(1998, 1, 1),
        end=date(2001, 1, 1),
    )
    assert plan.semantic_query.filters[0].dimension_iri == CATEGORY
    assert plan.semantic_query.filters[0].value == "Dairy Products"
    compiled = compile_sql(plan.semantic_query, build_registry())
    assert compiled.parameters == [
        date(1998, 1, 1),
        date(2001, 1, 1),
        "Dairy Products",
    ]
    assert "categories.category_name = $3" in compiled.statement
    assert plan.disclosures == [
        "Applied the next 3 years after the prior analysis period.",
        "Applied Dairy Products as a session-scoped filter on the prior grouping.",
    ]


def test_explicit_multi_year_range_follow_up() -> None:
    context = AgentContext(
        request_message="What about 1995 through 1997?",
        intent=IntentExtraction(
            intent=IntentType.UNSUPPORTED,
            objective="1995 through 1997",
        ),
        session=session_context(),
    )

    result = follow_up_query(context, build_registry())

    assert result is not None
    assert result.semantic_query.time_range == TimeRange(
        start=date(1995, 1, 1),
        end=date(1998, 1, 1),
    )


def test_previous_relative_period_follow_up() -> None:
    context = AgentContext(
        request_message="Use the previous 2 years instead.",
        intent=IntentExtraction(
            intent=IntentType.UNSUPPORTED,
            objective="Previous two years",
        ),
        session=session_context(),
    )

    result = follow_up_query(context, build_registry())

    assert result is not None
    assert result.semantic_query.time_range == TimeRange(
        start=date(1995, 1, 1),
        end=date(1997, 1, 1),
    )


def test_table_only_follow_up_suppresses_chart_and_persists_preference() -> None:
    context = AgentContext(
        request_message="Table only.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Table only",
        ),
        session=session_context(),
    )

    result = follow_up_query(context, build_registry())
    plan = create_plan(context, build_registry())

    assert result is not None
    assert result.presentation == {
        "chart_requested": False,
        "chart_mark": "bar",
    }
    assert plan.chart_requested is False
    assert PlanAction.GENERATE_CHART not in [step.action for step in plan.steps]


@pytest.mark.asyncio
async def test_line_chart_command_reuses_query_without_model_call() -> None:
    model = StubStructuredModel(fail=True)

    result = await resolve_follow_up_hybrid(
        "can you plot line chart",
        session_context(),
        cast(ModelClient, model),
        build_registry(),
    )

    assert model.calls == 0
    assert result is not None
    assert result.semantic_query == session_context().last_semantic_query
    assert result.chart_requested is True
    assert result.chart_mark == "line"
    assert result.presentation == {
        "chart_requested": True,
        "chart_mark": "line",
    }

    context = AgentContext(
        request_message="can you plot line chart",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Plot line chart",
        ),
        session=session_context(),
        follow_up=result,
    )
    plan = create_plan(context, build_registry())

    assert plan.chart_requested is True
    assert plan.chart_mark == "line"
    assert PlanAction.GENERATE_CHART in [step.action for step in plan.steps]


def test_stored_table_preference_applies_to_new_analysis() -> None:
    session = session_context().model_copy(
        update={"presentation": {"chart_requested": False}}
    )
    context = AgentContext(
        request_message="Show revenue by category for 1997.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Revenue by category",
            year=1997,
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
        session=session,
    )

    plan = create_plan(context, build_registry())

    assert plan.chart_requested is False
    assert PlanAction.GENERATE_CHART not in [step.action for step in plan.steps]


@pytest.mark.asyncio
async def test_structured_model_applies_multiple_follow_up_operations() -> None:
    model = StubStructuredModel(
        extraction_proposal(
            filter_changes=[
                {
                    "action": "set",
                    "dimension_iri": CATEGORY,
                    "value": "Dairy Products",
                }
            ],
            result_limit=5,
            chart_change="disable",
        )
    )

    result = await resolve_follow_up_hybrid(
        "Keep this analysis focused on Dairy Products, with five rows and no visual.",
        session_context(),
        cast(ModelClient, model),
        build_registry(),
    )

    assert model.calls == 1
    assert result is not None
    assert result.semantic_query.filters[0].value == "Dairy Products"
    assert result.semantic_query.limit == 5
    assert result.chart_requested is False


@pytest.mark.asyncio
async def test_structured_model_metric_change_rewrites_sort_alias() -> None:
    model = StubStructuredModel(
        extraction_proposal(metric_iri=ORDER_COUNT)
    )

    result = await resolve_follow_up_hybrid(
        "Use order count as the measure this time.",
        session_context(),
        cast(ModelClient, model),
        build_registry(),
    )

    assert result is not None
    assert result.semantic_query.metric_iri == ORDER_COUNT
    assert result.semantic_query.sort[0].field == "order_count"


@pytest.mark.asyncio
async def test_standalone_list_request_bypasses_follow_up_model() -> None:
    model = StubStructuredModel(
        extraction_proposal(metric_iri=PRODUCT_CATEGORY_COUNT)
    )

    result = await resolve_follow_up_hybrid(
        "show me product categories available",
        session_context(),
        cast(ModelClient, model),
        build_registry(),
    )

    assert result is None
    assert model.calls == 0


@pytest.mark.asyncio
async def test_timeless_metric_change_removes_inherited_period_and_grouping() -> None:
    model = StubStructuredModel(
        extraction_proposal(metric_iri=PRODUCT_CATEGORY_COUNT)
    )

    result = await resolve_follow_up_hybrid(
        "Use product category count instead.",
        session_context(),
        cast(ModelClient, model),
        build_registry(),
    )

    assert result is not None
    assert result.semantic_query.metric_iri == PRODUCT_CATEGORY_COUNT
    assert result.semantic_query.time_range is None
    assert result.semantic_query.dimension_iris == []
    assert result.chart_requested is False


@pytest.mark.asyncio
async def test_structured_model_cannot_use_ungoverned_dimension() -> None:
    model = StubStructuredModel(
        extraction_proposal(
            filter_changes=[
                {
                    "action": "set",
                    "dimension_iri": "https://example.com/InventedDimension",
                    "value": "anything",
                }
            ]
        )
    )

    with pytest.raises(FollowUpOperationError, match="not a governed dimension"):
        await resolve_follow_up_hybrid(
            "Filter it by my invented field.",
            session_context(),
            cast(ModelClient, model),
            build_registry(),
        )


@pytest.mark.asyncio
async def test_structured_model_clarification_is_preserved() -> None:
    model = StubStructuredModel(
        extraction_proposal(
            clarification_needed=True,
            clarification_question=(
                "Which country should replace the current filter?"
            ),
        )
    )

    with pytest.raises(
        FollowUpOperationError,
        match="Which country should replace",
    ):
        await resolve_follow_up_hybrid(
            "Use the other one instead.",
            session_context(),
            cast(ModelClient, model),
            build_registry(),
        )


@pytest.mark.asyncio
async def test_structured_model_failure_falls_back_to_new_request_path() -> None:
    model = StubStructuredModel(fail=True)

    result = await resolve_follow_up_hybrid(
        "Use a more useful breakdown.",
        session_context(),
        cast(ModelClient, model),
        build_registry(),
    )

    assert model.calls == 1
    assert result is None


@pytest.mark.asyncio
async def test_follow_up_without_session_returns_clear_error() -> None:
    model = StubStructuredModel()

    with pytest.raises(
        FollowUpOperationError,
        match="needs an active analysis",
    ):
        await resolve_follow_up_hybrid(
            "Only show customers in Germany.",
            None,
            cast(ModelClient, model),
            build_registry(),
        )

    assert model.calls == 0
