import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.models import User


engine = create_engine("sqlite:///./test.db", connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(engine)


def override_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


def register(name="Test User", phone="+14155552671"):
    response = client.post("/api/auth/register", json={
        "name": name,
        "email": f"{name.lower().replace(' ', '')}@example.com",
        "phone": phone,
        "password": "Password123!",
    })
    assert response.status_code == 200
    return response.json()


def test_register_otp_login_and_optional_email_otp(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_FROM", raising=False)
    registered = register()
    verify = client.post("/api/auth/verify-phone", json={
        "challenge_id": registered["challenge_id"],
        "code": registered["dev_code"],
    })
    assert verify.status_code == 200
    login = client.post("/api/auth/login", json={"identifier": "+14155552671", "password": "Password123!"})
    email_login = client.post("/api/auth/login", json={"identifier": "testuser@example.com", "password": "Password123!"})
    assert login.status_code == 200
    assert email_login.status_code == 200
    assert verify.json()["user"]["phone_verified"] is True
    assert login.json()["access_token"]
    wrong_password = client.post("/api/auth/login", json={"identifier": "+14155552671", "password": "WrongPassword"})
    assert wrong_password.status_code == 401

    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    email_code = client.post("/api/auth/email-otp", headers=headers)
    assert email_code.status_code == 200
    verified_email = client.post("/api/auth/verify-email", headers=headers, json={
        "challenge_id": email_code.json()["challenge_id"],
        "code": email_code.json()["dev_code"],
    })
    assert verified_email.json()["email_verified"] is True


def test_signup_requires_correct_phone_otp():
    pending = register(phone="+14155552672")
    wrong_code = f"{(int(pending['dev_code']) + 1) % 1_000_000:06d}"
    response = client.post("/api/auth/verify-phone", json={
        "challenge_id": pending["challenge_id"],
        "code": wrong_code,
    })
    assert response.status_code == 400


def test_vehicle_capacity_and_private_license_review(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIVATE_UPLOAD_DIR", str(tmp_path))
    pending = register(phone="+14155552673")
    verified = client.post("/api/auth/verify-phone", json={
        "challenge_id": pending["challenge_id"],
        "code": pending["dev_code"],
    }).json()
    headers = {"Authorization": f"Bearer {verified['access_token']}"}

    invalid_vehicle = client.put("/api/profile/vehicle", headers=headers, json={
        "model": "Test scooter", "vehicle_type": "two_wheeler", "capacity": 4,
    })
    assert invalid_vehicle.status_code == 422
    valid_vehicle = client.put("/api/profile/vehicle", headers=headers, json={
        "model": "Test scooter", "vehicle_type": "two_wheeler", "capacity": 2,
    })
    assert valid_vehicle.status_code == 200

    upload = client.post(
        "/api/profile/vehicle/license",
        headers=headers,
        files={"file": ("licence.pdf", b"%PDF-1.4 test document", "application/pdf")},
    )
    assert upload.status_code == 200
    assert upload.json()["status"] == "pending"
    assert client.get("/api/admin/licenses/1/document", headers=headers).status_code == 403

    with TestingSessionLocal() as db:
        account = db.scalar(select(User).where(User.phone == "+14155552673"))
        account.is_verified = True
        db.commit()
    ride_payload = {
        "origin": "North Park",
        "destination": "Central Office",
        "departure_time": "2030-01-01T08:30:00",
        "seats": 2,
    }
    assert client.post("/api/rides", headers=headers, json=ride_payload).status_code == 403

    with TestingSessionLocal() as db:
        account = db.scalar(select(User).where(User.phone == "+14155552673"))
        account.role = "admin"
        db.commit()
    admin_headers = headers
    decision = client.post("/api/admin/licenses/1/decision?approved=true", headers=admin_headers)
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"
    document = client.get("/api/admin/licenses/1/document", headers=admin_headers)
    assert document.status_code == 200
    assert document.content.startswith(b"%PDF-")
    same_place = {**ride_payload, "destination": ride_payload["origin"]}
    assert client.post("/api/rides", headers=admin_headers, json=same_place).status_code == 422
    missing_recurrence_end = {**ride_payload, "recurrence_days": ["Monday"]}
    assert client.post("/api/rides", headers=admin_headers, json=missing_recurrence_end).status_code == 422
    past_ride = {**ride_payload, "departure_time": "2020-01-01T08:30:00"}
    assert client.post("/api/rides", headers=admin_headers, json=past_ride).status_code == 422
    too_many_seats = {**ride_payload, "seats": 3}
    assert client.post("/api/rides", headers=admin_headers, json=too_many_seats).status_code == 400
    published = client.post("/api/rides", headers=admin_headers, json=ride_payload)
    assert published.status_code == 200
    ride_id = published.json()[0]["id"]
    search_results = client.get("/api/rides?origin=North%20Park&destination=Central%20Office")
    assert [ride["id"] for ride in search_results.json()] == [ride_id]

    passenger_pending = register("Test Passenger", "+14155552674")
    passenger_auth = client.post("/api/auth/verify-phone", json={
        "challenge_id": passenger_pending["challenge_id"],
        "code": passenger_pending["dev_code"],
    }).json()
    passenger_headers = {"Authorization": f"Bearer {passenger_auth['access_token']}"}
    assert client.post(f"/api/rides/{ride_id}/book", headers=passenger_headers).status_code == 403
    with TestingSessionLocal() as db:
        passenger = db.scalar(select(User).where(User.phone == "+14155552674"))
        passenger.is_verified = True
        db.commit()

    booking = client.post(f"/api/rides/{ride_id}/book", headers=passenger_headers)
    assert booking.status_code == 200
    booking_id = booking.json()["id"]
    duplicate = client.post(f"/api/rides/{ride_id}/book", headers=passenger_headers)
    assert duplicate.status_code == 409
    unauthorized_decision = client.post(f"/api/bookings/{booking_id}/decision?accepted=true", headers=passenger_headers)
    assert unauthorized_decision.status_code == 403

    accepted = client.post(f"/api/bookings/{booking_id}/decision?accepted=true", headers=admin_headers)
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assert client.get(f"/api/rides/{ride_id}").json()["available_seats"] == 1

    cancelled = client.post(f"/api/bookings/{booking_id}/cancel", headers=passenger_headers)
    assert cancelled.status_code == 200
    assert client.get(f"/api/rides/{ride_id}").json()["available_seats"] == 2
    next_booking = client.post(f"/api/rides/{ride_id}/book", headers=passenger_headers)
    assert next_booking.status_code == 200
    cancelled_ride = client.post(f"/api/rides/{ride_id}/cancel", headers=admin_headers)
    assert cancelled_ride.status_code == 200
    assert client.get(f"/api/rides/{ride_id}").json()["status"] == "cancelled"
    assert client.get("/api/rides").json() == []
    recurring = {
        **ride_payload,
        "recurrence_days": ["Tuesday", "Wednesday"],
        "recurrence_end": "2030-01-03",
    }
    occurrences = client.post("/api/rides", headers=admin_headers, json=recurring)
    assert occurrences.status_code == 200
    assert len(occurrences.json()) == 2
    assert occurrences.json()[0]["id"] != occurrences.json()[1]["id"]


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}
