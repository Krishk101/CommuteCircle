"""Temporal activities for CommuteCircle.

Each activity wraps an existing function in backend/app/main.py.
The app module is imported inside the wrapper body, so this module has no
app dependencies until an activity runs.
"""

import sys
from pathlib import Path
from typing import Any

from temporalio import activity

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _app_main():
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    from backend.app import main as app_main

    return app_main


def _load_user(app_main, db, user_id: int):
    user = db.get(app_main.User, user_id)
    if user is None:
        raise ValueError(f"User {user_id} does not exist")
    return user


@activity.defn(name="request_booking")
def request_booking(payload: dict[str, Any]) -> dict[str, Any]:
    """Passenger requests a seat on a ride (backend.app.main.request_booking)."""
    app_main = _app_main()
    db = app_main.SessionLocal()
    try:
        passenger = _load_user(app_main, db, int(payload["passenger_id"]))
        return app_main.request_booking(int(payload["ride_id"]), None, passenger, db)
    finally:
        db.close()


@activity.defn(name="booking_decision")
def booking_decision(payload: dict[str, Any]) -> dict[str, Any]:
    """Driver accepts or declines a pending booking (backend.app.main.booking_decision)."""
    app_main = _app_main()
    db = app_main.SessionLocal()
    try:
        driver = _load_user(app_main, db, int(payload["driver_id"]))
        return app_main.booking_decision(
            int(payload["booking_id"]), bool(payload["accepted"]), None, driver, db
        )
    finally:
        db.close()
