"""Observability isolation and redaction tests."""

from typing import cast

import pytest

from northwind_agent.agent.orchestrator import _save_audit
from northwind_agent.observability.audit import AuditRepository
from northwind_agent.observability.langfuse import LangfuseClient
from northwind_agent.observability.models import AuditRecord, AuditStatus
from northwind_agent.observability.redaction import redact_payload, redact_text
from northwind_agent.observability.tracing import create_trace


class FailingAuditRepository:
    async def save(self, record: AuditRecord) -> None:
        del record
        raise RuntimeError("audit unavailable")


class FailingSdk:
    def start_as_current_span(self, **kwargs: object) -> object:
        del kwargs
        raise RuntimeError("telemetry unavailable")


class FailingLangfuse:
    sdk = FailingSdk()


def test_redaction_removes_secrets_recursively() -> None:
    assert redact_text("api_key=abc password: hunter2") == (
        "api_key=[REDACTED] password: [REDACTED]"
    )
    assert redact_payload(
        {
            "authorization": "Bearer abc",
            "nested": ["token=xyz"],
        }
    ) == {
        "authorization": "[REDACTED]",
        "nested": ["token=[REDACTED]"],
    }


@pytest.mark.asyncio
async def test_audit_failure_does_not_escape() -> None:
    repository = cast(AuditRepository, FailingAuditRepository())

    await _save_audit(
        repository,
        AuditRecord(
            trace_id="a" * 32,
            request_message="Show revenue.",
            status=AuditStatus.SUCCEEDED,
            duration_ms=1,
        ),
    )


def test_langfuse_failure_falls_back_to_local_trace_id() -> None:
    trace = create_trace(
        cast(LangfuseClient, FailingLangfuse()),
        session_id=None,
        request_message="Show revenue.",
    )

    with trace:
        with trace.span("agent.context"):
            pass
        trace.complete({"row_count": 1})

    assert len(trace.trace_id) == 32
