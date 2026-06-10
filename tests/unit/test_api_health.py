"""API liveness and readiness tests."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.testclient import TestClient

from northwind_agent.api.dependencies import get_dependencies
from northwind_agent.api.routes import create_router
from northwind_agent.core.models import ServiceState, ServiceStatus


class FakeDependencies:
    def __init__(self, states: list[ServiceState]) -> None:
        names = ["postgres", "neo4j", "model", "langfuse"]
        self._services = [
            ServiceStatus(name=name, state=state) for name, state in zip(names, states, strict=True)
        ]

    async def readiness(self) -> list[ServiceStatus]:
        return self._services


def build_app(dependencies: FakeDependencies) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield

    app = FastAPI(lifespan=lifespan)
    app.include_router(create_router(), prefix="/api/v1")
    app.dependency_overrides[get_dependencies] = lambda: dependencies
    return app


def test_liveness_does_not_require_external_services() -> None:
    app = build_app(FakeDependencies([ServiceState.DOWN] * 4))

    with TestClient(app) as client:
        response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "services": []}


def test_readiness_is_ready_when_all_services_are_up() -> None:
    app = build_app(FakeDependencies([ServiceState.UP] * 4))

    with TestClient(app) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_readiness_is_degraded_when_a_service_is_down() -> None:
    app = build_app(
        FakeDependencies(
            [
                ServiceState.UP,
                ServiceState.UP,
                ServiceState.DOWN,
                ServiceState.UP,
            ]
        )
    )

    with TestClient(app) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["services"][2]["name"] == "model"
