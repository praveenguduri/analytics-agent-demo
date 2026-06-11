"""Package entry point."""

import os

import uvicorn

from northwind_agent.core.config import load_settings


def main() -> None:
    settings = load_settings()
    cloud_run_port = os.getenv("PORT")
    uvicorn.run(
        "northwind_agent.api.app:create_app",
        factory=True,
        host="0.0.0.0" if cloud_run_port else settings.app_host,
        port=int(cloud_run_port) if cloud_run_port else settings.app_port,
        reload=settings.app_reload,
    )


if __name__ == "__main__":
    main()
