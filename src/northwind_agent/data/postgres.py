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
                await connection.fetchval("SELECT 1")
                role_status = await connection.fetchrow(
                    """
                    SELECT EXISTS (
                               SELECT 1
                               FROM pg_roles
                               WHERE rolname = $1
                                 AND NOT rolsuper
                                 AND NOT rolcreaterole
                                 AND NOT rolcreatedb
                           ) AS safe_role,
                           EXISTS (
                               SELECT 1
                               FROM pg_tables
                               WHERE schemaname = 'public'
                                 AND has_table_privilege(
                                     $1,
                                     format('%I.%I', schemaname, tablename),
                                     'INSERT,UPDATE,DELETE,TRUNCATE'
                                 )
                           ) AS can_write_public
                    """,
                    self.analytics_role,
                )
                if (
                    role_status is None
                    or not role_status["safe_role"]
                    or role_status["can_write_public"]
                ):
                    raise PermissionError(
                        "Configured analytical role is missing or write-capable"
                    )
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
