"""Top-level agent request orchestration."""

import asyncio
import logging
from time import perf_counter

import asyncpg

from northwind_agent.agent.context import build_context
from northwind_agent.agent.executor import execute_plan
from northwind_agent.agent.model_client import ModelClient
from northwind_agent.agent.llm_planner import (
    PlannerClarification,
    create_plan_with_fallback,
)
from northwind_agent.agent.models import (
    AgentContext,
    AgentExecution,
    AgentPlan,
    AgentRequest,
    AgentResponse,
    IntentExtraction,
    IntentType,
    PlanAction,
    PlanStep,
)
from northwind_agent.agent.planner import PlanningError
from northwind_agent.agent.response import build_technical_flow, compose_response
from northwind_agent.core.errors import AgentRequestError
from northwind_agent.data.postgres import PostgresClient
from northwind_agent.data.schema_registry import SchemaRegistry
from northwind_agent.graph.client import GraphClient
from northwind_agent.graph.repository import GraphRepository, create_graph_repository
from northwind_agent.guardrails.input import check_input
from northwind_agent.guardrails.models import PolicyDecision
from northwind_agent.guardrails.output import check_output
from northwind_agent.guardrails.planning import check_plan
from northwind_agent.guardrails.retrieval import check_retrieved_content
from northwind_agent.memory.context_manager import (
    FollowUpOperationError,
    resolve_follow_up_hybrid,
)
from northwind_agent.memory.models import SessionUpdate
from northwind_agent.memory.session_store import SessionStore
from northwind_agent.observability.audit import AuditRepository
from northwind_agent.observability.langfuse import LangfuseClient
from northwind_agent.observability.models import AuditRecord, AuditStatus
from northwind_agent.observability.redaction import redact_text
from northwind_agent.observability.tracing import create_trace
from northwind_agent.semantic.query import SemanticFilter
from northwind_agent.sql.compiler import compile_dimension_values, compile_sql
from northwind_agent.sql.diagnostics import (
    DECLINING_ENGAGEMENT,
    PRODUCT_RESTOCK_RISK,
    compile_declining_engagement,
    compile_product_restock_risk,
)
from northwind_agent.sql.executor import execute_sql
from northwind_agent.sql.models import SqlPolicy
from northwind_agent.sql.validator import validate_sql

LOGGER = logging.getLogger(__name__)


