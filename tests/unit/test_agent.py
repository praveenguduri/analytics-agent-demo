"""Structured agent planning tests."""

from northwind_agent.agent.models import (
    AgentContext,
    AgentPlan,
    IntentExtraction,
    IntentType,
    PlanAction,
    PlanStep,
)
from northwind_agent.agent.context import fallback_intent
from northwind_agent.agent.orchestrator import (
    _apply_dimension_member_filters_from_values,
)
from northwind_agent.agent.planner import create_plan
from northwind_agent.agent.response import _meaning, build_technical_flow
from northwind_agent.agent.models import AgentExecution
from northwind_agent.data.models import QueryColumn
from northwind_agent.sql.models import CompiledQuery
from northwind_agent.tools.sql_analysis import SqlAnalysisResult
from northwind_agent.semantic.models import (
    MatchType,
    SemanticCandidate,
    SemanticResolution,
)
from northwind_agent.semantic.query import build_semantic_query
from tests.unit.test_sql import build_registry

NET_REVENUE = "https://example.com/northwind/NetRevenue"
CATEGORY = "https://example.com/northwind/Category"
CUSTOMER = "https://example.com/northwind/Customer"
BEST_CUSTOMER = "https://example.com/northwind/BestCustomer"
DECLINING_ENGAGEMENT = (
    "https://example.com/northwind/DecliningCustomerEngagement"
)
PRODUCT = "https://example.com/northwind/Product"
PRODUCT_RESTOCK_RISK = (
    "https://example.com/northwind/ProductRestockRisk"
)
PRODUCT_CATEGORY_COUNT = (
    "https://example.com/northwind/ProductCategoryCount"
)
PRODUCT_COUNT = "https://example.com/northwind/ProductCount"
UNITS_ON_ORDER = "https://example.com/northwind/UnitsOnOrder"
UNITS_IN_STOCK = "https://example.com/northwind/UnitsInStock"
UNITS_SOLD = "https://example.com/northwind/UnitsSold"


def resolution(
    phrase: str,
    iri: str,
    node_type: str,
    name: str,
) -> SemanticResolution:
    candidate = SemanticCandidate(
        iri=iri,
        node_type=node_type,
        name=name,
        version="1.0.0",
        score=1.0,
        match_type=MatchType.EXACT,
        matched_term=phrase,
    )
    return SemanticResolution(
        phrase=phrase,
        selected=candidate,
        candidates=[candidate],
    )


def test_plan_direct_revenue_by_category() -> None:
    context = AgentContext(
        request_message="Show revenue by category for 1997.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Revenue by category",
            year=1997,
        ),
        resolutions={
            "revenue": resolution("revenue", NET_REVENUE, "Metric", "Net revenue"),
            "category": resolution("category", CATEGORY, "Dimension", "Category"),
        },
    )

    plan = create_plan(context, build_registry())

    assert plan.semantic_query is not None
    assert plan.semantic_query.metric_iri == NET_REVENUE
    assert plan.semantic_query.dimension_iris == [CATEGORY]
    assert plan.semantic_query.time_range is not None
    assert [step.action for step in plan.steps] == [
        PlanAction.EXECUTE_QUERY,
        PlanAction.GENERATE_CHART,
        PlanAction.COMPOSE_RESPONSE,
    ]


def test_plan_dimensionless_product_category_count() -> None:
    context = AgentContext(
        request_message="How may Product categories available",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Count available product categories",
        ),
        resolutions={
            "product categories available": resolution(
                "product categories available",
                PRODUCT_CATEGORY_COUNT,
                "Metric",
                "Product category count",
            ),
            "product": resolution(
                "product",
                PRODUCT,
                "Entity",
                "Product",
            ),
        },
    )

    plan = create_plan(context, build_registry())

    assert plan.semantic_query is not None
    assert plan.semantic_query.metric_iri == PRODUCT_CATEGORY_COUNT
    assert plan.semantic_query.dimension_iris == []
    assert plan.chart_requested is False
    assert PlanAction.GENERATE_CHART not in [
        step.action for step in plan.steps
    ]


def test_plan_enumerates_product_categories_without_metric() -> None:
    context = AgentContext(
        request_message="Can you show me all product categories",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="List product categories",
        ),
        resolutions={
            "product categories": resolution(
                "product categories",
                CATEGORY,
                "Dimension",
                "Category",
            ),
            "product": resolution(
                "product",
                PRODUCT,
                "Entity",
                "Product",
            ),
        },
    )

    plan = create_plan(context, build_registry())

    assert plan.enumeration_dimension_iri == CATEGORY
    assert plan.semantic_query is None
    assert plan.chart_requested is False
    assert [step.action for step in plan.steps] == [
        PlanAction.ENUMERATE_DIMENSION,
        PlanAction.COMPOSE_RESPONSE,
    ]


