# Temporal durable workflow for CommuteCircle

## Process

Ride booking request and driver decision, in `backend/app/main.py`.
A passenger requests a seat on a ride. The driver then accepts or declines the request.

## Workflow plan: `RideBookingWorkflow`

Numbered activities, each wrapping an existing module-level function in `backend/app/main.py`:

1. `request_booking` -> `request_booking(ride_id, request, user, db)`
   - Passenger requests a seat on a scheduled ride.
   - Creates the booking, notifies the passenger and the driver, writes an audit log, commits.
   - Retryable failures: transient database errors, `IntegrityError` on the active-booking unique index, and `HTTPException` 409 ("This ride is full" / "You already have an active booking") when two requests race.
2. `booking_decision` -> `booking_decision(booking_id, accepted, request, user, db)`
   - Driver accepts or declines a pending booking.
   - Reserves or releases a seat, notifies the passenger, writes an audit log, commits.
   - Retryable failures: `SQLAlchemyError` on commit (the function returns HTTP 500 "Could not update this booking. Please try again."), transient database errors, and seat/booking update conflicts.

Each step runs as a Temporal activity with `RetryPolicy(maximum_attempts=5)` and a 30 second start-to-close timeout.
Business conflicts (for example a full ride) also raise `HTTPException`; the workflow retries them up to the limit, so wire error types to non-retryable errors when you productionize it.

## What Temporal does

When a step fails, Temporal retries it. When the process crashes, the workflow resumes from the last saved step instead of starting over. Temporal calls this durable execution, and it is open source (MIT).

## Files

- `temporal/activities.py`: `@activity.defn` wrappers that import the real functions inside the body. App dependencies load only when an activity runs.
- `temporal/workflows.py`: deterministic `RideBookingWorkflow` with `execute_activity` calls and a retry policy.
- `temporal/worker.py`: connects a `Client`, runs a `Worker` with the workflow and activities on task queue `commutecircle-bookings`.
- `temporal/starter.py`: connects a `Client` and starts one `RideBookingWorkflow`.
- `temporal/server.py`: starts a local Temporal dev server with the Web UI and stays running.
- `temporal/check.py`: isolated retry test with stand-in activities. It makes no real service calls and needs no account.

## Commands

Install the backend requirements and Temporal SDK into the project `.venv` first.
Open three terminals in the project root.

Terminal 1, local Temporal server with Web UI at http://localhost:8233:

```powershell
.venv\Scripts\python.exe temporal/server.py
```

Terminal 2, worker:

```powershell
.venv\Scripts\python.exe temporal/worker.py
```

Terminal 3, starter:

```powershell
.venv\Scripts\python.exe temporal/starter.py <ride_id> <passenger_id> <driver_id> [accept|decline]
```

Isolated retry test only (stand-ins, no real calls):

```powershell
.venv\Scripts\python.exe -B temporal/check.py
```

The local server keeps workflow history in memory. It is for development only.

## Real starter effects and idempotency

The starter runs the real `request_booking` and `booking_decision` functions against the configured `DATABASE_URL`.
It creates a real booking, in-app notifications and audit log rows, and it changes seat counts.
Use test data, and do not run the starter against production data.
Temporal retries mean an activity can run more than once.
Pass idempotency keys where the called function supports them.
The booking functions have no idempotency key parameter; their database guards (unique active-booking index, status checks, rowcount checks) reject a repeated call with HTTP 409 instead of double booking.

## Scope

The application code in `backend/app` is unchanged.
Only `temporal/`, `backend/requirements.txt` and `.gitignore` changed.
The app keeps its normal behaviour until you wire the workflow into it.

Learn more: https://learn.temporal.io/getting_started/python/
