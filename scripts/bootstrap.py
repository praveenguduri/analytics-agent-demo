"""Prepare the application-owned schema and governed knowledge runtime."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(script: str) -> None:
    """Run one bootstrap stage with the active virtual environment."""

    print(f"\n==> {script}")
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script)],
        cwd=ROOT,
        check=True,
    )


def main() -> None:
    run("apply_migrations.py")
    run("compile_ontology.py")
    run("enrich_catalog.py")
    print("\nDemo backend is prepared.")


if __name__ == "__main__":
    main()