async def run_agent(
    request: AgentRequest,
    *,
    model: ModelClient,
    graph: GraphClient,
    postgres: PostgresClient,
    schema_registry: SchemaRegistry,
    session_store: SessionStore | None = None,
    audit_repository: AuditRepository | None = None,
    langfuse: LangfuseClient | None = None,
) -> AgentResponse:
    """Run one bounded agent request end to end."""

    started = perf_counter()
    trace = create_trace(
        langfuse,
        session_id=request.session_id,
        request_message=request.message,
    )
    plan = None
    memory_saved = False
    try:
        with trace:
            with trace.span(
                "guardrail.input",
                input={"message": request.message},
                as_type="guardrail",
            ):
                input_decision = check_input(request.message)
                trace.update_span(output=input_decision.model_dump(mode="json"))
            if input_decision.blocked:
                context = _blocked_context(request, input_decision)
                decisions = [input_decision]
            else:
                with trace.span(
                    "agent.session.load",
                    input={"session_id": request.session_id},
                ):
                    session = (
                        await session_store.get(request.session_id)
                        if session_store is not None
                        and request.session_id is not None
                        else None
                    )
                    trace.update_span(
                        output={
                            "found": session is not None,
                            "session": (
                                session.model_dump(mode="json")
                                if session is not None
                                else None
                            ),
                        }
                    )
                with trace.span(
                    "agent.follow_up.extract",
                    input={
                        "message": request.message,
                        "session": (
                            session.model_dump(mode="json")
                            if session is not None
                            else None
                        ),
                    },
                    as_type="chain",
                ):
                    graph_repository = create_graph_repository(graph)
                    follow_up = await resolve_follow_up_hybrid(
                        request.message,
                        session,
                        model,
                        schema_registry,
                    )
                    trace.update_span(
                        output=(
                            follow_up.model_dump(mode="json")
                            if follow_up is not None
                            else {"is_follow_up": False}
                        )
                    )
                with trace.span(
                    "agent.context",
                    input={
                        "message": request.message,
                        "session_loaded": session is not None,
                        "follow_up": (
                            follow_up.model_dump(mode="json")
                            if follow_up is not None
                            else None
                        ),
                    },
                    as_type="chain",
                ):
                    if follow_up is not None:
                        semantic_iris = list(
                            dict.fromkeys(
                                [
                                    follow_up.semantic_query.metric_iri,
                                    *follow_up.semantic_query.dimension_iris,
                                    *[
                                        filter_.dimension_iri
                                        for filter_ in follow_up.semantic_query.filters
                                    ],
                                ]
                            )
                        )
                        semantic_objects = await asyncio.gather(
                            *[
                                graph_repository.get_node(iri)
                                for iri in semantic_iris
                            ]
                        )
                        context = AgentContext(
                            request_message=request.message,
                            intent=IntentExtraction(
                                intent=IntentType.ANALYSIS,
                                objective=request.message,
                                chart_requested=(
                                    follow_up.chart_requested
                                ),
                            ),
                            intent_source="session follow-up extraction",
                            objects={
                                iri: object_
                                for iri, object_ in zip(
                                    semantic_iris,
                                    semantic_objects,
                                    strict=True,
                                )
                                if object_ is not None
                            },
                            session=session,
                            follow_up=follow_up,
                        )
                    else:
                        context = await build_context(
                            request,
                            model,
                            graph_repository,
                            session=session,
                        )
                    trace.update_span(
                        output=context.model_dump(mode="json")
                    )
                with trace.span(
                    "guardrail.retrieval",
                    input={
                        "resolutions": {
                            phrase: resolution.model_dump(mode="json")
                            for phrase, resolution in context.resolutions.items()
                        },
                        "objects": context.objects,
                    },
                    as_type="retriever",
                ):
                    retrieval_decision = check_retrieved_content(context.objects)
                    trace.update_span(
                        output=retrieval_decision.model_dump(mode="json")
                    )
                decisions = [input_decision, retrieval_decision]
                if retrieval_decision.blocked:
                    context.intent = IntentExtraction(
                        intent=IntentType.UNSAFE,
                        objective=request.message,
                        refusal_reason=retrieval_decision.reason,
                        chart_requested=False,
                    )
            with trace.span(
                "agent.plan",
                input={
                    "intent": context.intent.model_dump(mode="json"),
                    "intent_source": context.intent_source,
                    "resolutions": {
                        phrase: resolution.model_dump(mode="json")
                        for phrase, resolution in context.resolutions.items()
                    },
                    "follow_up": (
                        context.follow_up.model_dump(mode="json")
                        if context.follow_up is not None
                        else None
                    ),
                },
                as_type="chain",
            ):
                plan = await create_plan_with_fallback(
                    context,
                    schema_registry,
                    model,
                )
                if (
                    plan.semantic_query is not None
                    and not plan.semantic_query.filters
                    and plan.semantic_query.dimension_iris
                ):
                    async with postgres.acquire() as connection:
                        await _apply_dimension_member_filters(
                            plan,
                            request.message,
                            schema_registry,
                            connection,
                            database_role=postgres.analytics_role,
                        )
                trace.update_span(output=plan.model_dump(mode="json"))
            with trace.span(
                "agent.execution_hints",
                input={
                    "semantic_query": (
                        plan.semantic_query.model_dump(mode="json")
                        if plan.semantic_query is not None
                        else None
                    ),
                    "diagnostic_type": plan.diagnostic_type,
                },
                as_type="retriever",
            ):
                await _attach_execution_hints(
                    plan,
                    schema_registry,
                    create_graph_repository(graph),
                )
                trace.update_span(
                    output={
                        "execution_hints": plan.execution_hints,
                        "execution_timeout_ms": plan.execution_timeout_ms,
                    }
                )
            with trace.span(
                "guardrail.plan",
                input=plan.model_dump(mode="json"),
                as_type="guardrail",
            ):
                planning_decision = check_plan(plan)
                decisions.append(planning_decision)
                plan.policy_decisions = decisions
                trace.update_span(
                    output=planning_decision.model_dump(mode="json")
                )
            if planning_decision.blocked:
                raise ValueError(planning_decision.reason)
            with trace.span(
                "agent.execute",
                input={
                    "actions": [step.action.value for step in plan.steps],
                    "semantic_query": (
                        plan.semantic_query.model_dump(mode="json")
                        if plan.semantic_query is not None
                        else None
                    ),
                    "diagnostic_type": plan.diagnostic_type,
                    "knowledge_iri": plan.knowledge_iri,
                },
                metadata={"actions": [step.action.value for step in plan.steps]},
                as_type="tool",
            ):
                if all(step.action is PlanAction.REFUSE for step in plan.steps):
                    execution = AgentExecution()
                else:
                    async with postgres.acquire() as connection:
                        execution = await execute_plan(
                            plan,
                            context,
                            connection,
                            schema_registry,
                            database_role=postgres.analytics_role,
                        )
                trace.update_span(
                    output={
                        "analysis": (
                            {
                                "compiled_query": (
                                    execution.analysis.compiled_query.model_dump(
                                        mode="json"
                                    )
                                ),
                                "columns": [
                                    column.model_dump(mode="json")
                                    for column in execution.analysis.columns
                                ],
                                "row_count": execution.analysis.row_count,
                                "elapsed_ms": execution.analysis.elapsed_ms,
                                "row_sample": execution.analysis.rows[:20],
                            }
                            if execution.analysis is not None
                            else None
                        ),
                        "knowledge": execution.knowledge,
                        "chart_generated": execution.chart is not None,
                    }
                )
            with trace.span(
                "agent.response",
                input={
                    "plan": plan.model_dump(mode="json"),
                    "tool_evidence": {
                        "row_count": (
                            execution.analysis.row_count
                            if execution.analysis is not None
                            else None
                        ),
                        "knowledge": execution.knowledge,
                    },
                },
                as_type="chain",
            ):
                response = compose_response(plan, context, execution)
                response.trace_id = trace.trace_id
                trace.update_span(
                    output=response.model_dump(
                        mode="json",
                        exclude={"technical_flow"},
                    )
                )
            with trace.span(
                "guardrail.output",
                input={
                    "answer": response.answer,
                    "row_count": len(response.rows),
                    "has_sql": response.sql is not None,
                },
                as_type="guardrail",
            ):
                output_decision = check_output(response, execution)
                plan.policy_decisions.append(output_decision)
                response.plan = plan
                if output_decision.blocked:
                    response = _blocked_output_response(
                        trace.trace_id,
                        context,
                        plan,
                        output_decision,
                    )
                trace.update_span(
                    output=output_decision.model_dump(mode="json")
                )
            if (
                session_store is not None
                and request.session_id is not None
                and (
                    plan.semantic_query is not None
                    or plan.diagnostic_type is not None
                )
            ):
                with trace.span(
                    "agent.session.save",
                    input={
                        "session_id": request.session_id,
                        "semantic_query": (
                            plan.semantic_query.model_dump(mode="json")
                            if plan.semantic_query is not None
                            else None
                        ),
                        "diagnostic_type": plan.diagnostic_type,
                        "presentation": {
                            "chart_requested": plan.chart_requested
                        },
                    },
                ):
                    await session_store.save(
                        request.session_id,
                        SessionUpdate(
                            last_semantic_query=plan.semantic_query,
                            last_diagnostic_type=plan.diagnostic_type,
                            last_objective=plan.objective,
                            presentation={
                                "chart_requested": plan.chart_requested,
                                "chart_mark": plan.chart_mark,
                            },
                        ),
                    )
                    memory_saved = True
                    trace.update_span(output={"saved": True})
            response.technical_flow = build_technical_flow(
                context,
                plan,
                execution,
                memory_saved=memory_saved,
            )
            trace.complete(
                {
                    "intent": response.intent.value,
                    "row_count": len(response.rows),
                }
            )
        await _save_audit(
            audit_repository,
            AuditRecord(
                trace_id=trace.trace_id,
                session_id=request.session_id,
                request_message=redact_text(request.message),
                status=AuditStatus.SUCCEEDED,
                intent=response.intent.value,
                plan=plan.model_dump(mode="json"),
                technical_flow=response.technical_flow.model_dump(mode="json"),
                sql_statement=response.sql,
                row_count=len(response.rows),
                duration_ms=(perf_counter() - started) * 1000,
            ),
        )
        return response
    except Exception as exc:
        await _save_audit(
            audit_repository,
            AuditRecord(
                trace_id=trace.trace_id,
                session_id=request.session_id,
                request_message=redact_text(request.message),
                status=AuditStatus.FAILED,
                intent=plan.intent.value if plan is not None else None,
                plan=plan.model_dump(mode="json") if plan is not None else None,
                duration_ms=(perf_counter() - started) * 1000,
                error_type=type(exc).__name__,
                error_message=redact_text(str(exc), max_length=1_000),
            ),
        )
        raise _request_error(exc, trace.trace_id) from exc


