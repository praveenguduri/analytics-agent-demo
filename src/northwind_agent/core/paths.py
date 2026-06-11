"""Runtime paths for repository-managed configuration assets."""

import os
from pathlib import Path


def asset_root() -> Path:
    """Locate assets in source checkouts and installed containers."""

    configured = os.getenv("NORTHWIND_ASSET_ROOT")
    if configured:
        return Path(configured)

    source_root = Path(__file__).resolve().parents[3]
    for candidate in (source_root, Path.cwd()):
        if (candidate / "config").is_dir():
            return candidate
    return source_root


def asset_path(*parts: str) -> Path:
    """Return a path beneath the configured application asset root."""

    return asset_root().joinpath(*parts)
