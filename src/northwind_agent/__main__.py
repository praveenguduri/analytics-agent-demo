"""Package entry point."""

import uvicorn

from northwind_agent.core.config import load_settings


def main() -> None:
    settings = load_settings()
    uvicorn.run(
        "northwind_agent.api.app:create_app",
        factory=True,
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.app_reload,
    )


if __name__ == "__main__":
    main()
