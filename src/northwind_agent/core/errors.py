"""Stable application error contracts for agent requests."""

from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """Machine-readable error detail returned to API clients."""

    code: str
    message: str
    trace_id: str | None = None
    retryable: bool = False


class ErrorResponse(BaseModel):
    """Top-level API error envelope."""

    error: ErrorDetail


class AgentRequestError(RuntimeError):
    """Sanitized terminal failure from one agent request."""

    def __init__(
        self,
        *,
        code: str,
        message: str,
        trace_id: str,
        status_code: int,
        retryable: bool = False,
        cause: Exception | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.trace_id = trace_id
        self.status_code = status_code
        self.retryable = retryable
        self.__cause__ = cause

    def response(self) -> ErrorResponse:
        return ErrorResponse(
            error=ErrorDetail(
                code=self.code,
                message=self.message,
                trace_id=self.trace_id,
                retryable=self.retryable,
            )
        )


def error_response_content(error: AgentRequestError) -> dict[str, Any]:
    """Serialize an agent request error for a JSON response."""

    return error.response().model_dump(mode="json")
