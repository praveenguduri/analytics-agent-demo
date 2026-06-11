"""Production frontend mounting tests."""

from pathlib import Path

from fastapi.testclient import TestClient

from northwind_agent.api.app import create_app
from tests.unit.test_config import build_settings


def test_app_mounts_built_frontend(
    monkeypatch,
    tmp_path: Path,
) -> None:
    frontend = tmp_path / "dist"
    frontend.mkdir()
    (frontend / "index.html").write_text(
        "<html><body>Northwind UI</body></html>",
        encoding="utf-8",
    )
    monkeypatch.setenv("NORTHWIND_FRONTEND_DIR", str(frontend))

    app = create_app(build_settings())

    assert any(route.name == "frontend" for route in app.routes)
    with TestClient(app) as client:
        frontend_response = client.get("/")
        api_response = client.get("/api/v1/health/live")

    assert frontend_response.status_code == 200
    assert "Northwind UI" in frontend_response.text
    assert api_response.status_code == 200
    assert api_response.json()["status"] == "ok"


def test_app_runs_without_frontend_assets(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(
        "NORTHWIND_FRONTEND_DIR",
        str(tmp_path / "missing"),
    )

    app = create_app(build_settings())

    assert all(route.name != "frontend" for route in app.routes)
