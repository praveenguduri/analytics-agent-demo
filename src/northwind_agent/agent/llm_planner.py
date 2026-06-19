"""Constrained LLM fallback for governed analytical planning."""

from datetime import date
import json
from typing import Literal

from pydantic import BaseModel, Field

from northwind_agent.agent.model_client import (
    ModelClient,
    StructuredCompletionError,
)
from northwind_agent.agent.models import (
    AgentContext,
    AgentPlan,
    IntentType,
    PlanAction,
    PlanStep,
)
from northwind_agent.agent.planner import PlanningError, create_plan
from northwind_agent.data.schema_registry import SchemaRegistry
from northwind_agent.prompts import PLANNER_PROMPT
from northwind_agent.semantic.query import (
    SemanticFilter,
    SemanticSort,
    SortDirection,
    TimeRange,
    build_semantic_query,
)


class LLMFilterProposal(BaseModel):
    """Governed dimension-member filter proposed by the fallback planner."""

    dimension_iri: str
    value: str | int | float | bool


class LLMPlanProposal(BaseModel):
    """Non-executable semantic proposal returned by the model."""

    action: Literal["analysis", "enumeration", "clarify"]
    metric_iri: str | None
    dimension_iris: list[str] = Field(max_length=4)
    filters: list[LLMFilterProposal] = Field(default_factory=list, max_length=6)
    year: int | None = Field(ge=1900, le=2100)
    chart_requested: bool
    chart_mark: Literal["bar", "line"]
    sort_direction: SortDirection
    limit: int = Field(ge=1, le=200)
    explanation: str = Field(max_length=500)


class PlannerClarification(PlanningError):
    """Raised when the fallback identifies a specific missing decision."""


def _registry_payload(registry: SchemaRegistry) -> dict[str, object]:
    return {
        "metrics": [
            {
                "iri": iri,
                "name_hint": iri.rsplit("/", 1)[-1],
                "grain": mapping.grain,
                "supports_dimensionless": mapping.supports_dimensionless,
            }
            for iri, mapping in registry.metrics.items()
        ],
        "dimensions": [
            {
                "iri": iri,
                "name_hint": iri.rsplit("/", 1)[-1],
                "grain": mapping.grain,
            }
            for iri, mapping in registry.dimensions.items()
        ],
    }


def _proposal_prompt(
    context: AgentContext,
    registry: SchemaRegistry,
    deterministic_error: PlanningError,
) -> str:
    selected = {
        phrase: (
            resolution.selected.model_dump(mode="json")
            if resolution.selected is not None
            else None
        )
        for phrase, resolution in context.resolutions.items()
    }
    payload = {
        "request": context.request_message,
        "intent": context.intent.model_dump(mode="json"),
        "deterministic_planner_error": str(deterministic_error),
        "semantic_resolutions": selected,
        "governed_registry": _registry_payload(registry),
    }
    return json.dumps(payload, indent=2)


def _validated_plan(
    proposal: LLMPlanProposal,
    context: AgentContext,
    registry: SchemaRegistry,
) -> AgentPlan:
    if proposal.action == "clarify":
        raise PlannerClarification(proposal.explanation)

    if proposal.action == "enumeration":
        if proposal.metric_iri is not None or len(proposal.dimension_iris) != 1:
            raise PlanningError("Enumeration requires exactly one governed dimension")
        dimension_iri = proposal.dimension_iris[0]
        if dimension_iri not in registry.dimensions:
            raise PlanningError("LLM planner selected an unknown dimension")
        return AgentPlan(
            objective=context.request_message,
            intent=IntentType.ANALYSIS,
            planner_source="llm_fallback",
            steps=[
                PlanStep(id="s1", action=PlanAction.ENUMERATE_DIMENSION),
                PlanStep(
                    id="s2",
                    action=PlanAction.COMPOSE_RESPONSE,
                    depends_on=["s1"],
                ),
            ],
            enumeration_dimension_iri=dimension_iri,
            disclosures=["The constrained LLM planner resolved this request."],
        )

    if proposal.metric_iri not in registry.metrics:
        raise PlanningError("LLM planner selected an unknown metric")
    if len(set(proposal.dimension_iris)) != len(proposal.dimension_iris):
        raise PlanningError("LLM planner selected duplicate dimensions")
    if any(iri not in registry.dimensions for iri in proposal.dimension_iris):
        raise PlanningError("LLM planner selected an unknown dimension")
    if any(
        filter_.dimension_iri not in registry.dimensions
        for filter_ in proposal.filters
    ):
        raise PlanningError("LLM planner selected an unknown filter dimension")

    metric = registry.metrics[proposal.metric_iri]
    if not proposal.dimension_iris and not metric.supports_dimensionless:
        raise PlanningError("LLM planner omitted a required dimension")
    if proposal.year is not None and metric.default_time_field == "none":
        raise PlannerClarification(
            f"{proposal.metric_iri.rsplit('/', 1)[-1]} does not support "
            "calendar-year filtering. Should I answer using the current "
            "available value instead?"
        )

    time_range = (
        TimeRange(
            start=date(proposal.year, 1, 1),
            end=date(proposal.year + 1, 1, 1),
        )
        if proposal.year is not None
        else None
    )
    metric_alias = metric.expression_id.removesuffix("_expression")
    chart_requested = proposal.chart_requested and bool(proposal.dimension_iris)
    semantic_query = build_semantic_query(
        proposal.metric_iri,
        proposal.dimension_iris,
        time_range=time_range,
        filters=[
            SemanticFilter(
                dimension_iri=filter_.dimension_iri,
                value=filter_.value,
            )
            for filter_ in proposal.filters
        ],
        sort=[
            SemanticSort(
                field=metric_alias,
                direction=proposal.sort_direction,
            )
        ],
        limit=proposal.limit,
    )
    steps = [PlanStep(id="s1", action=PlanAction.EXECUTE_QUERY)]
    if chart_requested:
        steps.append(
            PlanStep(
                id="s2",
                action=PlanAction.GENERATE_CHART,
                depends_on=["s1"],
            )
        )
    steps.append(
        PlanStep(
            id="s3",
            action=PlanAction.COMPOSE_RESPONSE,
            depends_on=[steps[-1].id],
        )
    )
    return AgentPlan(
        objective=context.request_message,
        intent=IntentType.ANALYSIS,
        planner_source="llm_fallback",
        steps=steps,
        semantic_query=semantic_query,
        chart_requested=chart_requested,
        chart_mark=proposal.chart_mark,
        disclosures=["The constrained LLM planner resolved this request."],
    )


async def create_plan_with_fallback(
    context: AgentContext,
    registry: SchemaRegistry,
    model: ModelClient,
) -> AgentPlan:
    """Use deterministic planning first, then an optional governed LLM proposal."""

    try:
        return create_plan(context, registry)
    except PlanningError as deterministic_error:
        if (
            not getattr(model, "llm_planner_enabled", False)
            or context.intent.intent is not IntentType.ANALYSIS
        ):
            raise
        try:
            proposal = await model.complete_structured(
                system_prompt=PLANNER_PROMPT,
                user_prompt=_proposal_prompt(
                    context,
                    registry,
                    deterministic_error,
                ),
                response_model=LLMPlanProposal,
            )
            return _validated_plan(proposal, context, registry)
        except PlannerClarification:
            raise
        except (PlanningError, StructuredCompletionError) as fallback_error:
            raise deterministic_error from fallback_error