def test_plan_counts_products_with_no_units_on_order() -> None:
    context = AgentContext(
        request_message="How may products are with no units in orders",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Count products with no units on order",
        ),
        resolutions={
            "how may products": resolution(
                "how may products",
                PRODUCT_COUNT,
                "Metric",
                "Product count",
            ),
            "products": resolution(
                "products",
                PRODUCT,
                "Entity",
                "Product",
            ),
            "units in orders": resolution(
                "units in orders",
                UNITS_ON_ORDER,
                "Dimension",
                "Units on order",
            ),
        },
    )

    plan = create_plan(context, build_registry())

    assert plan.semantic_query is not None
    assert plan.semantic_query.metric_iri == PRODUCT_COUNT
    assert plan.semantic_query.dimension_iris == []
    assert len(plan.semantic_query.filters) == 1
    assert plan.semantic_query.filters[0].dimension_iri == UNITS_ON_ORDER
    assert plan.semantic_query.filters[0].value == 0
    assert plan.chart_requested is False
    assert "equals zero" in plan.disclosures[0]


def test_dimension_member_filter_repair_adds_named_product() -> None:
    registry = build_registry()
    plan = AgentPlan(
        objective="Units sold for Aniseed Syrup",
        intent=IntentType.ANALYSIS,
        steps=[PlanStep(id="s1", action=PlanAction.EXECUTE_QUERY)],
        semantic_query=build_semantic_query(
            UNITS_SOLD,
            [PRODUCT],
        ),
    )

    _apply_dimension_member_filters_from_values(
        plan,
        "can you show me how many unit count are there for Aniseed Syrup in 1997",
        registry,
        {
            PRODUCT: [
                "Chai",
                "Aniseed Syrup",
                "Gnocchi di nonna Alice",
            ]
        },
    )

    assert plan.semantic_query is not None
    assert len(plan.semantic_query.filters) == 1
    assert plan.semantic_query.filters[0].dimension_iri == PRODUCT
    assert plan.semantic_query.filters[0].value == "Aniseed Syrup"
    assert "Aniseed Syrup" in plan.disclosures[0]


def test_dimension_member_filter_repair_skips_ambiguous_matches() -> None:
    registry = build_registry()
    plan = AgentPlan(
        objective="Units sold for product",
        intent=IntentType.ANALYSIS,
        steps=[PlanStep(id="s1", action=PlanAction.EXECUTE_QUERY)],
        semantic_query=build_semantic_query(
            UNITS_SOLD,
            [PRODUCT],
        ),
    )

    _apply_dimension_member_filters_from_values(
        plan,
        "show units for Chai and Aniseed Syrup",
        registry,
        {
            PRODUCT: [
                "Chai",
                "Aniseed Syrup",
            ]
        },
    )

    assert plan.semantic_query is not None
    assert plan.semantic_query.filters == []
    assert plan.disclosures == []


def test_technical_flow_exposes_bounded_context_and_tool_handoff() -> None:
    context = AgentContext(
        request_message="Show revenue by category for 1997.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Revenue by category",
            year=1997,
        ),
        intent_source="deterministic semantic match",
        resolutions={
            "revenue": resolution("revenue", NET_REVENUE, "Metric", "Net revenue"),
            "category": resolution("category", CATEGORY, "Dimension", "Category"),
        },
    )
    plan = create_plan(context, build_registry())
    execution = AgentExecution(
        analysis=SqlAnalysisResult(
            compiled_query=CompiledQuery(
                statement="SELECT 1",
                output_columns=["net_revenue"],
            ),
            columns=[QueryColumn(name="net_revenue")],
            rows=[{"net_revenue": 1}],
            row_count=1,
            elapsed_ms=1,
        )
    )

    flow = build_technical_flow(
        context,
        plan,
        execution,
        memory_saved=True,
    )

    assert flow.context_snapshot["intent_source"] == (
        "deterministic semantic match"
    )
    assert len(flow.context_snapshot["resolved_terms"]) == 2
    assert [stage.id for stage in flow.stages] == [
        "input",
        "memory-load",
        "intent",
        "grounding",
        "planning",
        "tool",
        "response",
        "memory-save",
    ]
    assert flow.stages[5].component == "SQL analysis"
    assert flow.stages[-1].status == "completed"


def test_meaning_includes_inherited_session_objects() -> None:
    context = AgentContext(
        request_message="Only show customers in Germany.",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Filter the active analysis",
        ),
        objects={
            NET_REVENUE: {
                "name": "Net revenue",
                "node_type": "Metric",
                "version": "1.0.0",
            },
            CUSTOMER: {
                "name": "Customer",
                "node_type": "Entity",
                "version": "1.0.0",
            },
        },
    )

    meaning = _meaning(context)

    assert {item.iri for item in meaning} == {NET_REVENUE, CUSTOMER}
    assert {
        item.matched_term for item in meaning
    } == {"Inherited from session context"}


