"""Runtime asset path tests."""

from pathlib import Path

from northwind_agent.core.paths import asset_path, asset_root


def test_asset_root_uses_explicit_container_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("NORTHWIND_ASSET_ROOT", str(tmp_path))

    assert asset_root() == tmp_path
    assert asset_path("config", "policies.yaml") == (
        tmp_path / "config" / "policies.yaml"
    )