def _blocked_context(
    request: AgentRequest,
    decision: PolicyDecision,
) -> AgentContext:
    return AgentContext(
        request_message=request.message,
        intent=IntentExtraction(
            intent=IntentType.UNSAFE,
            objective=request.message,
            refusal_reason=decision.reason,
            chart_requested=False,
        ),
    )


def _blocked_output_response(
    trace_id: str,
    context: AgentContext,
    plan: AgentPlan,
    decision: PolicyDecision,
) -> AgentResponse:
    del context
    blocked_plan = plan.model_copy(deep=True)
    blocked_plan.intent = IntentType.UNSAFE
    blocked_plan.steps = [PlanStep(id="s1", action=PlanAction.REFUSE)]
    blocked_plan.refusal_reason = decision.reason
    blocked_plan.semantic_query = None
    blocked_plan.diagnostic_type = None
    return AgentResponse(
        trace_id=trace_id,
        answer="The response was blocked by the output safety policy.",
        intent=IntentType.UNSAFE,
        plan=blocked_plan,
    )


async def _save_audit(
    repository: AuditRepository | None,
    record: AuditRecord,
) -> None:
    """Keep audit persistence failures from changing the user-facing result."""

    if repository is None:
        return
    try:
        await repository.save(record)
    except Exception:
        LOGGER.exception("Failed to persist audit trace %s", record.trace_id)