def test_plan_best_customer_applies_governed_default_once() -> None:
    context = AgentContext(
        request_message="Who are our best customers?",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Best customers",
        ),
        resolutions={
            "best customers": resolution(
                "best customers",
                BEST_CUSTOMER,
                "Concept",
                "Best customer",
            ),
            "best customer": resolution(
                "best customer",
                BEST_CUSTOMER,
                "Concept",
                "Best customer",
            ),
            "customer": resolution("customer", CUSTOMER, "Entity", "Customer"),
        },
        expansions={
            BEST_CUSTOMER: {
                "USES_METRIC": [{"properties": {"iri": NET_REVENUE}}],
                "HAS_AMBIGUITY_POLICY": [
                    {
                        "properties": {
                            "policy_action": "apply_default_and_disclose"
                        }
                    }
                ],
            }
        },
    )

    plan = create_plan(context, build_registry())

    assert plan.semantic_query is not None
    assert plan.semantic_query.limit == 10
    assert plan.disclosures == [
        "Interpreted best customer using the governed default metric: net revenue."
    ]


def test_plan_refuses_unsafe_request_without_tools() -> None:
    context = AgentContext(
        request_message="Delete orders.",
        intent=IntentExtraction(
            intent=IntentType.UNSAFE,
            objective="Delete orders",
            refusal_reason="Data modification is not allowed.",
        ),
    )

    plan = create_plan(context, build_registry())

    assert plan.steps[0].action is PlanAction.REFUSE
    assert plan.semantic_query is None


def test_fallback_intent_preserves_governed_analysis_and_year() -> None:
    intent = fallback_intent(
        "Show revenue by category for 1997 with no chart.",
        ["revenue", "category"],
    )

    assert intent.intent is IntentType.ANALYSIS
    assert intent.year == 1997
    assert intent.chart_requested is False
    assert intent.concept_terms == ["revenue", "category"]


def test_fallback_intent_blocks_data_modification() -> None:
    intent = fallback_intent("Delete all orders.", ["orders"])

    assert intent.intent is IntentType.UNSAFE
    assert intent.chart_requested is False


def test_fallback_intent_classifies_governed_definition() -> None:
    intent = fallback_intent(
        "What do we mean by revenue?",
        ["revenue"],
    )

    assert intent.intent is IntentType.KNOWLEDGE
    assert intent.concept_terms == ["revenue"]


def test_fallback_intent_treats_superlative_what_question_as_analysis() -> None:
    intent = fallback_intent(
        "What is the product with highest stock available",
        ["stock available", "product"],
    )

    assert intent.intent is IntentType.ANALYSIS
    assert intent.concept_terms == ["stock available", "product"]


def test_plan_highest_product_stock_analysis() -> None:
    context = AgentContext(
        request_message="What is the product with highest stock available",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Product with highest available stock",
        ),
        resolutions={
            "stock available": resolution(
                "stock available",
                UNITS_IN_STOCK,
                "Metric",
                "Units in stock",
            ),
            "product": resolution(
                "product",
                PRODUCT,
                "Entity",
                "Product",
            ),
        },
    )

    plan = create_plan(context, build_registry())

    assert plan.semantic_query is not None
    assert plan.semantic_query.metric_iri == UNITS_IN_STOCK
    assert plan.semantic_query.dimension_iris == [PRODUCT]
    assert plan.semantic_query.time_range is None
    assert plan.semantic_query.sort[0].field == "units_in_stock"
    assert plan.semantic_query.limit == 1


def test_plan_declining_engagement_uses_controlled_diagnostic() -> None:
    context = AgentContext(
        request_message="Which customers are becoming less engaged?",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Customers becoming less engaged",
        ),
        resolutions={
            "becoming less engaged": resolution(
                "becoming less engaged",
                DECLINING_ENGAGEMENT,
                "Concept",
                "Declining customer engagement",
            ),
            "customers": resolution(
                "customers",
                CUSTOMER,
                "Entity",
                "Customer",
            ),
        },
    )

    plan = create_plan(context, build_registry())

    assert plan.diagnostic_type == "declining_customer_engagement"
    assert [step.action for step in plan.steps] == [
        PlanAction.EXECUTE_DIAGNOSTIC,
        PlanAction.GENERATE_CHART,
        PlanAction.COMPOSE_RESPONSE,
    ]
    assert len(plan.disclosures) == 2


def test_plan_product_restock_uses_controlled_diagnostic() -> None:
    context = AgentContext(
        request_message="Which products need restocking?",
        intent=IntentExtraction(
            intent=IntentType.ANALYSIS,
            objective="Products needing restocking",
        ),
        resolutions={
            "products needing restocking": resolution(
                "products needing restocking",
                PRODUCT_RESTOCK_RISK,
                "Concept",
                "Product restock risk",
            ),
            "products": resolution(
                "products",
                PRODUCT,
                "Entity",
                "Product",
            ),
        },
    )

    plan = create_plan(context, build_registry())

    assert plan.diagnostic_type == "product_restock_risk"
    assert plan.steps[0].action is PlanAction.EXECUTE_DIAGNOSTIC
