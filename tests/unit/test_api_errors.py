"""Structured agent error contract tests."""

import asyncpg

from northwind_agent.agent.orchestrator import _request_error
from northwind_agent.agent.planner import PlanningError


def test_planning_failure_returns_actionable_non_retryable_error() -> None:
    error = _request_error(
        PlanningError("Analysis must resolve to exactly one governed metric"),
        "trace-planning",
    )

    assert error.status_code == 422
    assert error.code == "unsupported_or_ambiguous_request"
    assert error.retryable is False
    assert error.response().error.trace_id == "trace-planning"
    assert "clarify" in error.message.lower()


def test_dependency_failure_returns_retryable_error() -> None:
    error = _request_error(
        asyncpg.CannotConnectNowError("database unavailable"),
        "trace-dependency",
    )

    assert error.status_code == 503
    assert error.code == "dependency_unavailable"
    assert error.retryable is True
    assert "database unavailable" not in error.message


def test_unexpected_failure_does_not_expose_internal_message() -> None:
    error = _request_error(
        RuntimeError("password=secret internal stack detail"),
        "trace-internal",
    )

    assert error.status_code == 500
    assert error.code == "agent_execution_failed"
    assert "secret" not in error.message