async def _apply_dimension_member_filters(
    plan: AgentPlan,
    request_message: str,
    registry: SchemaRegistry,
    connection: asyncpg.Connection,
    *,
    database_role: str | None = None,
) -> None:
    """Recover explicit named member filters missed by fallback planning."""

    query = plan.semantic_query
    if query is None or query.filters or not query.dimension_iris:
        return
    values_by_dimension: dict[str, list[str]] = {}
    for dimension_iri in query.dimension_iris:
        compiled = compile_dimension_values(
            dimension_iri,
            registry,
            limit=200,
        )
        validate_sql(
            compiled.statement,
            SqlPolicy(
                allowed_tables=registry.catalog.table_names(),
                restricted_columns=registry.restricted_fields,
            ),
        )
        result = await execute_sql(
            connection,
            compiled,
            timeout_ms=plan.execution_timeout_ms,
            database_role=database_role,
        )
        dimension = registry.dimensions[dimension_iri]
        values_by_dimension[dimension_iri] = [
            str(row[dimension.grain])
            for row in result.rows
            if row.get(dimension.grain) is not None
        ]
    _apply_dimension_member_filters_from_values(
        plan,
        request_message,
        registry,
        values_by_dimension,
    )


def _apply_dimension_member_filters_from_values(
    plan: AgentPlan,
    request_message: str,
    registry: SchemaRegistry,
    values_by_dimension: dict[str, list[str]],
) -> None:
    """Apply exact request-text matches for governed dimension member values."""

    query = plan.semantic_query
    if query is None or query.filters:
        return
    message = request_message.casefold()
    matched_filters: list[SemanticFilter] = []
    for dimension_iri in query.dimension_iris:
        matches = [
            value
            for value in values_by_dimension.get(dimension_iri, [])
            if value.casefold() in message
        ]
        if len(matches) != 1:
            continue
        value = matches[0]
        matched_filters.append(
            SemanticFilter(
                dimension_iri=dimension_iri,
                value=value,
            )
        )
        dimension_name = registry.dimensions[dimension_iri].grain.replace("_", " ")
        plan.disclosures.append(
            f"Applied explicit {dimension_name} filter from the request: {value}."
        )
    if matched_filters:
        query.filters.extend(matched_filters)


