"""Run a local Temporal dev server with its Web UI for development.

Workflow history is kept in memory and is lost when the server stops.
Do not use this server in production.
"""

import os
import subprocess
import sys
from pathlib import Path

try:
    import temporalio  # noqa: F401
except ImportError:
    _project_root = Path(__file__).resolve().parents[1]
    _venv_dir = _project_root / ".venv"
    _venv_python = _venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if _venv_python.exists() and Path(sys.prefix).resolve() != _venv_dir.resolve():
        _script = str(Path(__file__).resolve())
        if os.name == "nt":
            raise SystemExit(subprocess.call([str(_venv_python), _script, *sys.argv[1:]]))
        os.execv(str(_venv_python), [str(_venv_python), _script, *sys.argv[1:]])
    raise

import asyncio
import signal
from datetime import timedelta

from temporalio.testing import WorkflowEnvironment


async def main() -> None:
    env = await WorkflowEnvironment.start_local(
        port=7233,
        ui=True,
        ui_port=8233,
        dev_server_download_version="v1.10.1",
        dev_server_startup_timeout=timedelta(minutes=1),
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError, ValueError):
            pass
    try:
        print("Temporal Web UI: http://localhost:8233", flush=True)
        print("Temporal server: localhost:7233 (development only, history in memory)", flush=True)
        await stop.wait()
    finally:
        await env.shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
