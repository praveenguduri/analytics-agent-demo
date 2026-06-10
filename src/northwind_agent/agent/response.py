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
