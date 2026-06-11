"""API dependency construction and lifecycle."""

import asyncio
from dataclasses import dataclass
from typing import Protocol, cast

from fastapi import Request

from northwind_agent.agent.model_client import ModelClient, create_model_client
from northwind_agent.core.config import Settings
from northwind_agent.core.models import ServiceStatus
from northwind_agent.core.paths import asset_path
from northwind_agent.data.postgres import PostgresClient, create_postgres_pool
from northwind_agent.data.catalog import inspect_catalog
from northwind_agent.data.schema_registry import SchemaRegistry, load_schema_registry
from northwind_agent.graph.client import GraphClient, create_graph_client
from northwind_agent.memory.session_store import SessionStore, create_session_store
from northwind_agent.observability.langfuse import LangfuseClient, create_langfuse_client
from northwind_agent.observability.audit import (
    AuditRepository,
    create_audit_repository,
)
from northwind_agent.ontology.compiler import load_mapping_bundle

class HealthDependency(Protocol):
    async def ping(self) -> ServiceStatus: ...

    async def close(self) -> None: ...


@dataclass(slots=True)
class DependencyContainer:
    """Process-scoped backend dependencies."""

    postgres: PostgresClient
    graph: GraphClient
    model: ModelClient
    langfuse: LangfuseClient
    session_store: SessionStore
    audit_repository: AuditRepository
    _schema_registry: SchemaRegistry | None = None
    _registry_lock: asyncio.Lock | None = None

    async def readiness(self) -> list[ServiceStatus]:
        return list(
            await asyncio.gather(
                self.postgres.ping(),
                self.graph.ping(),
                self.model.ping(),
                self.langfuse.ping(),
            )
        )

    async def close(self) -> None:
        await asyncio.gather(
            self.postgres.close(),
            self.graph.close(),
            self.model.close(),
            self.langfuse.close(),
        )

    async def schema_registry(self) -> SchemaRegistry:
        """Load and cache the catalog-validated governed schema."""

        if self._schema_registry is not None:
            return self._schema_registry
        if self._registry_lock is None:
            self._registry_lock = asyncio.Lock()
        async with self._registry_lock:
            if self._schema_registry is None:
                async with self.postgres.acquire() as connection:
                    catalog = await inspect_catalog(connection)
                self._schema_registry = load_schema_registry(
                    catalog,
                    load_mapping_bundle(asset_path("mappings")),
                )
        return self._schema_registry


def build_dependencies(settings: Settings) -> DependencyContainer:
    """Build process-scoped clients without opening network connections."""

    timeout = settings.service_timeout_seconds
    postgres = create_postgres_pool(
        dsn=settings.postgres_dsn.get_secret_value(),
        timeout_seconds=timeout,
        analytics_role=settings.analytics_database_role,
    )
    return DependencyContainer(
        postgres=postgres,
        graph=create_graph_client(
            uri=settings.neo4j_uri,
            username=settings.neo4j_username,
            password=settings.neo4j_password.get_secret_value(),
            timeout_seconds=timeout,
        ),
        model=create_model_client(
            base_url=settings.model_base_url,
            api_key=settings.model_api_key.get_secret_value(),
            model_name=settings.model_name,
            timeout_seconds=settings.model_timeout_seconds,
            llm_planner_enabled=settings.llm_planner_enabled,
        ),
        langfuse=create_langfuse_client(
            host=settings.langfuse_host,
            public_key=settings.langfuse_public_key.get_secret_value(),
            secret_key=settings.langfuse_secret_key.get_secret_value(),
            timeout_seconds=timeout,
        ),
        session_store=create_session_store(
            postgres,
            settings.session_ttl_seconds,
        ),
        audit_repository=create_audit_repository(postgres),
    )


def get_dependencies(request: Request) -> DependencyContainer:
    """Return the application dependency container."""

    return cast(DependencyContainer, request.app.state.dependencies)
