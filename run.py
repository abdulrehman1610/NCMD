"""Local launcher for AI Vision Studio (auto-detects .venv, waits for /health, handles Ctrl+C)."""

from __future__ import annotations

import argparse
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"


def resolve_python() -> str:
    """Prefer the project's .venv interpreter when available so `python run.py` works directly."""
    candidates = [
        ROOT / ".venv" / "Scripts" / "python.exe",
        ROOT / ".venv" / "bin" / "python",
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return sys.executable


def wait_and_open_browser(url: str, health_url: str, timeout_seconds: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(health_url, timeout=1.5) as resp:
                if resp.status == 200:
                    webbrowser.open(url)
                    return
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.35)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AI Vision Studio locally.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    parser.add_argument("--no-reload", action="store_true", help="Disable uvicorn auto-reload")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open the browser")
    args = parser.parse_args()

    python_exe = resolve_python()
    check = subprocess.run(
        [python_exe, "-c", "import uvicorn, fastapi"],
        capture_output=True,
        text=True,
    )
    if check.returncode != 0:
        print(f"Error: Missing dependencies in {python_exe}.")
        print("Install them with:")
        print(f'  "{python_exe}" -m pip install -r backend/requirements.txt')
        return 1

    base_url = f"http://{args.host}:{args.port}"
    health_url = f"{base_url}/health"

    cmd = [
        python_exe,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        args.host,
        "--port",
        str(args.port),
    ]
    if not args.no_reload:
        cmd.append("--reload")

    print("Starting AI Vision Studio...")
    print(f"Python:   {python_exe}")
    print(f"Frontend: {base_url}/")
    print(f"API Docs: {base_url}/docs")
    print(f"Health:   {health_url}")
    print("Press Ctrl+C to stop.\n")

    if not args.no_browser:
        threading.Thread(
            target=wait_and_open_browser,
            args=(f"{base_url}/", health_url),
            daemon=True,
        ).start()

    process = subprocess.Popen(cmd, cwd=str(BACKEND))
    try:
        return process.wait()
    except KeyboardInterrupt:
        print("\nStopping AI Vision Studio...")
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
