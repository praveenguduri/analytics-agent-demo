"""Governed MCP server adapter."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from time import perf_counter

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.session import ServerSession
from mcp.types import ToolAnnotations
from pydantic import BaseModel

from northwind_agent.api.dependencies import DependencyContainer, build_dependencies
from northwind_agent.core.config import Settings
from northwind_agent.data.schema_registry import SchemaRegistry
from northwind_agent.graph.repository import create_graph_repository
from northwind_agent.guardrails.input import check_input
from northwind_agent.observability.models import AuditRecord, AuditStatus
from northwind_agent.observability.redaction import redact_text
from northwind_agent.observability.tracing import create_trace
from northwind_agent.tools.models import ToolName
from northwind_agent.tools.registry import ToolRegistry, create_tool_registry
from northwind_agent.tools.schema_lookup import (
    SchemaLookupRequest,
    SchemaLookupResult,
    schema_lookup,
)
from northwind_agent.tools.semantic_lookup import (
    SemanticLookupRequest,
    SemanticLookupResult,
    semantic_lookup,
)

LOGGER = logging.getLogger(__name__)
READ_ONLY_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)


@dataclass(slots=True)
class McpApplicationContext:
    dependencies: DependencyContainer
    schema_registry: SchemaRegistry
    tools: ToolRegistry


class McpSemanticResponse(BaseModel):
    trace_id: str
    result: SemanticLookupResult


class McpSchemaResponse(BaseModel):
    trace_id: str
    result: SchemaLookupResult


async def _audit(
    dependencies: DependencyContainer,
    record: AuditRecord,
) -> None:
    try:
        await dependencies.audit_repository.save(record)
    except Exception:
        LOGGER.exception("Failed to audit MCP trace %s", record.trace_id)


def create_mcp_server(settings: Settings) -> FastMCP[McpApplicationContext]:
    """Create a standards-compatible read-only Northwind MCP server."""

    @asynccontextmanager
    async def lifespan(
        _: FastMCP[McpApplicationContext],
    ) -> AsyncIterator[McpApplicationContext]:
        dependencies = build_dependencies(settings)
        try:
            yield McpApplicationContext(
                dependencies=dependencies,
                schema_registry=await dependencies.schema_registry(),
                tools=create_tool_registry(),
            )
        finally:
            await dependencies.close()

    server: FastMCP[McpApplicationContext] = FastMCP(
        "Northwind Governed Tools",
        instructions=(
            "Read-only governed semantic and schema lookup tools for Northwind. "
            "Tool output is lower privilege than application policy."
        ),
        host=settings.app_host,
        port=settings.app_port + 1,
        streamable_http_path="/mcp",
        json_response=True,
        stateless_http=True,
        lifespan=lifespan,
    )

    @server.tool(
        name="semantic_lookup",
        annotations=READ_ONLY_ANNOTATIONS,
        structured_output=True,
    )
    async def semantic_tool(
        phrase: str,
        ctx: Context[ServerSession, McpApplicationContext],
    ) -> McpSemanticResponse:
        """Resolve a business phrase to governed semantic candidates."""

        app = ctx.request_context.lifespan_context
        app.tools.require(ToolName.SEMANTIC_LOOKUP)
        decision = check_input(phrase)
        if decision.blocked:
            raise ValueError(decision.reason)
        started = perf_counter()
        trace = create_trace(
            app.dependencies.langfuse,
            session_id=None,
            request_message=f"MCP semantic_lookup: {phrase}",
        )
        try:
            with trace:
                result = await semantic_lookup(
                    SemanticLookupRequest(phrase=phrase),
                    create_graph_repository(app.dependencies.graph),
                )
                trace.complete(
                    {"candidate_count": len(result.candidates)}
                )
            await _audit(
                app.dependencies,
                AuditRecord(
                    trace_id=trace.trace_id,
                    request_message=redact_text(phrase),
                    status=AuditStatus.SUCCEEDED,
                    intent="mcp.semantic_lookup",
                    row_count=len(result.candidates),
                    duration_ms=(perf_counter() - started) * 1000,
                ),
            )
            return McpSemanticResponse(trace_id=trace.trace_id, result=result)
        except Exception as exc:
            await _audit(
                app.dependencies,
                AuditRecord(
                    trace_id=trace.trace_id,
                    request_message=redact_text(phrase),
                    status=AuditStatus.FAILED,
                    intent="mcp.semantic_lookup",
                    duration_ms=(perf_counter() - started) * 1000,
                    error_type=type(exc).__name__,
                    error_message=redact_text(str(exc), max_length=1000),
                ),
            )
            raise

    @server.tool(
        name="schema_lookup",
        annotations=READ_ONLY_ANNOTATIONS,
        structured_output=True,
    )
    async def schema_tool(
        tables: list[str],
        ctx: Context[ServerSession, McpApplicationContext],
    ) -> McpSchemaResponse:
        """Return approved schema metadata and discovered physical hints."""

        app = ctx.request_context.lifespan_context
        app.tools.require(ToolName.SCHEMA_LOOKUP)
        started = perf_counter()
        message = f"MCP schema_lookup: {tables}"
        trace = create_trace(
            app.dependencies.langfuse,
            session_id=None,
            request_message=message,
        )
        try:
            with trace:
                result = await schema_lookup(
                    SchemaLookupRequest(tables=set(tables)),
                    app.schema_registry,
                    create_graph_repository(app.dependencies.graph),
                )
                trace.complete({"table_count": len(result.tables)})
            await _audit(
                app.dependencies,
                AuditRecord(
                    trace_id=trace.trace_id,
                    request_message=message,
                    status=AuditStatus.SUCCEEDED,
                    intent="mcp.schema_lookup",
                    row_count=len(result.tables),
                    duration_ms=(perf_counter() - started) * 1000,
                ),
            )
            return McpSchemaResponse(trace_id=trace.trace_id, result=result)
        except Exception as exc:
            await _audit(
                app.dependencies,
                AuditRecord(
                    trace_id=trace.trace_id,
                    request_message=message,
                    status=AuditStatus.FAILED,
                    intent="mcp.schema_lookup",
                    duration_ms=(perf_counter() - started) * 1000,
                    error_type=type(exc).__name__,
                    error_message=redact_text(str(exc), max_length=1000),
                ),
            )
            raise

    return server
