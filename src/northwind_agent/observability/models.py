"""Trace and durable audit models."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class AuditStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class AuditRecord(BaseModel):
    trace_id: str
    session_id: str | None = None
    request_message: str
    status: AuditStatus
    intent: str | None = None
    plan: dict[str, object] | None = None
    technical_flow: dict[str, object] | None = None
    sql_statement: str | None = None
    row_count: int | None = Field(default=None, ge=0)
    duration_ms: float = Field(ge=0)
    error_type: str | None = None
    error_message: str | None = None
    created_at: datetime | None = None
