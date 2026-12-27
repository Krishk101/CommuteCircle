"""Temporal worker for CommuteCircle ride bookings."""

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
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.envconfig import ClientConfig
from temporalio.worker import Worker

import activities
import workflows


async def main() -> None:
    config = ClientConfig.load_client_connect_config()
    config.setdefault("target_host", "localhost:7233")
    client = await Client.connect(**config)
    with ThreadPoolExecutor() as activity_executor:
        worker = Worker(
            client,
            task_queue=workflows.TASK_QUEUE,
            workflows=[workflows.RideBookingWorkflow],
            activities=[activities.request_booking, activities.booking_decision],
            activity_executor=activity_executor,
        )
        print(f"Worker polling task queue {workflows.TASK_QUEUE}. Press Ctrl+C to stop.", flush=True)
        await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
