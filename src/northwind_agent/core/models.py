"""Shared service-health domain models."""

from enum import StrEnum

from pydantic import BaseModel, Field


class ServiceState(StrEnum):
    """Availability state for a runtime dependency."""

    UP = "up"
    DOWN = "down"


class ServiceStatus(BaseModel):
    """Connectivity result for one runtime dependency."""

    name: str
    state: ServiceState
    detail: str | None = None
    latency_ms: float | None = Field(default=None, ge=0)


class HealthResponse(BaseModel):
    """API health response."""

    status: str
    services: list[ServiceStatus] = Field(default_factory=list)
