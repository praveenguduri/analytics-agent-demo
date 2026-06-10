"""Run the backend API and frontend development server together."""

import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    backend = subprocess.Popen(
        [sys.executable, "-m", "northwind_agent"],
        cwd=ROOT,
    )
    frontend = subprocess.Popen(
        ["npm", "run", "dev"],
        cwd=ROOT / "frontend",
    )
    processes = [backend, frontend]

    def stop(_signum: int, _frame: object) -> None:
        for process in processes:
            if process.poll() is None:
                process.terminate()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    print("Northwind demo: http://127.0.0.1:5173")
    print("Backend API:    http://127.0.0.1:8000/api/v1")
    try:
        while all(process.poll() is None for process in processes):
            time.sleep(0.5)
    finally:
        stop(signal.SIGTERM, None)
        for process in processes:
            process.wait(timeout=10)

    failed = [process.returncode for process in processes if process.returncode]
    if failed:
        raise SystemExit(failed[0])


if __name__ == "__main__":
    main()
