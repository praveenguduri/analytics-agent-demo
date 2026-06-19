"""HTTP route definitions."""

from secrets import token_hex

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import JSONResponse

from northwind_agent.agent.models import AgentRequest, AgentResponse
from northwind_agent.agent.orchestrator import run_agent
from northwind_agent.api.dependencies import DependencyContainer, get_dependencies
from northwind_agent.api.semantic_runtime import (
    OntologySummary,
    RuntimeEntity,
    RuntimeMetric,
    list_entities,
    list_metrics,
    ontology_summary,
)
from northwind_agent.core.models import HealthResponse, ServiceState
from northwind_agent.core.errors import (
    AgentRequestError,
    ErrorResponse,
    error_response_content,
)
from northwind_agent.guardrails.models import PolicyDecision, SafetyView
from northwind_agent.observability.models import AuditRecord
from northwind_agent.memory.models import SessionContext
from northwind_agent.graph.repository import create_graph_repository


def create_router() -> APIRouter:
    """Create the initial backend routes."""

    router = APIRouter()

    @router.get("/health/live", response_model=HealthResponse)
    async def liveness() -> HealthResponse:
        return HealthResponse(status="ok")

    @router.get("/health/ready", response_model=HealthResponse)
    async def readiness(
        response: Response,
        dependencies: DependencyContainer = Depends(get_dependencies),
    ) -> HealthResponse:
        services = await dependencies.readiness()
        ready = all(service.state is ServiceState.UP for service in services)
        if not ready:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(
            status="ready" if ready else "degraded",
            services=services,
        )

    @router.post(
        "/chat",
        response_model=AgentResponse,
        responses={
            422: {"model": ErrorResponse},
            500: {"model": ErrorResponse},
            503: {"model": ErrorResponse},
        },
    )
    async def chat(
        request: AgentRequest,
        dependencies: DependencyContainer = Depends(get_dependencies),
    ) -> AgentResponse | JSONResponse:
        try:
            registry = await dependencies.schema_registry()
            return await run_agent(
                request,
                model=dependencies.model,
                graph=dependencies.graph,
                postgres=dependencies.postgres,
                schema_registry=registry,
                session_store=dependencies.session_store,
                audit_repository=dependencies.audit_repository,
                langfuse=dependencies.langfuse,
            )
        except AgentRequestError as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content=error_response_content(exc),
            )
        except Exception as exc:
            error = AgentRequestError(
                code="dependency_initialization_failed",
                message=(
                    "The analysis runtime could not initialize a required "
                    "dependency. Please retry the request."
                ),
                trace_id=token_hex(16),
                status_code=503,
                retryable=True,
                cause=exc,
            )
            return JSONResponse(
                status_code=error.status_code,
                content=error_response_content(error),
            )

    @router.get("/traces", response_model=list[AuditRecord])
    async def recent_traces(
        limit: int = 50,
        dependencies: DependencyContainer = Depends(get_dependencies),
    ) -> list[AuditRecord]:
        bounded_limit = min(max(limit, 1), 200)
        return await dependencies.audit_repository.list_recent(bounded_limit)

    @router.get("/traces/{trace_id}", response_model=AuditRecord)
    async def trace_detail(
        trace_id: str,
        dependencies: DependencyContainer = Depends(get_dependencies),
    ) -> AuditRecord:
        record = await dependencies.audit_repository.get(trace_id)
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Trace not found",
            )
        return record

    @router.get("/sessions/{session_id}", response_model=SessionContext)
    async def session_detail(
        session_id: str,
        dependencies: DependencyContainer = Depends(get_dependencies),
    ) -> SessionContext:
        session = await dependencies.session_store.get(session_id)
        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Session not found or expired",
            )
        return session

    @router.get("/traces/{trace_id}/policies", response_model=SafetyView)
    async def trace_policies(
        trace_id: str,
        dependencies: DependencyContainer = Depends(get_dependencies),
    ) -> SafetyView:
        record = await dependencies.audit_repository.get(trace_id)
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Trace not found",
            )
        plan = record.plan or {}
        raw_decisions = plan.get("policy_decisions", [])
        decisions = (
            [
                PolicyDecision.model_validate(decision)
                for decision in raw_decisions
            ]
            if isinstance(raw_decisions, list)
            else []
        )
        return SafetyView(trace_id=trace_id, decisions=decisions)

    @router.get("/semantic/metrics", response_model=list[RuntimeMetric])
    async def semantic_metrics(
        dependencies: DependencyContainer = Depends(get_dependencies),
    ) -> list[RuntimeMetric]:
        registry = await dependencies.schema_registry()
        return await list_metrics(
            registry,
            create_graph_repository(dependencies.graph),
        )

    @router.get("/semantic/entities", response_model=list[RuntimeEntity])
    async def semantic_entities(
        dependencies: DependencyContainer = Depends(get_dependencies),
    ) -> list[RuntimeEntity]:
        registry = await dependencies.schema_registry()
        return await list_entities(
            registry,
            create_graph_repository(dependencies.graph),
        )

    @router.get("/semantic/ontology", response_model=OntologySummary)
    async def semantic_ontology() -> OntologySummary:
        return ontology_summary()

    return router
