"""Isolated retry check for RideBookingWorkflow.

Runs the real workflow against a local Temporal dev server with stand-in
activities. It makes no real service calls and needs no account.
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
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from temporalio import activity
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

import workflows

attempts = {"request_booking": 0, "booking_decision": 0}


@activity.defn(name="request_booking")
def request_booking_standin(payload: dict) -> dict:
    attempts["request_booking"] += 1
    if attempts["request_booking"] == 1:
        raise RuntimeError("Simulated transient failure on the first attempt")
    return {"id": 101, "status": "requested"}


@activity.defn(name="booking_decision")
def booking_decision_standin(payload: dict) -> dict:
    attempts["booking_decision"] += 1
    if payload["booking_id"] != 101 or payload["accepted"] is not True:
        raise ValueError(f"Unexpected decision input: {payload}")
    return {"id": payload["booking_id"], "status": "accepted"}


async def main() -> None:
    async with await WorkflowEnvironment.start_local(
        dev_server_download_version="v1.10.1",
        dev_server_startup_timeout=timedelta(minutes=1),
    ) as env:
        with ThreadPoolExecutor() as activity_executor:
            async with Worker(
                env.client,
                task_queue=workflows.TASK_QUEUE,
                workflows=[workflows.RideBookingWorkflow],
                activities=[request_booking_standin, booking_decision_standin],
                activity_executor=activity_executor,
            ):
                result = await env.client.execute_workflow(
                    workflows.RideBookingWorkflow.run,
                    workflows.BookingWorkflowInput(
                        ride_id=7, passenger_id=11, driver_id=12, accepted=True
                    ),
                    id="check-ride-booking-workflow",
                    task_queue=workflows.TASK_QUEUE,
                )
    expected = {
        "booking": {"id": 101, "status": "requested"},
        "decision": {"id": 101, "status": "accepted"},
    }
    assert result == expected, f"Unexpected workflow result: {result}"
    assert attempts["request_booking"] == 2, f"Expected 2 attempts, got {attempts}"
    assert attempts["booking_decision"] == 1, f"Expected 1 attempt, got {attempts}"
    print(f"Completion status: completed, result={result}")
    print(f"Attempts: request_booking={attempts['request_booking']}, booking_decision={attempts['booking_decision']}")
    print("PASS: request_booking failed once, retried, and the workflow completed.")


if __name__ == "__main__":
    asyncio.run(main())
