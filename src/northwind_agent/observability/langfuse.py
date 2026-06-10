"""Langfuse integration and readiness probing."""

from time import perf_counter

import httpx
from langfuse import Langfuse

from northwind_agent.core.models import ServiceState, ServiceStatus


class LangfuseClient:
    """Own the Langfuse SDK and its HTTP readiness probe."""

    def __init__(
        self,
        host: str,
        public_key: str,
        secret_key: str,
        timeout_seconds: float,
    ) -> None:
        normalized_host = host.rstrip("/")
        self.sdk = Langfuse(
            host=normalized_host,
            public_key=public_key,
            secret_key=secret_key,
        )
        self._http = httpx.AsyncClient(
            base_url=normalized_host,
            timeout=timeout_seconds,
        )

    async def close(self) -> None:
        self.sdk.flush()
        self.sdk.shutdown()
        await self._http.aclose()

    async def ping(self) -> ServiceStatus:
        started = perf_counter()
        try:
            response = await self._http.get("/api/public/health")
            response.raise_for_status()
        except Exception as exc:
            return ServiceStatus(
                name="langfuse",
                state=ServiceState.DOWN,
                detail=type(exc).__name__,
                latency_ms=(perf_counter() - started) * 1000,
            )
        return ServiceStatus(
            name="langfuse",
            state=ServiceState.UP,
            latency_ms=(perf_counter() - started) * 1000,
        )


def create_langfuse_client(
    host: str,
    public_key: str,
    secret_key: str,
    timeout_seconds: float,
) -> LangfuseClient:
    """Create a Langfuse SDK wrapper."""

    return LangfuseClient(
        host=host,
        public_key=public_key,
        secret_key=secret_key,
        timeout_seconds=timeout_seconds,
    )
