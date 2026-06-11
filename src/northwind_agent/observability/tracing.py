"""Application trace lifecycle and event emission."""

from contextlib import AbstractContextManager, nullcontext
from contextvars import ContextVar, Token
import logging
from types import TracebackType
from typing import Any, Literal, cast
from uuid import uuid4

from opentelemetry import context as otel_context
from opentelemetry.context import Context

from northwind_agent.observability.langfuse import LangfuseClient
from northwind_agent.observability.redaction import redact_payload

LOGGER = logging.getLogger(__name__)
ObservationType = Literal[
    "span",
    "agent",
    "tool",
    "chain",
    "retriever",
    "evaluator",
    "guardrail",
]
ObservationLevel = Literal["DEBUG", "DEFAULT", "WARNING", "ERROR"]
CURRENT_AGENT_TRACE: ContextVar["AgentTrace | None"] = ContextVar(
    "current_agent_trace",
    default=None,
)


class AgentTrace:
    """Share one trace ID across Langfuse, audit storage, and API responses."""

    def __init__(
        self,
        client: LangfuseClient | None,
        *,
        session_id: str | None,
        request_message: str,
    ) -> None:
        self.trace_id = uuid4().hex
        self._client = client
        self._session_id = session_id
        self._request_message = request_message
        self._root: AbstractContextManager[Any] | None = None
        self._context_token: Token[Context] | None = None
        self._trace_token: Token[AgentTrace | None] | None = None

    def __enter__(self) -> "AgentTrace":
        self._trace_token = CURRENT_AGENT_TRACE.set(self)
        if self._client is not None:
            try:
                self._context_token = otel_context.attach(Context())
                self._root = self._client.sdk.start_as_current_span(
                    name="agent.request",
                    input=redact_payload({"message": self._request_message}),
                )
                self._root.__enter__()
                generated_trace_id = self._client.sdk.get_current_trace_id()
                if generated_trace_id is not None:
                    self.trace_id = generated_trace_id
                self._client.sdk.update_current_trace(
                    name="northwind-agent",
                    session_id=self._session_id,
                    input=redact_payload({"message": self._request_message}),
                    tags=["governed-agent"],
                )
            except Exception:
                LOGGER.exception("Failed to start Langfuse trace %s", self.trace_id)
                self._client = None
                self._root = None
                if self._context_token is not None:
                    otel_context.detach(self._context_token)
                    self._context_token = None
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._client is not None:
            try:
                self._client.sdk.update_current_span(
                    level="ERROR" if exc is not None else "DEFAULT",
                    status_message=(
                        type(exc).__name__ if exc is not None else "completed"
                    ),
                )
            except Exception:
                LOGGER.exception("Failed to update Langfuse trace %s", self.trace_id)
        if self._root is not None:
            try:
                self._root.__exit__(exc_type, exc, traceback)
            except Exception:
                LOGGER.exception("Failed to close Langfuse trace %s", self.trace_id)
        if self._context_token is not None:
            otel_context.detach(self._context_token)
            self._context_token = None
        if self._trace_token is not None:
            CURRENT_AGENT_TRACE.reset(self._trace_token)
            self._trace_token = None

    def span(
        self,
        name: str,
        *,
        input: object | None = None,
        metadata: object | None = None,
        as_type: ObservationType = "span",
    ) -> AbstractContextManager[Any]:
        if self._client is None:
            return nullcontext()
        try:
            return cast(
                AbstractContextManager[Any],
                self._client.sdk.start_as_current_observation(
                    name=name,
                    as_type=as_type,
                    input=redact_payload(input),
                    metadata=redact_payload(metadata),
                ),
            )
        except Exception:
            LOGGER.exception(
                "Failed to start Langfuse span %s for trace %s",
                name,
                self.trace_id,
            )
            return nullcontext()

    def generation(
        self,
        name: str,
        *,
        input: object,
        model: str,
        model_parameters: dict[str, object],
        metadata: object | None = None,
    ) -> AbstractContextManager[Any]:
        if self._client is None:
            return nullcontext()
        try:
            return cast(
                AbstractContextManager[Any],
                self._client.sdk.start_as_current_generation(
                    name=name,
                    input=redact_payload(input),
                    metadata=redact_payload(metadata),
                    model=model,
                    model_parameters=cast(
                        dict[str, str | int | bool | list[str] | None],
                        model_parameters,
                    ),
                ),
            )
        except Exception:
            LOGGER.exception(
                "Failed to start Langfuse generation %s for trace %s",
                name,
                self.trace_id,
            )
            return nullcontext()

    def update_span(
        self,
        *,
        output: object | None = None,
        metadata: object | None = None,
        level: ObservationLevel | None = None,
        status_message: str | None = None,
    ) -> None:
        if self._client is None:
            return
        try:
            self._client.sdk.update_current_span(
                output=redact_payload(output),
                metadata=redact_payload(metadata),
                level=level,
                status_message=status_message,
            )
        except Exception:
            LOGGER.exception("Failed to update Langfuse span %s", self.trace_id)

    def update_generation(
        self,
        *,
        output: object | None = None,
        metadata: object | None = None,
        usage_details: dict[str, int] | None = None,
        level: ObservationLevel | None = None,
        status_message: str | None = None,
    ) -> None:
        if self._client is None:
            return
        try:
            self._client.sdk.update_current_generation(
                output=redact_payload(output),
                metadata=redact_payload(metadata),
                usage_details=usage_details,
                level=level,
                status_message=status_message,
            )
        except Exception:
            LOGGER.exception(
                "Failed to update Langfuse generation %s",
                self.trace_id,
            )

    def complete(self, output: object) -> None:
        if self._client is not None:
            try:
                self._client.sdk.update_current_trace(
                    output=redact_payload(output)
                )
            except Exception:
                LOGGER.exception(
                    "Failed to complete Langfuse trace %s",
                    self.trace_id,
                )


def create_trace(
    client: LangfuseClient | None,
    *,
    session_id: str | None,
    request_message: str,
) -> AgentTrace:
    """Create a trace that remains functional without Langfuse."""

    return AgentTrace(
        client,
        session_id=session_id,
        request_message=request_message,
    )


def current_trace() -> AgentTrace | None:
    """Return the request trace visible to nested model and tool clients."""

    return CURRENT_AGENT_TRACE.get()
