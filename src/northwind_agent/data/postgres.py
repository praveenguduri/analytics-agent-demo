"""PostgreSQL connection and transaction lifecycle."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import re
from time import perf_counter

import asyncpg
from asyncpg import Connection, Pool

from northwind_agent.core.models import ServiceState, ServiceStatus


class PostgresClient:
    """Lazy asyncpg pool with a small connectivity contract."""

    def __init__(
        self,
        dsn: str,
        timeout_seconds: float,
        analytics_role: str,
    ) -> None:
        if not re.fullmatch(r"[a-z_][a-z0-9_]*", analytics_role):
            raise ValueError("ANALYTICS_DATABASE_ROLE must be a safe SQL role name")
        self._dsn = dsn
        self._timeout_seconds = timeout_seconds
        self.analytics_role = analytics_role
        self._pool: Pool | None = None

    async def connect(self) -> Pool:
        if self._pool is None:
            self._pool = await asyncpg.create_pool(
                dsn=self._dsn,
                min_size=1,
                max_size=5,
                command_timeout=self._timeout_seconds,
            )
        return self._pool

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[Connection]:
        """Acquire one pooled connection."""

        pool = await self.connect()
        async with pool.acquire() as connection:
            yield connection

    async def ping(self) -> ServiceStatus:
        started = perf_counter()
        try:
            pool = await self.connect()
            async with pool.acquire() as connection:
                async with connection.transaction(readonly=True):
                    await connection.execute(f"SET LOCAL ROLE {self.analytics_role}")
                    read_only = await connection.fetchval(
                        "SELECT current_setting('transaction_read_only')"
                    )
                    if read_only != "on":
                        raise PermissionError(
                            "Analytical transactions are not read-only"
                        )
                    await connection.fetchval("SELECT 1")
        except Exception as exc:
            return ServiceStatus(
                name="postgres",
                state=ServiceState.DOWN,
                detail=type(exc).__name__,
                latency_ms=(perf_counter() - started) * 1000,
            )
        return ServiceStatus(
            name="postgres",
            state=ServiceState.UP,
            latency_ms=(perf_counter() - started) * 1000,
        )


def create_postgres_pool(
    dsn: str,
    timeout_seconds: float,
    analytics_role: str = "northwind_agent_readonly",
) -> PostgresClient:
    """Create a lazy PostgreSQL client."""

    return PostgresClient(
        dsn=dsn,
        timeout_seconds=timeout_seconds,
        analytics_role=analytics_role,
    )
