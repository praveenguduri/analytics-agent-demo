"""Durable trace inspection API tests."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import cast

from fastapi import FastAPI
from fastapi.testclient import TestClient

from northwind_agent.api.dependencies import DependencyContainer, get_dependencies
from northwind_agent.api.routes import create_router
from northwind_agent.observability.models import AuditRecord, AuditStatus
from northwind_agent.memory.models import SessionContext


class FakeAuditRepository:
    async def list_recent(self, limit: int = 50) -> list[AuditRecord]:
        record = await self.get("known")
        return [record] if record is not None and limit > 0 else []

    async def get(self, trace_id: str) -> AuditRecord | None:
        if trace_id == "known":
            return AuditRecord(
                trace_id=trace_id,
                request_message="Show revenue.",
                status=AuditStatus.SUCCEEDED,
                duration_ms=12.5,
                row_count=8,
                plan={
                    "policy_decisions": [
                        {
                            "policy_id": "input.request",
                            "stage": "input",
                            "outcome": "allow",
                            "reason": "Allowed.",
                        }
                    ]
                },
            )
        return None


class FakeDependencies:
    audit_repository = FakeAuditRepository()
    session_store: "FakeSessionStore"


class FakeSessionStore:
    async def get(self, session_id: str) -> SessionContext | None:
        if session_id != "known":
            return None
        now = datetime.now(UTC)
        return SessionContext(
            session_id=session_id,
            last_objective="Show revenue.",
            presentation={"chart_requested": False},
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(hours=1),
        )


def build_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield

    app = FastAPI(lifespan=lifespan)
    app.include_router(create_router(), prefix="/api/v1")
    fake = FakeDependencies()
    fake.session_store = FakeSessionStore()
    dependencies = cast(DependencyContainer, fake)
    app.dependency_overrides[get_dependencies] = lambda: dependencies
    return app


def test_trace_detail_returns_durable_record() -> None:
    with TestClient(build_app()) as client:
        response = client.get("/api/v1/traces/known")

    assert response.status_code == 200
    assert response.json()["trace_id"] == "known"
    assert response.json()["row_count"] == 8


def test_recent_traces_returns_durable_records() -> None:
    with TestClient(build_app()) as client:
        response = client.get("/api/v1/traces?limit=10")

    assert response.status_code == 200
    assert [record["trace_id"] for record in response.json()] == ["known"]


def test_trace_detail_returns_not_found() -> None:
    with TestClient(build_app()) as client:
        response = client.get("/api/v1/traces/missing")

    assert response.status_code == 404


def test_session_detail_returns_active_context() -> None:
    with TestClient(build_app()) as client:
        response = client.get("/api/v1/sessions/known")

    assert response.status_code == 200
    assert response.json()["session_id"] == "known"
    assert response.json()["presentation"]["chart_requested"] is False


def test_session_detail_returns_not_found_for_missing_or_expired() -> None:
    with TestClient(build_app()) as client:
        response = client.get("/api/v1/sessions/missing")

    assert response.status_code == 404


def test_trace_policy_view_returns_structured_decisions() -> None:
    with TestClient(build_app()) as client:
        response = client.get("/api/v1/traces/known/policies")

    assert response.status_code == 200
    assert response.json() == {
        "trace_id": "known",
        "decisions": [
            {
                "policy_id": "input.request",
                "stage": "input",
                "outcome": "allow",
                "reason": "Allowed.",
            }
        ],
    }