def _request_error(exc: Exception, trace_id: str) -> AgentRequestError:
    """Map internal failures to stable, sanitized client-facing errors."""

    if isinstance(exc, AgentRequestError):
        return exc
    if isinstance(exc, FollowUpOperationError):
        return AgentRequestError(
            code="unsupported_or_ambiguous_request",
            message=redact_text(str(exc), max_length=300),
            trace_id=trace_id,
            status_code=422,
            cause=exc,
        )
    if isinstance(exc, PlannerClarification):
        return AgentRequestError(
            code="clarification_required",
            message=redact_text(str(exc), max_length=500),
            trace_id=trace_id,
            status_code=422,
            cause=exc,
        )
    if isinstance(exc, PlanningError):
        return AgentRequestError(
            code="unsupported_or_ambiguous_request",
            message=(
                "I could not form one governed analysis from that request. "
                "Please clarify the metric, grouping, or time period."
            ),
            trace_id=trace_id,
            status_code=422,
            cause=exc,
        )
    if isinstance(
        exc,
        (
            asyncpg.PostgresError,
            ConnectionError,
            TimeoutError,
        ),
    ):
        return AgentRequestError(
            code="dependency_unavailable",
            message=(
                "A required analysis service is temporarily unavailable. "
                "Please retry the request."
            ),
            trace_id=trace_id,
            status_code=503,
            retryable=True,
            cause=exc,
        )
    return AgentRequestError(
        code="agent_execution_failed",
        message=(
            "The analysis could not be completed safely. "
            "Use the trace ID when reviewing the failure."
        ),
        trace_id=trace_id,
        status_code=500,
        cause=exc,
    )


async def _attach_execution_hints(
    plan: AgentPlan,
    registry: SchemaRegistry,
    repository: GraphRepository,
) -> None:
    """Attach discovered physical hints without changing governed semantics."""

    required_tables: set[str] = set()
    if plan.semantic_query is not None:
        required_tables = compile_sql(
            plan.semantic_query,
            registry,
        ).required_tables
    elif plan.enumeration_dimension_iri is not None:
        required_tables = compile_dimension_values(
            plan.enumeration_dimension_iri,
            registry,
        ).required_tables
    elif plan.diagnostic_type == DECLINING_ENGAGEMENT:
        required_tables = compile_declining_engagement().required_tables
    elif plan.diagnostic_type == PRODUCT_RESTOCK_RISK:
        required_tables = compile_product_restock_risk().required_tables
    if not required_tables:
        return
    try:
        hints = await repository.table_hints(required_tables)
    except Exception:
        LOGGER.exception("Failed to load lower-authority execution hints")
        return
    plan.execution_hints = hints
    estimated_rows = [
        value
        for hint in hints.values()
        if isinstance(
            (value := hint.get("estimated_rows")),
            int,
        )
    ]
    largest_table = max(estimated_rows, default=0)
    if largest_table >= 1_000_000:
        plan.execution_timeout_ms = 15_000
    elif largest_table >= 100_000:
        plan.execution_timeout_ms = 10_000
