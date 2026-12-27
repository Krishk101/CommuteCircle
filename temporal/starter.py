"""Start one RideBookingWorkflow on the local Temporal server.

This runs the real activities: it creates bookings, notifications and audit
log rows in the configured database. Use test data only.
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

from temporalio.client import Client
from temporalio.envconfig import ClientConfig

import workflows


async def main() -> None:
    args = sys.argv[1:]
    if len(args) not in (3, 4) or (len(args) == 4 and args[3].lower() not in {"accept", "decline"}):
        print("Usage: python temporal/starter.py <ride_id> <passenger_id> <driver_id> [accept|decline]")
        raise SystemExit(2)
    accepted = len(args) == 3 or args[3].lower() == "accept"
    payload = workflows.BookingWorkflowInput(
        ride_id=int(args[0]),
        passenger_id=int(args[1]),
        driver_id=int(args[2]),
        accepted=accepted,
    )
    config = ClientConfig.load_client_connect_config()
    config.setdefault("target_host", "localhost:7233")
    client = await Client.connect(**config)
    handle = await client.start_workflow(
        workflows.RideBookingWorkflow.run,
        payload,
        id=f"ride-booking-{payload.ride_id}-{payload.passenger_id}",
        task_queue=workflows.TASK_QUEUE,
    )
    print(f"Started workflow {handle.id} (run {handle.first_execution_run_id}). Waiting for result...", flush=True)
    result = await handle.result()
    print(f"Workflow result: {result}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
