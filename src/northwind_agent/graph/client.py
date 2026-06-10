"""Neo4j connection lifecycle."""

from time import perf_counter

from neo4j import AsyncDriver, AsyncGraphDatabase

from northwind_agent.core.models import ServiceState, ServiceStatus


class GraphClient:
    """Neo4j async driver with connectivity checks."""

    def __init__(
        self,
        uri: str,
        username: str,
        password: str,
        timeout_seconds: float,
    ) -> None:
        self._timeout_seconds = timeout_seconds
        self._driver: AsyncDriver = AsyncGraphDatabase.driver(
            uri,
            auth=(username, password),
            connection_timeout=timeout_seconds,
        )

    @property
    def driver(self) -> AsyncDriver:
        return self._driver

    async def close(self) -> None:
        await self._driver.close()

    async def ping(self) -> ServiceStatus:
        started = perf_counter()
        try:
            await self._driver.verify_connectivity()
        except Exception as exc:
            return ServiceStatus(
                name="neo4j",
                state=ServiceState.DOWN,
                detail=type(exc).__name__,
                latency_ms=(perf_counter() - started) * 1000,
            )
        return ServiceStatus(
            name="neo4j",
            state=ServiceState.UP,
            latency_ms=(perf_counter() - started) * 1000,
        )


def create_graph_client(
    uri: str,
    username: str,
    password: str,
    timeout_seconds: float,
) -> GraphClient:
    """Create the Neo4j runtime graph client."""

    return GraphClient(
        uri=uri,
        username=username,
        password=password,
        timeout_seconds=timeout_seconds,
    )
