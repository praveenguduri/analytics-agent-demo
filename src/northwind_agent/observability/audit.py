"""Durable PostgreSQL audit storage."""

import json

from northwind_agent.data.postgres import PostgresClient
from northwind_agent.observability.models import AuditRecord


class AuditRepository:
    """Persist one terminal record for each agent trace."""

    def __init__(self, postgres: PostgresClient) -> None:
        self._postgres = postgres

    async def save(self, record: AuditRecord) -> None:
        async with self._postgres.acquire() as connection:
            await connection.execute(
                """
                INSERT INTO agent_runtime.request_audit (
                    trace_id,
                    session_id,
                    request_message,
                    status,
                    intent,
                    plan,
                    technical_flow,
                    sql_statement,
                    row_count,
                    duration_ms,
                    error_type,
                    error_message
                )
                VALUES (
                    $1, $2, $3, $4, $5, $6::jsonb, $7::jsonb,
                    $8, $9, $10, $11, $12
                )
                ON CONFLICT (trace_id) DO UPDATE
                SET status = EXCLUDED.status,
                    intent = EXCLUDED.intent,
                    plan = EXCLUDED.plan,
                    technical_flow = EXCLUDED.technical_flow,
                    sql_statement = EXCLUDED.sql_statement,
                    row_count = EXCLUDED.row_count,
                    duration_ms = EXCLUDED.duration_ms,
                    error_type = EXCLUDED.error_type,
                    error_message = EXCLUDED.error_message
                """,
                record.trace_id,
                record.session_id,
                record.request_message,
                record.status.value,
                record.intent,
                json.dumps(record.plan) if record.plan is not None else None,
                (
                    json.dumps(record.technical_flow)
                    if record.technical_flow is not None
                    else None
                ),
                record.sql_statement,
                record.row_count,
                record.duration_ms,
                record.error_type,
                record.error_message,
            )

    async def get(self, trace_id: str) -> AuditRecord | None:
        async with self._postgres.acquire() as connection:
            record = await connection.fetchrow(
                """
                SELECT trace_id,
                       session_id,
                       request_message,
                       status,
                       intent,
                       plan,
                       technical_flow,
                       sql_statement,
                       row_count,
                       duration_ms,
                       error_type,
                       error_message,
                       created_at
                FROM agent_runtime.request_audit
                WHERE trace_id = $1
                """,
                trace_id,
            )
        if record is None:
            return None
        payload = dict(record)
        plan = payload.get("plan")
        if isinstance(plan, str):
            payload["plan"] = json.loads(plan)
        technical_flow = payload.get("technical_flow")
        if isinstance(technical_flow, str):
            payload["technical_flow"] = json.loads(technical_flow)
        return AuditRecord.model_validate(payload)

    async def list_recent(self, limit: int = 50) -> list[AuditRecord]:
        """Return recent terminal audit records for operator inspection."""

        async with self._postgres.acquire() as connection:
            records = await connection.fetch(
                """
                SELECT trace_id,
                       session_id,
                       request_message,
                       status,
                       intent,
                       plan,
                       technical_flow,
                       sql_statement,
                       row_count,
                       duration_ms,
                       error_type,
                       error_message,
                       created_at
                FROM agent_runtime.request_audit
                ORDER BY created_at DESC
                LIMIT $1
                """,
                limit,
            )
        results: list[AuditRecord] = []
        for record in records:
            payload = dict(record)
            plan = payload.get("plan")
            if isinstance(plan, str):
                payload["plan"] = json.loads(plan)
            technical_flow = payload.get("technical_flow")
            if isinstance(technical_flow, str):
                payload["technical_flow"] = json.loads(technical_flow)
            results.append(AuditRecord.model_validate(payload))
        return results


def create_audit_repository(postgres: PostgresClient) -> AuditRepository:
    """Create durable audit storage."""

    return AuditRepository(postgres)
