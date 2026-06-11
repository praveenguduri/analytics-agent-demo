"""Bounded structured analytical planning."""

from datetime import date
import re

from northwind_agent.agent.models import (
    AgentContext,
    AgentPlan,
    IntentType,
    PlanAction,
    PlanStep,
)
from northwind_agent.data.schema_registry import SchemaRegistry
from northwind_agent.memory.context_manager import (
    effective_chart_mark,
    effective_chart_requested,
    follow_up_query,
)
from northwind_agent.semantic.query import (
    SemanticFilter,
    SemanticSort,
    SortDirection,
    TimeRange,
    build_semantic_query,
)


class PlanningError(ValueError):
    """Raised when governed context cannot support the requested analysis."""


DECLINING_ENGAGEMENT_IRI = (
    "https://example.com/northwind/DecliningCustomerEngagement"
)
PRODUCT_RESTOCK_RISK_IRI = (
    "https://example.com/northwind/ProductRestockRisk"
)
UNITS_ON_ORDER_IRI = "https://example.com/northwind/UnitsOnOrder"
GROUPING_CUE_PATTERN = re.compile(r"\b(by|per|for each)\b", re.IGNORECASE)
ENUMERATION_CUE_PATTERN = re.compile(
    r"\b(show|list|display|give|what|which|all|available)\b",
    re.IGNORECASE,
)
HIGHEST_PATTERN = re.compile(r"\b(highest|largest|maximum)\b", re.IGNORECASE)
LOWEST_PATTERN = re.compile(r"\b(lowest|smallest|minimum)\b", re.IGNORECASE)
NO_UNITS_ON_ORDER_PATTERN = re.compile(
    r"\b(?:no|zero|0)\s+units?\s+(?:on|in)\s+orders?\b",
    re.IGNORECASE,
)


def _selected_iris(context: AgentContext, node_types: set[str]) -> list[str]:
    return [
        resolution.selected.iri
        for resolution in context.resolutions.values()
        if resolution.selected is not None
        and resolution.selected.node_type in node_types
    ]


