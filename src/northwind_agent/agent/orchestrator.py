"""Top-level agent request orchestration."""

import asyncio
import logging
from time import perf_counter

import asyncpg

from northwind_agent.agent.context import build_context
from northwind_agent.agent.executor import execute_plan
from northwind_agent.agent.model_client import ModelClient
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
from northwind_agent.agent.planner import PlanningError, create_plan
from northwind_agent.agent.response import compose_response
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
from northwind_agent.sql.compiler import compile_dimension_values, compile_sql
from northwind_agent.sql.diagnostics import (
    DECLINING_ENGAGEMENT,
    PRODUCT_RESTOCK_RISK,
    compile_declining_engagement,
    compile_product_restock_risk,
)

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
    try:
        with trace:
            with trace.span("guardrail.input"):
                input_decision = check_input(request.message)
            if input_decision.blocked:
                context = _blocked_context(request, input_decision)
                decisions = [input_decision]
            else:
                with trace.span("agent.session.load"):
                    session = (
                        await session_store.get(request.session_id)
                        if session_store is not None
                        and request.session_id is not None
                        else None
                    )
                with trace.span("agent.follow_up.extract"):
                    graph_repository = create_graph_repository(graph)
                    follow_up = await resolve_follow_up_hybrid(
                        request.message,
                        session,
                        model,
                        schema_registry,
                    )
                with trace.span("agent.context"):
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
                with trace.span("guardrail.retrieval"):
                    retrieval_decision = check_retrieved_content(context.objects)
                decisions = [input_decision, retrieval_decision]
                if retrieval_decision.blocked:
                    context.intent = IntentExtraction(
                        intent=IntentType.UNSAFE,
                        objective=request.message,
                        refusal_reason=retrieval_decision.reason,
                        chart_requested=False,
                    )
            with trace.span("agent.plan"):
                plan = create_plan(context, schema_registry)
            with trace.span("agent.execution_hints"):
                await _attach_execution_hints(
                    plan,
                    schema_registry,
                    create_graph_repository(graph),
                )
            with trace.span("guardrail.plan"):
                planning_decision = check_plan(plan)
                decisions.append(planning_decision)
                plan.policy_decisions = decisions
            if planning_decision.blocked:
                raise ValueError(planning_decision.reason)
            with trace.span(
                "agent.execute",
                metadata={"actions": [step.action.value for step in plan.steps]},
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
            with trace.span("agent.response"):
                response = compose_response(plan, context, execution)
                response.trace_id = trace.trace_id
            with trace.span("guardrail.output"):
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
            if (
                session_store is not None
                and request.session_id is not None
                and (
                    plan.semantic_query is not None
                    or plan.diagnostic_type is not None
                )
            ):
                with trace.span("agent.session.save"):
                    await session_store.save(
                        request.session_id,
                        SessionUpdate(
                            last_semantic_query=plan.semantic_query,
                            last_diagnostic_type=plan.diagnostic_type,
                            last_objective=plan.objective,
                            presentation={
                                "chart_requested": plan.chart_requested
                            },
                        ),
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
