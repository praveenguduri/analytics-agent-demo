"""Package entry-point tests."""

from types import SimpleNamespace

from northwind_agent import __main__ as entrypoint


def test_cloud_run_port_overrides_local_binding(monkeypatch) -> None:
    calls: list[dict[str, object]] = []
    settings = SimpleNamespace(
        app_host="127.0.0.1",
        app_port=8000,
        app_reload=False,
    )
    monkeypatch.setenv("PORT", "8080")
    monkeypatch.setattr(entrypoint, "load_settings", lambda: settings)
    monkeypatch.setattr(
        entrypoint.uvicorn,
        "run",
        lambda *args, **kwargs: calls.append({"args": args, **kwargs}),
    )

    entrypoint.main()

    assert calls == [
        {
            "args": ("northwind_agent.api.app:create_app",),
            "factory": True,
            "host": "0.0.0.0",
            "port": 8080,
            "reload": False,
        }
    ]