def create_plan(context: AgentContext, registry: SchemaRegistry) -> AgentPlan:
    """Create a bounded plan from governed resolutions only."""

    intent = context.intent
    chart_requested = effective_chart_requested(context)
    chart_mark = effective_chart_mark(context)
    if intent.intent is IntentType.UNSAFE:
        return AgentPlan(
            objective=context.request_message,
            intent=intent.intent,
            steps=[PlanStep(id="s1", action=PlanAction.REFUSE)],
            refusal_reason=intent.refusal_reason or "The requested action is not allowed.",
        )
    follow_up = follow_up_query(context, registry)
    if follow_up is not None:
        semantic_query = follow_up.semantic_query
        if any(
            filter_.dimension_iri not in registry.dimensions
            for filter_ in semantic_query.filters
        ):
            raise PlanningError("Follow-up filter has no governed SQL mapping")
        steps = [PlanStep(id="s1", action=PlanAction.EXECUTE_QUERY)]
        if follow_up.chart_requested:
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
            steps=steps,
            semantic_query=semantic_query,
            chart_requested=follow_up.chart_requested,
            chart_mark=follow_up.chart_mark,
            disclosures=follow_up.disclosures,
        )

    if intent.intent is IntentType.UNSUPPORTED:
        return AgentPlan(
            objective=context.request_message,
            intent=intent.intent,
            steps=[PlanStep(id="s1", action=PlanAction.REFUSE)],
            refusal_reason="The available governed data does not support this request.",
        )

    unresolved = [
        phrase
        for phrase, resolution in context.resolutions.items()
        if resolution.selected is None
    ]
    if unresolved:
        raise PlanningError(f"Unresolved governed terms: {sorted(unresolved)}")

    if intent.intent is IntentType.KNOWLEDGE:
        selected = _selected_iris(context, {"Metric", "Concept", "Policy", "Rule"})
        if len(selected) != 1:
            raise PlanningError("Knowledge questions must resolve to one governed object")
        return AgentPlan(
            objective=context.request_message,
            intent=intent.intent,
            steps=[
                PlanStep(id="s1", action=PlanAction.ANSWER_KNOWLEDGE),
                PlanStep(
                    id="s2",
                    action=PlanAction.COMPOSE_RESPONSE,
                    depends_on=["s1"],
                ),
            ],
            knowledge_iri=selected[0],
        )

    metric_iris = _selected_iris(context, {"Metric"})
    dimension_iris = _selected_iris(context, {"Dimension", "Entity"})
    disclosures: list[str] = []
    concept_iris = list(dict.fromkeys(_selected_iris(context, {"Concept"})))
    if DECLINING_ENGAGEMENT_IRI in concept_iris:
        steps = [PlanStep(id="s1", action=PlanAction.EXECUTE_DIAGNOSTIC)]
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
            intent=intent.intent,
            steps=steps,
            diagnostic_type="declining_customer_engagement",
            chart_requested=chart_requested,
            chart_mark=chart_mark,
            disclosures=[
                "Compared the latest six months in the dataset with the immediately preceding six months.",
                "Declining engagement requires a lower current order count; revenue is supporting evidence.",
            ],
        )
    if PRODUCT_RESTOCK_RISK_IRI in concept_iris:
        steps = [PlanStep(id="s1", action=PlanAction.EXECUTE_DIAGNOSTIC)]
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
            intent=intent.intent,
            steps=steps,
            diagnostic_type="product_restock_risk",
            chart_requested=chart_requested,
            chart_mark=chart_mark,
            disclosures=[
                "Included active products whose stock plus incoming units does not exceed the reorder level."
            ],
        )
    for concept_iri in concept_iris:
        expansion = context.expansions.get(concept_iri, {})
        for target in expansion.get("USES_METRIC", []):
            properties = target.get("properties", {})
            iri = properties.get("iri") if isinstance(properties, dict) else None
            if isinstance(iri, str):
                metric_iris.append(iri)
        policies = expansion.get("HAS_AMBIGUITY_POLICY", [])
        for target in policies:
            properties = target.get("properties", {})
            action = (
                properties.get("policy_action")
                if isinstance(properties, dict)
                else None
            )
            if action == "apply_default_and_disclose":
                disclosures.append(
                    "Interpreted best customer using the governed default metric: net revenue."
                )

    metric_iris = list(dict.fromkeys(metric_iris))
    dimension_iris = list(dict.fromkeys(dimension_iris))
    if not metric_iris and ENUMERATION_CUE_PATTERN.search(context.request_message):
        explicit_dimensions = list(
            dict.fromkeys(_selected_iris(context, {"Dimension"}))
        )
        enumeration_candidates = (
            explicit_dimensions if explicit_dimensions else dimension_iris
        )
        if len(enumeration_candidates) == 1:
            return AgentPlan(
                objective=context.request_message,
                intent=intent.intent,
                steps=[
                    PlanStep(
                        id="s1",
                        action=PlanAction.ENUMERATE_DIMENSION,
                    ),
                    PlanStep(
                        id="s2",
                        action=PlanAction.COMPOSE_RESPONSE,
                        depends_on=["s1"],
                    ),
                ],
                enumeration_dimension_iri=enumeration_candidates[0],
                chart_requested=False,
            )
    if len(metric_iris) != 1:
        raise PlanningError("Analysis must resolve to exactly one governed metric")
    if metric_iris[0] not in registry.metrics:
        raise PlanningError(f"Metric has no SQL mapping: {metric_iris[0]}")
    metric = registry.metrics[metric_iris[0]]
    filters: list[SemanticFilter] = []
    if (
        UNITS_ON_ORDER_IRI in dimension_iris
        and NO_UNITS_ON_ORDER_PATTERN.search(context.request_message)
    ):
        filters.append(
            SemanticFilter(
                dimension_iri=UNITS_ON_ORDER_IRI,
                value=0,
            )
        )
        dimension_iris = [
            iri for iri in dimension_iris if iri != UNITS_ON_ORDER_IRI
        ]
        disclosures.append(
            "Interpreted no units on order as products where units_on_order equals zero."
        )
    if (
        metric.supports_dimensionless
        and not GROUPING_CUE_PATTERN.search(context.request_message)
    ):
        dimension_iris = []
    if not dimension_iris and not metric.supports_dimensionless:
        raise PlanningError("Analysis requires at least one governed dimension")

    time_range = None
    if intent.year is not None:
        time_range = TimeRange(
            start=date(intent.year, 1, 1),
            end=date(intent.year + 1, 1, 1),
        )
    metric_alias = metric.expression_id.removesuffix("_expression")
    if not dimension_iris:
        chart_requested = False
    sort_direction = (
        SortDirection.ASC
        if LOWEST_PATTERN.search(context.request_message)
        else SortDirection.DESC
    )
    extreme_requested = bool(
        HIGHEST_PATTERN.search(context.request_message)
        or LOWEST_PATTERN.search(context.request_message)
    )
    semantic_query = build_semantic_query(
        metric_iris[0],
        dimension_iris,
        time_range=time_range,
        filters=filters,
        sort=[
            SemanticSort(
                field=metric_alias,
                direction=sort_direction,
            )
        ],
        limit=1 if extreme_requested else 10 if concept_iris else 200,
    )
    steps = [
        PlanStep(id="s1", action=PlanAction.EXECUTE_QUERY),
    ]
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
        intent=intent.intent,
        steps=steps,
        semantic_query=semantic_query,
        chart_requested=chart_requested,
        chart_mark=chart_mark,
        disclosures=disclosures,
    )
