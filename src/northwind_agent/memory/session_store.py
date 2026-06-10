"""PostgreSQL-backed session-context storage."""

import json
from datetime import UTC, datetime, timedelta

from northwind_agent.data.postgres import PostgresClient
from northwind_agent.memory.models import SessionContext, SessionUpdate
from northwind_agent.semantic.query import SemanticQuery


class SessionStore:
    """Persist expiring conversation context outside transactional data."""

    def __init__(self, postgres: PostgresClient, ttl_seconds: int) -> None:
        self._postgres = postgres
        self._ttl = timedelta(seconds=ttl_seconds)

    async def get(self, session_id: str) -> SessionContext | None:
        async with self._postgres.acquire() as connection:
            record = await connection.fetchrow(
                """
                SELECT session_id,
                       last_semantic_query,
                       last_diagnostic_type,
                       last_objective,
                       presentation,
                       created_at,
                       updated_at,
                       expires_at
                FROM agent_runtime.session_context
                WHERE session_id = $1
                  AND expires_at > now()
                """,
                session_id,
            )
        if record is None:
            return None
        query_payload = record["last_semantic_query"]
        presentation_payload = record["presentation"]
        if isinstance(query_payload, str):
            query_payload = json.loads(query_payload)
        return SessionContext(
            session_id=record["session_id"],
            last_semantic_query=(
                SemanticQuery.model_validate(query_payload)
                if query_payload is not None
                else None
            ),
            last_diagnostic_type=record["last_diagnostic_type"],
            last_objective=record["last_objective"],
            presentation=(
                json.loads(presentation_payload)
                if isinstance(presentation_payload, str)
                else dict(presentation_payload)
            ),
            created_at=record["created_at"],
            updated_at=record["updated_at"],
            expires_at=record["expires_at"],
        )

    async def save(self, session_id: str, update: SessionUpdate) -> None:
        now = datetime.now(UTC)
        expires_at = now + self._ttl
        query_payload = (
            update.last_semantic_query.model_dump_json()
            if update.last_semantic_query is not None
            else None
        )
        async with self._postgres.acquire() as connection:
            await connection.execute(
                """
                INSERT INTO agent_runtime.session_context (
                    session_id,
                    last_semantic_query,
                    last_diagnostic_type,
                    last_objective,
                    presentation,
                    created_at,
                    updated_at,
                    expires_at
                )
                VALUES ($1, $2::jsonb, $3, $4, $5::jsonb, $6, $6, $7)
                ON CONFLICT (session_id) DO UPDATE
                SET last_semantic_query = EXCLUDED.last_semantic_query,
                    last_diagnostic_type = EXCLUDED.last_diagnostic_type,
                    last_objective = EXCLUDED.last_objective,
                    presentation = EXCLUDED.presentation,
                    updated_at = EXCLUDED.updated_at,
                    expires_at = EXCLUDED.expires_at
                """,
                session_id,
                query_payload,
                update.last_diagnostic_type,
                update.last_objective,
                json.dumps(update.presentation),
                now,
                expires_at,
            )


def create_session_store(
    postgres: PostgresClient,
    ttl_seconds: int,
) -> SessionStore:
    """Create a PostgreSQL-backed session store."""

    return SessionStore(postgres, ttl_seconds)
