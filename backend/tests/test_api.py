import base64
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from urllib.parse import parse_qs

from backend.app import database as app_database
from backend.app.database import Base, get_db
from backend.app.main import app, send_otp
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


def register(name="Test User", phone="9876543210", email=None):
    pending = client.post("/api/auth/signup-otp", json={"phone": phone})
    assert pending.status_code == 200
    verified = client.post("/api/auth/verify-phone", json={
        "challenge_id": pending.json()["challenge_id"],
        "code": pending.json()["dev_code"],
    })
    assert verified.status_code == 200
    response = client.post("/api/auth/register", json={
        "challenge_id": pending.json()["challenge_id"],
        "name": name,
        "email": email if email is not None else f"{name.lower().replace(' ', '')}@example.com",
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
    login = client.post("/api/auth/login", json={"identifier": "+919876543210", "password": "Password123!"})
    email_login = client.post("/api/auth/login", json={"identifier": "testuser@example.com", "password": "Password123!"})
    assert login.status_code == 200
    assert email_login.status_code == 200
    assert registered["user"]["phone_verified"] is True
    assert login.json()["access_token"]
    wrong_password = client.post("/api/auth/login", json={"identifier": "+919876543210", "password": "WrongPassword"})
    assert wrong_password.status_code == 401

    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    email_code = client.post("/api/auth/email-otp", headers=headers)
    assert email_code.status_code == 200
    verified_email = client.post("/api/auth/verify-email", headers=headers, json={
        "challenge_id": email_code.json()["challenge_id"],
        "code": email_code.json()["dev_code"],
    })
    assert verified_email.json()["email_verified"] is True


def test_signup_requires_correct_phone_otp_and_allows_missing_email():
    pending = client.post("/api/auth/signup-otp", json={"phone": "9876543211"})
    assert pending.status_code == 200
    challenge_id = pending.json()["challenge_id"]
    incomplete_signup = client.post("/api/auth/register", json={
        "challenge_id": challenge_id,
        "name": "Optional Email",
        "phone": "9876543211",
        "password": "Password123!",
    })
    assert incomplete_signup.status_code == 400
    wrong_code = f"{(int(pending.json()['dev_code']) + 1) % 1_000_000:06d}"
    response = client.post("/api/auth/verify-phone", json={
        "challenge_id": challenge_id,
        "code": wrong_code,
    })
    assert response.status_code == 400
    verified = client.post("/api/auth/verify-phone", json={
        "challenge_id": challenge_id,
        "code": pending.json()["dev_code"],
    })
    assert verified.status_code == 200
    for password in ("password123", "PASSWORD123!", "Password123"):
        invalid_password = client.post("/api/auth/register", json={
            "challenge_id": challenge_id,
            "name": "Optional Email",
            "phone": "9876543211",
            "password": password,
        })
        assert invalid_password.status_code == 422
    account = client.post("/api/auth/register", json={
        "challenge_id": challenge_id,
        "name": "Optional Email",
        "phone": "9876543211",
        "password": "Password123!",
    })
    assert account.status_code == 200
    assert account.json()["user"]["email"] is None


def test_vehicle_capacity_and_private_license_review(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIVATE_UPLOAD_DIR", str(tmp_path))
    account = register(phone="9876543212")
    headers = {"Authorization": f"Bearer {account['access_token']}"}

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
        account = db.scalar(select(User).where(User.phone == "+919876543212"))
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
        account = db.scalar(select(User).where(User.phone == "+919876543212"))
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

    passenger = register("Test Passenger", "9876543213")
    passenger_headers = {"Authorization": f"Bearer {passenger['access_token']}"}
    assert client.post(f"/api/rides/{ride_id}/book", headers=passenger_headers).status_code == 403
    with TestingSessionLocal() as db:
        passenger = db.scalar(select(User).where(User.phone == "+919876543213"))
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


def test_twilio_sms_uses_api_key_credentials(monkeypatch):
    monkeypatch.setenv("SMS_PROVIDER", "twilio")
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC00000000000000000000000000000000")
    monkeypatch.setenv("TWILIO_API_KEY_SID", "SK00000000000000000000000000000000")
    monkeypatch.setenv("TWILIO_API_KEY_SECRET", "test-api-key-secret")
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+15005550006")
    captured = {}

    class TwilioResponse:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["authorization"] = request.get_header("Authorization")
        captured["payload"] = parse_qs(request.data.decode())
        assert timeout == 10
        return TwilioResponse()

    monkeypatch.setattr("backend.app.main.urllib.request.urlopen", fake_urlopen)
    assert send_otp("+919876543210", "123456", "sms") == "sms"
    expected_credentials = base64.b64encode(
        b"SK00000000000000000000000000000000:test-api-key-secret"
    ).decode()
    assert captured["url"] == "https://api.twilio.com/2010-04-01/Accounts/AC00000000000000000000000000000000/Messages.json"
    assert captured["authorization"] == f"Basic {expected_credentials}"
    assert captured["payload"]["To"] == ["+919876543210"]
    assert captured["payload"]["From"] == ["+15005550006"]


def test_existing_sqlite_users_can_have_optional_email(tmp_path, monkeypatch):
    legacy_engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with legacy_engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE users (
                id INTEGER NOT NULL PRIMARY KEY,
                name VARCHAR(120) NOT NULL,
                email VARCHAR(255) NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                phone VARCHAR(32),
                phone_verified BOOLEAN NOT NULL,
                email_verified BOOLEAN NOT NULL,
                status VARCHAR(30) NOT NULL,
                is_verified BOOLEAN NOT NULL,
                role VARCHAR(30) NOT NULL
            )
        """))
        connection.execute(text("""
            CREATE TABLE rides (
                id INTEGER PRIMARY KEY,
                driver_id INTEGER NOT NULL REFERENCES users(id)
            )
        """))
        connection.execute(text("""
            INSERT INTO users VALUES
                (1, 'Existing User', 'existing@example.com', 'hash', '+919876543210', 1, 0, 'active', 0, 'commuter')
        """))
        connection.execute(text("INSERT INTO rides VALUES (1, 1)"))

    monkeypatch.setattr(app_database, "engine", legacy_engine)
    app_database._make_user_email_nullable()

    email_column = next(column for column in inspect(legacy_engine).get_columns("users") if column["name"] == "email")
    assert email_column["nullable"] is True
    with legacy_engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO users VALUES
                (2, 'No Email User', NULL, 'hash', '+919876543211', 1, 0, 'active', 0, 'commuter')
        """))
        assert connection.execute(text("SELECT email FROM users WHERE id = 1")).scalar_one() == "existing@example.com"
        assert connection.execute(text("SELECT email FROM users WHERE id = 2")).scalar_one() is None
    assert inspect(legacy_engine).get_foreign_keys("rides")[0]["referred_table"] == "users"
    legacy_engine.dispose()
