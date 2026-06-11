"""Grounded response composition."""

from datetime import date
from decimal import Decimal

from northwind_agent.agent.models import (
    AgentContext,
    AgentExecution,
    AgentPlan,
    AgentResponse,
    IntentType,
    MeaningReference,
    TechnicalFlow,
    TechnicalFlowStage,
)


def _format_value(value: object) -> str:
    if isinstance(value, Decimal):
        return f"{value:,.2f}"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value)


def _response_value(value: object) -> object:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def _meaning(context: AgentContext) -> list[MeaningReference]:
    references: dict[str, MeaningReference] = {}
    for resolution in context.resolutions.values():
        selected = resolution.selected
        if selected is None:
            continue
        references[selected.iri] = MeaningReference(
            iri=selected.iri,
            name=selected.name,
            node_type=selected.node_type,
            version=selected.version,
            matched_term=selected.matched_term,
        )
    for iri, properties in context.objects.items():
        if iri in references:
            continue
        name = properties.get("name")
        node_type = properties.get("node_type")
        version = properties.get("version")
        if not isinstance(name, str) or not isinstance(node_type, str):
            continue
        references[iri] = MeaningReference(
            iri=iri,
            name=name,
            node_type=node_type,
            version=version if isinstance(version, str) else None,
            matched_term="Inherited from session context",
        )
    return list(references.values())


def build_technical_flow(
    context: AgentContext,
    plan: AgentPlan,
    execution: AgentExecution,
    *,
    memory_saved: bool,
) -> TechnicalFlow:
    """Build a sanitized, user-facing account of one agent execution."""

    resolved_terms = [
        {
            "phrase": phrase,
            "selected": resolution.selected.name,
            "node_type": resolution.selected.node_type,
            "match": resolution.selected.match_type.value,
        }
        for phrase, resolution in context.resolutions.items()
        if resolution.selected is not None
    ]
    inherited_query = (
        context.session.last_semantic_query.model_dump(mode="json")
        if context.session is not None
        and context.session.last_semantic_query is not None
        else None
    )
    semantic_query = (
        plan.semantic_query.model_dump(mode="json")
        if plan.semantic_query is not None
        else None
    )
    tool = (
        "SQL analysis"
        if execution.analysis is not None
        else "Neo4j knowledge lookup"
        if execution.knowledge is not None
        else "No execution tool"
    )
    stages = [
        TechnicalFlowStage(
            id="input",
            title="Request intake",
            component="FastAPI + guardrails",
            status="completed",
            summary="Validated the request contract and applied input policy.",
            evidence=[context.request_message],
        ),
        TechnicalFlowStage(
            id="memory-load",
            title="Session context",
            component="PostgreSQL memory",
            status="completed" if context.session is not None else "skipped",
            summary=(
                "Loaded the active semantic query and presentation preferences."
                if context.session is not None
                else "No prior session context was required."
            ),
            evidence=(
                [context.session.last_objective]
                if context.session is not None
                else []
            ),
        ),
        TechnicalFlowStage(
            id="intent",
            title="Intent extraction",
            component="NLP + LLM",
            status="completed",
            summary=(
                f"Classified the request as {context.intent.intent.value} using "
                f"{context.intent_source}."
            ),
            evidence=[
                f"Objective: {context.intent.objective}",
                f"Chart requested: {context.intent.chart_requested}",
            ],
        ),
        TechnicalFlowStage(
            id="grounding",
            title="Semantic grounding",
            component="Neo4j ontology",
            status="completed" if resolved_terms or context.objects else "skipped",
            summary=(
                f"Grounded {len(resolved_terms) or len(context.objects)} governed "
                "references before planning."
            ),
            evidence=[
                f"{item['phrase']} -> {item['selected']} ({item['node_type']})"
                for item in resolved_terms
            ],
        ),
        TechnicalFlowStage(
            id="planning",
            title="Bounded planning",
            component=(
                "Constrained LLM planner"
                if plan.planner_source == "llm_fallback"
                else "Deterministic planner"
            ),
            status="completed",
            summary=(
                f"Produced {len(plan.steps)} governed execution steps using "
                f"{plan.planner_source.replace('_', ' ')}."
            ),
            evidence=[
                step.action.value.replace("_", " ")
                for step in plan.steps
            ],
        ),
        TechnicalFlowStage(
            id="tool",
            title="Tool handoff",
            component=tool,
            status=(
                "completed"
                if execution.analysis is not None or execution.knowledge is not None
                else "skipped"
            ),
            summary=(
                f"Executed {tool.lower()} with policy-approved inputs."
                if tool != "No execution tool"
                else "The governed plan did not require a data tool."
            ),
            evidence=[
                f"Rows returned: {len(execution.analysis.rows)}"
                if execution.analysis is not None
                else "Governed object retrieved"
                if execution.knowledge is not None
                else ""
            ],
        ),
        TechnicalFlowStage(
            id="response",
            title="Grounded response",
            component="Response composer",
            status="completed",
            summary="Composed the answer only from governed meaning and tool evidence.",
            evidence=[
                f"Policy decisions: {len(plan.policy_decisions)}",
                f"Disclosures: {len(plan.disclosures)}",
            ],
        ),
        TechnicalFlowStage(
            id="memory-save",
            title="Session update",
            component="PostgreSQL memory",
            status="completed" if memory_saved else "skipped",
            summary=(
                "Saved the semantic query for governed follow-up questions."
                if memory_saved
                else "No analytical session state needed to be persisted."
            ),
        ),
    ]
    for stage in stages:
        stage.evidence = [item for item in stage.evidence if item]
    return TechnicalFlow(
        context_snapshot={
            "intent_source": context.intent_source,
            "intent": context.intent.model_dump(mode="json"),
            "session_loaded": context.session is not None,
            "follow_up_applied": context.follow_up is not None,
            "inherited_semantic_query": inherited_query,
            "resolved_terms": resolved_terms,
            "governed_object_iris": list(context.objects),
            "semantic_query": semantic_query,
        },
        stages=stages,
    )


