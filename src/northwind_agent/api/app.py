"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from northwind_agent.api.dependencies import build_dependencies
from northwind_agent.api.routes import create_router
from northwind_agent.core.config import Settings, load_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the backend API with process-scoped dependencies."""

    resolved_settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = resolved_settings
        app.state.dependencies = build_dependencies(resolved_settings)
        try:
            yield
        finally:
            await app.state.dependencies.close()

    app = FastAPI(
        title="Northwind AI-on-BI Agent",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(create_router(), prefix="/api/v1")
    frontend_dir = Path(
        os.getenv(
            "NORTHWIND_FRONTEND_DIR",
            str(Path.cwd() / "frontend" / "dist"),
        )
    )
    if (frontend_dir / "index.html").is_file():
        app.mount(
            "/",
            StaticFiles(directory=frontend_dir, html=True),
            name="frontend",
        )
    return app
