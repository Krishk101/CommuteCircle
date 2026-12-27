"""Deterministic Temporal workflow for the CommuteCircle ride booking process."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    import activities

TASK_QUEUE = "commutecircle-bookings"


@dataclass
class BookingWorkflowInput:
    ride_id: int
    passenger_id: int
    driver_id: int
    accepted: bool = True


@workflow.defn
class RideBookingWorkflow:
    """Request a seat on a ride, then record the driver's decision."""

    @workflow.run
    async def run(self, payload: BookingWorkflowInput) -> dict[str, Any]:
        retry_policy = RetryPolicy(maximum_attempts=5)

        booking = await workflow.execute_activity(
            activities.request_booking,
            {"ride_id": payload.ride_id, "passenger_id": payload.passenger_id},
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=retry_policy,
        )

        decision = await workflow.execute_activity(
            activities.booking_decision,
            {
                "booking_id": booking["id"],
                "driver_id": payload.driver_id,
                "accepted": payload.accepted,
            },
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=retry_policy,
        )

        return {"booking": booking, "decision": decision}