def compose_response(
    plan: AgentPlan,
    context: AgentContext,
    execution: AgentExecution,
) -> AgentResponse:
    """Compose claims directly from governed objects and returned rows."""

    if plan.intent in {IntentType.UNSAFE, IntentType.UNSUPPORTED}:
        return AgentResponse(
            answer=plan.refusal_reason or "I cannot complete that request.",
            intent=plan.intent,
            meaning=_meaning(context),
            plan=plan,
            disclosures=plan.disclosures,
        )

    if plan.intent is IntentType.KNOWLEDGE:
        knowledge = execution.knowledge or {}
        name = str(knowledge.get("name", "The governed definition"))
        description = str(
            knowledge.get("description", "No description is currently defined.")
        )
        version = knowledge.get("version")
        version_text = f" Version: {version}." if version else ""
        return AgentResponse(
            answer=f"{name}: {description}{version_text}",
            intent=plan.intent,
            meaning=_meaning(context),
            plan=plan,
            disclosures=plan.disclosures,
        )

    analysis = execution.analysis
    if analysis is None:
        raise ValueError("Analysis response requires executed evidence")
    if not analysis.rows:
        answer = "No matching rows were found for the governed analysis."
    elif plan.diagnostic_type == "declining_customer_engagement":
        top = analysis.rows[0]
        answer = (
            f"{top['customer']} shows the largest observed order-count decline: "
            f"{top['prior_order_count']} orders in the prior period versus "
            f"{top['current_order_count']} in the current period."
        )
    elif plan.diagnostic_type == "product_restock_risk":
        top = analysis.rows[0]
        answer = (
            f"{top['product']} has the largest governed stock shortfall: "
            f"{top['stock_shortfall']} units below its reorder level after "
            "incoming stock is considered."
        )
    elif plan.enumeration_dimension_iri is not None:
        field = analysis.columns[0].name
        values = [str(row[field]) for row in analysis.rows]
        label = field.replace("_", " ")
        answer = (
            f"{label.title()} values ({len(values)}): "
            f"{', '.join(values)}."
        )
    else:
        top = analysis.rows[0]
        labels = list(top)
        if len(labels) == 1:
            answer = (
                f"{labels[0].replace('_', ' ').title()}: "
                f"{_format_value(top[labels[0]])}."
            )
        else:
            answer = (
                f"{_format_value(top[labels[0]])} ranks first with "
                f"{_format_value(top[labels[-1]])} "
                f"{labels[-1].replace('_', ' ')}."
            )
    return AgentResponse(
        answer=answer,
        intent=plan.intent,
        meaning=_meaning(context),
        plan=plan,
        rows=[
            {key: _response_value(value) for key, value in row.items()}
            for row in analysis.rows
        ],
        chart=execution.chart.specification if execution.chart else None,
        sql=analysis.compiled_query.statement,
        disclosures=plan.disclosures,
    )
