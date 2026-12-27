import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text, update
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from backend.app import database as app_database
from backend.app.database import Base, get_db
from backend.app.main import _rate_windows, app, send_otp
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
# Browser requests from the allowed frontend origin include this header.
client.headers.update({"Origin": "http://localhost:5173"})


@pytest.fixture(autouse=True)
def clean_database(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    # Keep rate limits out of the way of the functional tests. The dedicated
    # rate-limit test lowers them again for its own check.
    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "10000")
    monkeypatch.setenv("API_RATE_LIMIT_PER_MINUTE", "10000")
    _rate_windows.clear()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    _rate_windows.clear()


def register(name="Test User", phone="9876543210", email=None, company=None):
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
        "company": company,
    })
    assert response.status_code == 200
    account = response.json()
    assert "access_token" not in account
    account["access_token"] = response.cookies.get("commutecircle_session")
    return account


def test_register_otp_login_and_optional_email_otp(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_FROM", raising=False)
    registered = register()
    login = client.post("/api/auth/login", json={"identifier": "+919876543210", "password": "Password123!"})
    email_login = client.post("/api/auth/login", json={"identifier": "testuser@example.com", "password": "Password123!"})
    assert login.status_code == 200
    assert "httponly" in login.headers["set-cookie"].lower()
    assert "samesite=strict" in login.headers["set-cookie"].lower()
    assert "access_token" not in login.json()
    assert email_login.status_code == 200
    phone_login = client.post("/api/auth/login", json={"identifier": "9876543210", "password": "Password123!"})
    assert phone_login.status_code == 200
    assert registered["user"]["phone_verified"] is True
    assert login.cookies.get("commutecircle_session")
    assert client.get("/api/auth/me", headers={"Origin": "http://localhost:5173"}).json()["phone"] == "+919876543210"
    duplicate_phone = client.post("/api/auth/signup-otp", json={"phone": "9876543210"})
    assert duplicate_phone.status_code == 409
    cross_origin_update = client.put(
        "/api/profile",
        headers={"Origin": "https://attacker.example"},
        json={"workplace_id": None, "preferred_time": None},
    )
    assert cross_origin_update.status_code == 403
    wrong_password = client.post("/api/auth/login", json={"identifier": "+919876543210", "password": "WrongPassword"})
    assert wrong_password.status_code == 401

    headers = {"Authorization": f"Bearer {login.cookies.get('commutecircle_session')}"}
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
        "model": "Test scooter", "registration_number": "DL 01 AB 1234",
        "vehicle_type": "two_wheeler", "capacity": 4,
    })
    assert invalid_vehicle.status_code == 422
    invalid_plate = client.put("/api/profile/vehicle", headers=headers, json={
        "model": "Test scooter", "registration_number": "ABC",
        "license_number": "DL1420110012345", "vehicle_type": "two_wheeler", "capacity": 2,
    })
    assert invalid_plate.status_code == 422
    valid_vehicle = client.put("/api/profile/vehicle", headers=headers, json={
        "model": "Test scooter", "registration_number": "dl 01 ab 1234", "license_number": "DL1420110012345",
        "vehicle_type": "two_wheeler", "capacity": 2,
    })
    assert valid_vehicle.status_code == 200
    assert valid_vehicle.json()["registration_number"] == "DL01AB1234"
    saved_profile = client.get("/api/profile", headers=headers).json()
    assert saved_profile["vehicle"]["registration_number"] == "DL01AB1234"
    assert saved_profile["vehicle"]["license_number_set"] is True
    assert "license_number" not in saved_profile["vehicle"]

    other_driver = register("Other Driver", "9876543214")
    other_headers = {"Authorization": f"Bearer {other_driver['access_token']}"}
    duplicate_registration = client.put("/api/profile/vehicle", headers=other_headers, json={
        "model": "Other scooter", "registration_number": "dl-01-ab-1234", "license_number": "DL1420110012346",
        "vehicle_type": "two_wheeler", "capacity": 2,
    })
    assert duplicate_registration.status_code == 409
    duplicate_license = client.put("/api/profile/vehicle", headers=other_headers, json={
        "model": "Other scooter", "registration_number": "DL02CD5678", "license_number": "dl-142011-0012345",
        "vehicle_type": "two_wheeler", "capacity": 2,
    })
    assert duplicate_license.status_code == 409

    upload = client.post(
        "/api/profile/vehicle/license",
        headers=headers,
        files={"file": ("licence.pdf", b"%PDF-1.4 test document\n%%EOF", "application/pdf")},
    )
    assert upload.status_code == 200
    assert upload.json()["status"] == "pending"
    assert client.get("/api/admin/licenses/1/document", headers=headers).status_code == 403
    other_vehicle = client.put("/api/profile/vehicle", headers=other_headers, json={
        "model": "Other scooter", "registration_number": "DL02CD5678", "license_number": "DL1420110012346",
        "vehicle_type": "two_wheeler", "capacity": 2,
    })
    assert other_vehicle.status_code == 200
    duplicate_document = client.post(
        "/api/profile/vehicle/license",
        headers=other_headers,
        files={"file": ("another-licence.pdf", b"%PDF-1.4 test document\n%%EOF", "application/pdf")},
    )
    assert duplicate_document.status_code == 409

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
    license_queue = client.get("/api/admin/licenses", headers=admin_headers)
    assert license_queue.status_code == 200
    assert license_queue.json()[0]["registration_number"] == "DL01AB1234"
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
    assert published.json()[0]["departure_time"] == "2030-01-01T08:30:00+05:30"
    assert published.json()[0]["vehicle_type"] == "two_wheeler"
    search_results = client.get("/api/rides?origin=North%20Park&destination=Central%20Office")
    assert [ride["id"] for ride in search_results.json()] == [ride_id]
    ist_search = client.get("/api/rides", params={"departure_time": "2030-01-01T03:00:00+00:00"})
    assert [ride["id"] for ride in ist_search.json()] == [ride_id]
    outside_window = client.get("/api/rides", params={"departure_time": "2030-01-01T09:01:00"})
    assert outside_window.json() == []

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
    assert client.post(f"/api/rides/{ride_id}/book", headers=passenger_headers).status_code == 404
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
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"] == "ok"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"
    assert client.get("/api/auth/session").json() == {"user": None}


def test_signup_otp_is_displayed_only_in_development(monkeypatch, capsys):
    monkeypatch.setenv("APP_ENV", "development")
    assert send_otp("+919876543210", "123456", "sms") == "development"
    assert "Development OTP: 123456" in capsys.readouterr().out

    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(HTTPException) as error:
        send_otp("+919876543210", "123456", "sms")
    assert error.value.status_code == 503
    assert error.value.detail == "In-app OTP is available only in development"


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


def test_existing_vehicle_table_gets_registration_number_column(tmp_path, monkeypatch):
    legacy_engine = create_engine(f"sqlite:///{tmp_path / 'legacy-vehicles.db'}")
    with legacy_engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE vehicles (
                id INTEGER NOT NULL PRIMARY KEY,
                owner_id INTEGER NOT NULL,
                model VARCHAR(120) NOT NULL,
                capacity INTEGER NOT NULL,
                vehicle_type VARCHAR(30) NOT NULL,
                license_path VARCHAR(500),
                license_file_name VARCHAR(255),
                license_status VARCHAR(30) NOT NULL,
                license_uploaded_at TIMESTAMP,
                license_reviewed_at TIMESTAMP
            )
        """))
        connection.execute(text("""
            INSERT INTO vehicles
                (id, owner_id, model, capacity, vehicle_type, license_status)
            VALUES (1, 1, 'Existing car', 4, 'four_wheeler', 'approved')
        """))

    monkeypatch.setattr(app_database, "engine", legacy_engine)
    app_database.initialize_database()

    columns = {column["name"] for column in inspect(legacy_engine).get_columns("vehicles")}
    assert "registration_number" in columns
    assert "license_number_hash" in columns
    assert "license_document_sha256" in columns
    index_names = {index["name"] for index in inspect(legacy_engine).get_indexes("vehicles")}
    assert "uq_vehicles_registration_number" in index_names
    assert "uq_vehicles_license_number_hash" in index_names
    assert "uq_vehicles_license_document_sha256" in index_names
    with legacy_engine.connect() as connection:
        existing_vehicle = connection.execute(
            text("SELECT model, license_status, registration_number FROM vehicles WHERE id = 1")
        ).one()
    assert existing_vehicle == ("Existing car", "approved", None)
    legacy_engine.dispose()


def test_regressions_roles_past_rides_recurrence_and_decisions():
    from datetime import datetime, timedelta, timezone
    from backend.app.models import Ride

    account = register("Driver Admin", "9876543220")
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    with TestingSessionLocal() as db:
        user = db.scalar(select(User).where(User.phone == "+919876543220"))
        user.role = "admin"
        user.is_verified = True
        db.commit()

    vehicle = client.put("/api/profile/vehicle", headers=headers, json={
        "model": "Test car", "registration_number": "DL01AB1234",
        "license_number": "DL1420110012345", "vehicle_type": "four_wheeler", "capacity": 4,
    })
    assert vehicle.status_code == 200
    assert client.get("/api/auth/me", headers=headers).json()["role"] == "admin"

    upload = client.post(
        "/api/profile/vehicle/license", headers=headers,
        files={"file": ("licence.pdf", b"%PDF-1.4 test document\n%%EOF", "application/pdf")},
    )
    assert upload.status_code == 200
    license_id = client.get("/api/admin/licenses", headers=headers).json()[0]["id"]
    assert client.post(f"/api/admin/licenses/{license_id}/decision?approved=true", headers=headers).status_code == 200

    base_ride = {
        "origin": "North Park", "destination": "Central Office",
        "departure_time": "2030-01-01T08:30:00+05:30", "seats": 2,
    }
    assert client.post("/api/rides", headers=headers, json={**base_ride, "origin": "   "}).status_code == 422
    recurring = {**base_ride, "recurrence_days": ["Tuesday", "Wednesday"], "recurrence_end": "2030-01-03"}
    occurrences = client.post("/api/rides", headers=headers, json=recurring)
    assert occurrences.status_code == 200
    assert len(occurrences.json()) == 2
    too_long = {**base_ride, "recurrence_days": ["Tuesday"], "recurrence_end": "2031-01-01"}
    assert client.post("/api/rides", headers=headers, json=too_long).status_code == 422

    with TestingSessionLocal() as db:
        driver = db.scalar(select(User).where(User.phone == "+919876543220"))
        db.add(Ride(
            driver_id=driver.id, origin="Old Place", destination="Old Office",
            departure_time=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2),
            total_seats=2, available_seats=2, pickup_location="Old pickup",
        ))
        db.commit()
    assert client.get("/api/rides", params={"origin": "Old Place"}).json() == []
    assert all(ride["origin"] != "Old Place" for ride in client.get("/api/rides").json())

    assert client.post("/api/verification", headers=headers, json={"evidence": "   "}).status_code == 422
    submitted = client.post("/api/verification", headers=headers, json={"evidence": "work@example.com"})
    assert submitted.status_code == 200
    verification_id = submitted.json()["id"]
    assert client.post(f"/api/admin/verifications/{verification_id}/decision?approved=true", headers=headers).status_code == 200
    assert client.post(f"/api/admin/verifications/{verification_id}/decision?approved=false", headers=headers).status_code == 409


def test_workplace_email_driver_catalog_photo_and_admin_overview(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIVATE_UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("APP_ENV", "test")
    account = register("Driver One", "9876543221", company="HCLTech")
    headers = {"Authorization": f"Bearer {account['access_token']}"}

    companies = client.get("/api/companies")
    assert companies.status_code == 200
    assert any(company["name"] == "HCLTech" for company in companies.json())
    assert client.get("/api/profile", headers=headers).json()["profile"]["company"] == "HCLTech"
    assert client.put("/api/profile", headers=headers, json={"company": "!"}).status_code == 422
    assert client.put("/api/profile", headers=headers, json={"company": "Acme Labs"}).status_code == 200
    assert client.get("/api/profile", headers=headers).json()["profile"]["company"] == "Acme Labs"
    assert client.put("/api/profile", headers=headers, json={"company": "Infosys"}).status_code == 200
    assert client.get("/api/profile", headers=headers).json()["profile"]["company"] == "Infosys"
    assert client.put("/api/profile", headers=headers, json={"company": "HCLTech"}).status_code == 200
    assert client.put("/api/profile", headers=headers, json={"workplace_name": "My Own Office"}).status_code == 200
    assert client.get("/api/profile", headers=headers).json()["profile"]["workplace_name"] == "My Own Office"
    from backend.app.models import Workplace
    with TestingSessionLocal() as db:
        db.add(Workplace(name="Cyber City", location="Gurugram"))
        db.commit()
    assert client.put("/api/profile", headers=headers, json={"workplace_name": "cyber city"}).status_code == 200
    linked_profile = client.get("/api/profile", headers=headers).json()["profile"]
    assert linked_profile["workplace_name"] == "Cyber City"
    assert linked_profile["workplace_id"] is not None

    assert client.post("/api/verification/email-otp", headers=headers, json={"work_email": "me@gmail.com"}).status_code == 422
    otp = client.post("/api/verification/email-otp", headers=headers, json={"work_email": "Driver.One@hcltech.com"})
    assert otp.status_code == 200
    challenge_id = otp.json()["challenge_id"]
    wrong_code = f"{(int(otp.json()['dev_code']) + 1) % 1_000_000:06d}"
    assert client.post("/api/verification/email-verify", headers=headers, json={
        "challenge_id": challenge_id, "code": wrong_code,
    }).status_code == 400
    verified = client.post("/api/verification/email-verify", headers=headers, json={
        "challenge_id": challenge_id, "code": otp.json()["dev_code"],
    })
    assert verified.status_code == 200
    assert verified.json()["status"] == "approved"
    assert verified.json()["user"]["is_verified"] is True
    assert client.get("/api/profile", headers=headers).json()["verification_status"] == "approved"
    assert client.post("/api/verification/email-otp", headers=headers, json={
        "work_email": "driver.one@hcltech.com",
    }).status_code == 409

    base_vehicle = {
        "make": "Honda", "model": "Activa 6G", "color": "Blue",
        "registration_number": "DL 01 AB 2222", "license_number": "DL1420110012345",
        "license_expiry": "2032-12-31", "vehicle_type": "two_wheeler", "capacity": 2,
    }
    assert client.put("/api/profile/vehicle", headers=headers, json={**base_vehicle, "make": "A"}).status_code == 422
    assert client.put("/api/profile/vehicle", headers=headers, json={**base_vehicle, "license_expiry": "2020-01-01"}).status_code == 422
    saved = client.put("/api/profile/vehicle", headers=headers, json={**base_vehicle, "make": "honda"})
    assert saved.status_code == 200
    assert saved.json()["make"] == "Honda"
    assert client.put("/api/profile/vehicle", headers=headers, json={**base_vehicle, "make": "Kinetic Green"}).status_code == 200
    assert client.put("/api/profile/vehicle", headers=headers, json={**base_vehicle, "make": "My Custom Bikes"}).status_code == 200
    assert client.get("/api/profile", headers=headers).json()["vehicle"]["make"] == "My Custom Bikes"
    saved = client.put("/api/profile/vehicle", headers=headers, json=base_vehicle)
    assert saved.status_code == 200
    assert saved.json()["make"] == "Honda"
    assert saved.json()["license_expiry"] == "2032-12-31"
    assert client.get("/api/auth/me", headers=headers).json()["role"] == "driver"
    catalog = client.get("/api/vehicle-catalog").json()
    assert "Honda" in catalog["two_wheeler"] and "Activa 6G" in catalog["two_wheeler"]["Honda"]
    assert client.put("/api/profile/vehicle", headers=headers, json={
        "make": "Maruti Suzuki", "model": "Swift", "registration_number": "DL 02 CD 3333",
        "vehicle_type": "four_wheeler", "capacity": 4,
    }).status_code == 200
    assert client.get("/api/auth/me", headers=headers).json()["role"] == "driver"

    assert client.get("/api/profile/photo", headers=headers).status_code == 404
    photo = client.post("/api/profile/photo", headers=headers, files={
        "file": ("me.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRprofile-photo", "image/png"),
    })
    assert photo.status_code == 200
    photo_url = photo.json()["user"]["photo_url"]
    assert photo_url and photo_url.startswith("/api/profile/photo")
    assert client.get("/api/auth/me", headers=headers).json()["photo_url"] == photo_url
    served = client.get("/api/profile/photo", headers=headers)
    assert served.status_code == 200 and served.content.startswith(b"\x89PNG")
    assert client.post("/api/profile/photo", headers=headers, files={
        "file": ("me.gif", b"GIF89a", "image/gif"),
    }).status_code == 415
    assert client.delete("/api/profile/photo", headers=headers).status_code == 200
    assert client.get("/api/profile/photo", headers=headers).status_code == 404

    upload = client.post(
        "/api/profile/vehicle/license", headers=headers,
        files={"file": ("licence.pdf", b"%PDF-1.4 test document\n%%EOF", "application/pdf")},
    )
    assert upload.status_code == 200
    other = register("Pending User", "9876543222")
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    assert client.post("/api/verification/email-otp", headers=other_headers, json={
        "work_email": "pending.user@hcltech.com",
    }).status_code == 422
    assert client.post("/api/verification", headers=other_headers, json={"evidence": "employee id 12345"}).status_code == 200
    assert client.get("/api/admin/overview", headers=other_headers).status_code == 403
    with TestingSessionLocal() as db:
        driver = db.scalar(select(User).where(User.phone == "+919876543221"))
        driver.role = "admin"
        db.commit()
    overview = client.get("/api/admin/overview", headers=headers)
    assert overview.status_code == 200
    data = overview.json()
    assert data["stats"]["pending_verifications"] == 1
    assert data["stats"]["pending_licenses"] == 1
    assert data["stats"]["pending_approvals"] == 2
    assert data["stats"]["total_users"] >= 2
    assert data["pending_verifications"][0]["evidence"] == "employee id 12345"
    assert data["pending_licenses"][0]["make"] == "Maruti Suzuki"
    assert data["recent_users"]


def test_ride_pricing_booking_chat_and_custom_company_review(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIVATE_UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("APP_ENV", "test")
    driver = register("Chat Driver", "9876543230", company="HCLTech")
    headers = {"Authorization": f"Bearer {driver['access_token']}"}
    otp = client.post("/api/verification/email-otp", headers=headers, json={"work_email": "chat.driver@hcltech.com"})
    assert otp.status_code == 200
    verified = client.post("/api/verification/email-verify", headers=headers, json={
        "challenge_id": otp.json()["challenge_id"], "code": otp.json()["dev_code"],
    })
    assert verified.json()["status"] == "approved"
    vehicle = client.put("/api/profile/vehicle", headers=headers, json={
        "make": "Royal Enfield", "model": "Classic 350", "registration_number": "DL 01 AB 7777",
        "license_number": "DL1420110077777", "license_expiry": "2032-12-31",
        "vehicle_type": "two_wheeler", "capacity": 2,
    })
    assert vehicle.status_code == 200
    assert client.post("/api/profile/vehicle/license", headers=headers, files={
        "file": ("licence.pdf", b"%PDF-1.4 chat driver licence\n%%EOF", "application/pdf"),
    }).status_code == 200
    with TestingSessionLocal() as db:
        admin = db.scalar(select(User).where(User.phone == "+919876543230"))
        admin.role = "admin"
        db.commit()
    license_id = client.get("/api/admin/licenses", headers=headers).json()[0]["id"]
    assert client.post(f"/api/admin/licenses/{license_id}/decision?approved=true", headers=headers).status_code == 200

    base_ride = {
        "origin": "Dwarka Sector 21", "destination": "Cyber City",
        "departure_time": "2030-01-01T08:30:00+05:30", "seats": 1,
    }
    free_ride = client.post("/api/rides", headers=headers, json=base_ride)
    assert free_ride.status_code == 200
    assert free_ride.json()[0]["price_type"] == "free"
    assert free_ride.json()[0]["price_per_seat"] is None
    assert client.post("/api/rides", headers=headers, json={
        **base_ride, "price_type": "paid",
    }).status_code == 422
    paid_ride = client.post("/api/rides", headers=headers, json={
        **base_ride, "price_type": "paid", "price_per_seat": 60,
    })
    assert paid_ride.status_code == 200
    paid = paid_ride.json()[0]
    assert paid["price_type"] == "paid" and paid["price_per_seat"] == 60
    paid_id = paid["id"]
    assert client.get(f"/api/rides/{paid_id}").json()["price_per_seat"] == 60

    passenger = register("Chat Passenger", "9876543231", company="Acme Labs")
    passenger_headers = {"Authorization": f"Bearer {passenger['access_token']}"}
    assert client.post("/api/verification/email-otp", headers=passenger_headers, json={
        "work_email": "passenger@gmail.com",
    }).status_code == 422
    custom_otp = client.post("/api/verification/email-otp", headers=passenger_headers, json={
        "work_email": "passenger@acmelabs.in",
    })
    assert custom_otp.status_code == 200
    custom_verify = client.post("/api/verification/email-verify", headers=passenger_headers, json={
        "challenge_id": custom_otp.json()["challenge_id"], "code": custom_otp.json()["dev_code"],
    })
    assert custom_verify.status_code == 200
    assert custom_verify.json()["status"] == "pending"
    assert custom_verify.json()["user"]["is_verified"] is False
    assert client.post(f"/api/rides/{paid_id}/book", headers=passenger_headers).status_code == 403
    overview = client.get("/api/admin/overview", headers=headers).json()
    pending = next(item for item in overview["pending_verifications"] if item["company"] == "Acme Labs")
    assert pending["work_email"] == "passenger@acmelabs.in"
    assert client.post(f"/api/admin/verifications/{pending['id']}/decision?approved=true", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=passenger_headers).json()["is_verified"] is True

    booking = client.post(f"/api/rides/{paid_id}/book", headers=passenger_headers)
    assert booking.status_code == 200
    booking_id = booking.json()["id"]
    thread = client.get(f"/api/bookings/{booking_id}/messages", headers=passenger_headers)
    assert thread.status_code == 200
    assert thread.json()["messages"] == []
    assert thread.json()["other_name"] == "Chat Driver"
    assert thread.json()["ride"]["price_per_seat"] == 60
    sent = client.post(f"/api/bookings/{booking_id}/messages", headers=passenger_headers, json={
        "body": "  Can we meet at 8:15 near the metro?  ",
    })
    assert sent.status_code == 200
    assert sent.json()["body"] == "Can we meet at 8:15 near the metro?"
    assert sent.json()["mine"] is True
    assert client.post(f"/api/bookings/{booking_id}/messages", headers=passenger_headers, json={"body": "   "}).status_code == 422
    driver_thread = client.get(f"/api/bookings/{booking_id}/messages", headers=headers).json()
    assert driver_thread["other_name"] == "Chat Passenger"
    assert driver_thread["messages"][0]["mine"] is False
    reply = client.post(f"/api/bookings/{booking_id}/messages", headers=headers, json={
        "body": "Yes, and I will drop you at Cyber Hub.",
    })
    assert reply.status_code == 200

    # Chat history pagination and incremental polling.
    latest_page = client.get(f"/api/bookings/{booking_id}/messages", params={"limit": 1}, headers=headers)
    assert latest_page.status_code == 200
    assert len(latest_page.json()["messages"]) == 1
    assert latest_page.json()["messages"][0]["body"].startswith("Yes")
    assert latest_page.json()["total"] == 2 and latest_page.json()["has_more"] is True
    older_page = client.get(
        f"/api/bookings/{booking_id}/messages", params={"limit": 1, "offset": 1}, headers=headers
    ).json()
    assert older_page["messages"][0]["body"].startswith("Can we meet")
    assert older_page["has_more"] is False
    older_id = older_page["messages"][0]["id"]
    latest_id = latest_page.json()["messages"][0]["id"]
    assert client.get(
        f"/api/bookings/{booking_id}/messages", params={"after_id": latest_id}, headers=headers
    ).json()["messages"] == []
    increment = client.get(
        f"/api/bookings/{booking_id}/messages", params={"after_id": older_id}, headers=headers
    ).json()
    assert [item["id"] for item in increment["messages"]] == [latest_id]

    outsider = register("Chat Outsider", "9876543232", company="HCLTech")
    outsider_headers = {"Authorization": f"Bearer {outsider['access_token']}"}
    assert client.get(f"/api/bookings/{booking_id}/messages", headers=outsider_headers).status_code == 403
    assert client.post(f"/api/bookings/{booking_id}/messages", headers=outsider_headers, json={"body": "Hello"}).status_code == 403

    assert thread.json()["other_phone"] is None
    driver_notes = client.get("/api/notifications", headers=headers).json()
    assert driver_notes["items"][0]["title"] == "New message from Chat Passenger"
    passenger_notes = client.get("/api/notifications", headers=passenger_headers).json()
    assert passenger_notes["items"][0]["title"] == "New message from Chat Driver"
    assert passenger_notes["unread_count"] >= 1
    assert passenger_notes["total"] >= len(passenger_notes["items"])
    paged_notes = client.get(
        "/api/notifications", params={"limit": 1, "offset": 1}, headers=passenger_headers
    ).json()
    assert len(paged_notes["items"]) == 1
    assert paged_notes["items"][0]["id"] != passenger_notes["items"][0]["id"]

    assert client.post(f"/api/bookings/{booking_id}/decision?accepted=true", headers=headers).status_code == 200
    accepted_note = client.get("/api/notifications", headers=passenger_headers).json()["items"][0]
    assert accepted_note["title"] == "Ride accepted"
    assert "Phone numbers are now shared" in accepted_note["body"]
    shared = client.get(f"/api/bookings/{booking_id}/messages", headers=passenger_headers).json()
    assert shared["other_phone"] == "+919876543230"
    assert client.get(f"/api/bookings/{booking_id}/messages", headers=headers).json()["other_phone"] == "+919876543231"
    passenger_dashboard = client.get("/api/dashboard", headers=passenger_headers).json()
    assert passenger_dashboard["bookings"][0]["driver_phone"] == "+919876543230"
    assert passenger_dashboard["totals"]["bookings"] >= 1
    limited_dashboard = client.get("/api/dashboard", params={"limit": 1, "offset": 0}, headers=passenger_headers)
    assert limited_dashboard.status_code == 200 and len(limited_dashboard.json()["bookings"]) == 1
    driver_dashboard = client.get("/api/dashboard", headers=headers).json()
    incoming = next(item for item in driver_dashboard["incoming_bookings"] if item["id"] == booking_id)
    assert incoming["passenger_phone"] == "+919876543231"
    assert driver_dashboard["totals"]["offered_rides"] >= 1
    assert driver_dashboard["totals"]["incoming_bookings"] >= 1
    assert client.post("/api/notifications/read-all", headers=passenger_headers).status_code == 200
    assert client.get("/api/notifications", headers=passenger_headers).json()["unread_count"] == 0
    assert client.post("/api/notifications/999999/read", headers=passenger_headers).status_code == 404
    assert client.post(f"/api/bookings/{booking_id}/cancel", headers=passenger_headers).status_code == 200
    assert client.get("/api/notifications", headers=headers).json()["items"][0]["title"] == "Booking cancelled"
    assert client.post(f"/api/bookings/{booking_id}/messages", headers=passenger_headers, json={"body": "Still there?"}).status_code == 409


def test_password_hashing_uses_argon2id_and_upgrades_legacy_hashes():
    from passlib.context import CryptContext

    account = register("Hash User", "9876543280")
    with TestingSessionLocal() as db:
        user = db.scalar(select(User).where(User.phone == "+919876543280"))
        assert user.password_hash.startswith("$argon2id$")
        user.password_hash = CryptContext(schemes=["pbkdf2_sha256"]).hash("Password123!")
        db.commit()
    assert account["user"]["id"]
    legacy_login = client.post("/api/auth/login", json={"identifier": "+919876543280", "password": "Password123!"})
    assert legacy_login.status_code == 200
    with TestingSessionLocal() as db:
        user = db.scalar(select(User).where(User.phone == "+919876543280"))
        assert user.password_hash.startswith("$argon2id$")
    assert client.post("/api/auth/login", json={"identifier": "+919876543280", "password": "WrongPass1!"}).status_code == 401


def test_login_rate_limit_locks_after_repeated_failures():
    register("Lock User", "9876543281")
    for _ in range(5):
        failed = client.post("/api/auth/login", json={"identifier": "+919876543281", "password": "WrongPass1!"})
        assert failed.status_code == 401
    locked = client.post("/api/auth/login", json={"identifier": "+919876543281", "password": "Password123!"})
    assert locked.status_code == 429
    assert int(locked.headers["retry-after"]) > 0
    with TestingSessionLocal() as db:
        from backend.app.models import LoginAttempt
        rows = db.scalars(select(LoginAttempt)).all()
        assert any(row.locked_until is not None for row in rows)


def test_logout_revokes_session_token():
    account = register("Logout User", "9876543282")
    token = account["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    fresh = client.post("/api/auth/login", json={"identifier": "+919876543282", "password": "Password123!"})
    assert fresh.status_code == 200
    new_token = fresh.cookies.get("commutecircle_session")
    assert new_token and new_token != token
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_token}"}).status_code == 200


def test_cookie_unsafe_requests_require_origin_or_custom_header():
    account = register("Csrf User", "9876543283")
    token = account["access_token"]
    csrf_client = TestClient(app)
    csrf_client.cookies.set("commutecircle_session", token)
    no_marker = csrf_client.put("/api/profile", json={"workplace_name": "Office"})
    assert no_marker.status_code == 403
    with_header = csrf_client.put(
        "/api/profile", json={"workplace_name": "Office"}, headers={"X-Requested-With": "XMLHttpRequest"}
    )
    assert with_header.status_code == 200
    with_referer = csrf_client.put(
        "/api/profile", json={"workplace_name": "Office"}, headers={"Referer": "http://localhost:5173/profile"}
    )
    assert with_referer.status_code == 200
    bad_referer = csrf_client.put(
        "/api/profile", json={"workplace_name": "Office"}, headers={"Referer": "https://attacker.example/page"}
    )
    assert bad_referer.status_code == 403
    bad_logout = csrf_client.post("/api/auth/logout", headers={"Origin": "https://attacker.example"})
    assert bad_logout.status_code == 403


def test_upload_signature_checks_reject_fake_or_damaged_files(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIVATE_UPLOAD_DIR", str(tmp_path))
    account = register("Upload User", "9876543284")
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    fake_png = client.post("/api/profile/photo", headers=headers, files={
        "file": ("fake.png", b"\x89PNG\r\n\x1a\nnot-a-real-png", "image/png"),
    })
    assert fake_png.status_code == 415
    fake_jpeg = client.post("/api/profile/photo", headers=headers, files={
        "file": ("fake.jpg", b"\xff\xd8\xffnot-a-real-jpeg", "image/jpeg"),
    })
    assert fake_jpeg.status_code == 415
    vehicle = client.put("/api/profile/vehicle", headers=headers, json={
        "make": "Honda", "model": "Activa 6G", "registration_number": "DL 09 XY 4321",
        "license_number": "DL1420110099999", "license_expiry": "2032-12-31",
        "vehicle_type": "two_wheeler", "capacity": 2,
    })
    assert vehicle.status_code == 200
    damaged_pdf = client.post("/api/profile/vehicle/license", headers=headers, files={
        "file": ("licence.pdf", b"%PDF-1.4 no end marker here", "application/pdf"),
    })
    assert damaged_pdf.status_code == 415
    valid_pdf = client.post("/api/profile/vehicle/license", headers=headers, files={
        "file": ("licence.pdf", b"%PDF-1.4 complete document\n%%EOF", "application/pdf"),
    })
    assert valid_pdf.status_code == 200


def test_seat_overbooking_audit_logs_and_admin_search():
    driver = register("Seat Driver", "9876543285")
    driver_headers = {"Authorization": f"Bearer {driver['access_token']}"}
    with TestingSessionLocal() as db:
        account = db.scalar(select(User).where(User.phone == "+919876543285"))
        account.role = "admin"
        account.is_verified = True
        db.commit()
    assert client.put("/api/profile/vehicle", headers=driver_headers, json={
        "make": "Maruti Suzuki", "model": "Swift", "registration_number": "DL 09 XY 5555",
        "license_number": "DL1420110055555", "license_expiry": "2032-12-31",
        "vehicle_type": "four_wheeler", "capacity": 4,
    }).status_code == 200
    assert client.post("/api/profile/vehicle/license", headers=driver_headers, files={
        "file": ("licence.pdf", b"%PDF-1.4 seat driver document\n%%EOF", "application/pdf"),
    }).status_code == 200
    vehicle_id = client.get("/api/admin/licenses", headers=driver_headers).json()[0]["id"]
    assert client.post(f"/api/admin/licenses/{vehicle_id}/decision?approved=true", headers=driver_headers).status_code == 200
    ride = client.post("/api/rides", headers=driver_headers, json={
        "origin": "Dwarka", "destination": "Nehru Place",
        "departure_time": "2030-02-01T08:30:00+05:30", "seats": 1,
    })
    assert ride.status_code == 200
    ride_id = ride.json()[0]["id"]

    passenger_accounts = []
    for phone in ("9876543286", "9876543287"):
        passenger = register(f"Seat Passenger {phone[-2:]}", phone)
        headers = {"Authorization": f"Bearer {passenger['access_token']}"}
        with TestingSessionLocal() as db:
            account = db.scalar(select(User).where(User.phone == f"+91{phone}"))
            account.is_verified = True
            db.commit()
        passenger_accounts.append(headers)
    first = client.post(f"/api/rides/{ride_id}/book", headers=passenger_accounts[0])
    second = client.post(f"/api/rides/{ride_id}/book", headers=passenger_accounts[1])
    assert first.status_code == 200 and second.status_code == 200
    assert client.post(f"/api/bookings/{first.json()['id']}/decision?accepted=true", headers=driver_headers).status_code == 200
    overbooked = client.post(f"/api/bookings/{second.json()['id']}/decision?accepted=true", headers=driver_headers)
    assert overbooked.status_code == 409
    assert client.get(f"/api/rides/{ride_id}").json()["available_seats"] == 0
    dashboard = client.get("/api/dashboard", headers=driver_headers).json()
    pending = next(item for item in dashboard["incoming_bookings"] if item["id"] == second.json()["id"])
    assert pending["status"] == "requested"

    assert client.get("/api/admin/audit-logs", headers=passenger_accounts[0]).status_code == 403
    logs = client.get("/api/admin/audit-logs", headers=driver_headers)
    assert logs.status_code == 200
    actions = {item["action"] for item in logs.json()["items"]}
    assert {"admin.license_decision", "ride.publish", "booking.decision", "licence.upload"} <= actions
    assert all(item["action"] == "booking.decision" for item in client.get(
        "/api/admin/audit-logs", params={"action": "booking.decision"}, headers=driver_headers
    ).json()["items"])
    assert all("license" not in (item.get("detail") or {}) for item in logs.json()["items"])

    users = client.get("/api/admin/users", params={"q": "Seat", "limit": 2}, headers=driver_headers)
    assert users.status_code == 200
    assert users.json()["total"] >= 3
    assert len(users.json()["items"]) == 2
    assert client.get("/api/admin/users", params={"role": "driver"}, headers=driver_headers).status_code == 200
    assert client.get("/api/admin/users", headers=passenger_accounts[0]).status_code == 403
    assert client.get("/api/rides", params={"limit": 1, "offset": 0}).status_code == 200
    assert client.post("/api/rides", headers=driver_headers, json={
        "origin": "Rohini", "destination": "Saket",
        "departure_time": "2030-02-02T09:00:00+05:30", "seats": 2,
    }).status_code == 200
    assert len(client.get("/api/rides", params={"limit": 1}).json()) == 1
    assert client.get("/api/admin/verifications", params={"limit": 1, "offset": 0}, headers=driver_headers).status_code == 200


def test_concurrent_seat_updates_do_not_oversell():
    from backend.app.models import Ride, User, Vehicle

    register("Race Driver", "9876543290")
    with TestingSessionLocal() as db:
        account = db.scalar(select(User).where(User.phone == "+919876543290"))
        account.is_verified = True
        db.add(Vehicle(
            owner_id=account.id, make="Honda", model="City",
            registration_number="DL 01 CC 1234", license_status="approved",
            vehicle_type="four_wheeler", capacity=4,
        ))
        db.flush()
        ride = Ride(
            driver_id=account.id, origin="Rohini", destination="Saket",
            departure_time=datetime(2030, 3, 1, 8, 30), total_seats=1, available_seats=1,
        )
        db.add(ride)
        db.commit()
        ride_id = ride.id

    def reserve(_worker: int) -> int:
        for _attempt in range(10):
            with TestingSessionLocal() as db:
                try:
                    result = db.execute(
                        update(Ride)
                        .where(Ride.id == ride_id, Ride.available_seats > 0)
                        .values(available_seats=Ride.available_seats - 1)
                    )
                    db.commit()
                    return result.rowcount
                except OperationalError:
                    db.rollback()
                    time.sleep(0.05)
        raise AssertionError("Database stayed locked during the concurrency test")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(reserve, range(2)))
    assert sum(results) == 1
    with TestingSessionLocal() as db:
        assert db.get(Ride, ride_id).available_seats == 0


def make_driver_admin(name, phone, registration_number, license_number, vehicle_type="four_wheeler", capacity=4):
    account = register(name, phone)
    headers = {"Authorization": f"Bearer {account['access_token']}"}
    with TestingSessionLocal() as db:
        user = db.scalar(select(User).where(User.phone == f"+91{phone}"))
        user.role = "admin"
        user.is_verified = True
        db.commit()
    saved = client.put("/api/profile/vehicle", headers=headers, json={
        "make": "Maruti Suzuki" if vehicle_type == "four_wheeler" else "Honda",
        "model": "Swift" if vehicle_type == "four_wheeler" else "Activa 6G",
        "registration_number": registration_number,
        "license_number": license_number, "license_expiry": "2032-12-31",
        "vehicle_type": vehicle_type, "capacity": capacity,
    })
    assert saved.status_code == 200
    assert client.post("/api/profile/vehicle/license", headers=headers, files={
        "file": ("licence.pdf", b"%PDF-1.4 feature test licence\n%%EOF", "application/pdf"),
    }).status_code == 200
    vehicle_id = client.get("/api/admin/licenses", headers=headers).json()[0]["id"]
    assert client.post(f"/api/admin/licenses/{vehicle_id}/decision?approved=true", headers=headers).status_code == 200
    return headers, account["user"]["id"]


def make_verified_passenger(name, phone):
    account = register(name, phone)
    with TestingSessionLocal() as db:
        user = db.scalar(select(User).where(User.phone == f"+91{phone}"))
        user.is_verified = True
        db.commit()
    return {"Authorization": f"Bearer {account['access_token']}"}, account["user"]["id"]


def book_and_accept(driver_headers, passenger_headers, ride_id):
    booking = client.post(f"/api/rides/{ride_id}/book", headers=passenger_headers)
    assert booking.status_code == 200
    booking_id = booking.json()["id"]
    assert client.post(
        f"/api/bookings/{booking_id}/decision?accepted=true", headers=driver_headers
    ).status_code == 200
    return booking_id


def test_ride_search_filters_date_time_price_seats_and_vehicle():
    driver_headers, _ = make_driver_admin("Filter Driver", "9876543301", "DL 01 ZZ 9101", "DL1420110091011")
    base = {"origin": "Dwarka Sector 21", "destination": "Cyber City", "seats": 3}
    morning = client.post("/api/rides", headers=driver_headers, json={
        **base, "departure_time": "2031-05-01T08:00:00+05:30", "price_type": "paid", "price_per_seat": 80,
    }).json()[0]
    evening = client.post("/api/rides", headers=driver_headers, json={
        **base, "departure_time": "2031-05-01T18:00:00+05:30",
    }).json()[0]
    other_day = client.post("/api/rides", headers=driver_headers, json={
        "origin": "Rohini", "destination": "Saket", "seats": 3,
        "departure_time": "2031-05-02T09:00:00+05:30", "price_type": "paid", "price_per_seat": 40,
    }).json()[0]

    def ids(**params):
        response = client.get("/api/rides", params=params)
        assert response.status_code == 200
        return [ride["id"] for ride in response.json()]

    assert ids(date="2031-05-01") == [morning["id"], evening["id"]]
    assert ids(date="2031-05-01", time_from="07:00", time_to="10:00") == [morning["id"]]
    assert ids(date="2031-05-01", time_from="17:00", time_to="19:00") == [evening["id"]]
    assert ids(max_price=50) == [evening["id"], other_day["id"]]
    assert ids(sort="price", origin="Dwarka") == [evening["id"], morning["id"]]
    assert ids(price_type="paid") == [morning["id"], other_day["id"]]
    assert ids(vehicle_type="two_wheeler") == []
    assert ids(min_seats=4) == []
    assert ids(min_seats=3, sort="seats") == [morning["id"], evening["id"], other_day["id"]]
    assert client.get("/api/rides", params={"date": "01-05-2031"}).status_code == 400
    assert client.get("/api/rides", params={"date": "2031-05-01", "time_from": "25:00"}).status_code == 400


def test_reviews_after_completed_ride_and_rating_aggregates():
    from backend.app.models import Ride

    driver_headers, driver_id = make_driver_admin("Rating Driver", "9876543302", "DL 01 ZZ 9102", "DL1420110091021")
    passenger_headers, _ = make_verified_passenger("Rating Passenger", "9876543303")
    outsider_headers, _ = make_verified_passenger("Rating Outsider", "9876543304")
    ride = client.post("/api/rides", headers=driver_headers, json={
        "origin": "Dwarka Sector 21", "destination": "Cyber City",
        "departure_time": "2031-07-01T08:30:00+05:30", "seats": 2,
    }).json()[0]
    booking_id = book_and_accept(driver_headers, passenger_headers, ride["id"])
    early = client.post(f"/api/bookings/{booking_id}/review", headers=passenger_headers, json={"rating": 5})
    assert early.status_code == 409
    with TestingSessionLocal() as db:
        row = db.get(Ride, ride["id"])
        row.departure_time = datetime(2026, 1, 1, 8, 30)
        db.commit()
    assert client.post(f"/api/bookings/{booking_id}/review", headers=passenger_headers, json={"rating": 6}).status_code == 422
    assert client.post(f"/api/bookings/{booking_id}/review", headers=outsider_headers, json={"rating": 5}).status_code == 403
    review = client.post(f"/api/bookings/{booking_id}/review", headers=passenger_headers, json={
        "rating": 5, "comment": "  On time and safe.  ",
    })
    assert review.status_code == 200
    assert review.json()["comment"] == "On time and safe."
    assert client.post(f"/api/bookings/{booking_id}/review", headers=passenger_headers, json={"rating": 4}).status_code == 409
    reverse = client.post(f"/api/bookings/{booking_id}/review", headers=driver_headers, json={"rating": 4})
    assert reverse.status_code == 200

    reviews = client.get(f"/api/users/{driver_id}/reviews")
    assert reviews.status_code == 200
    data = reviews.json()
    assert data["average_rating"] == 5.0 and data["review_count"] == 1
    assert data["items"][0]["reviewer_name"] == "Rating P."
    assert data["items"][0]["comment"] == "On time and safe."
    profile = client.get("/api/profile", headers=passenger_headers).json()
    assert profile["rating"] == {"average": 4.0, "count": 1}
    detail = client.get(f"/api/rides/{ride['id']}").json()
    assert detail["driver_rating"] == 5.0 and detail["driver_review_count"] == 1
    dashboard = client.get("/api/dashboard", headers=passenger_headers).json()
    assert booking_id in dashboard["reviewed_booking_ids"]
    assert next(item for item in dashboard["bookings"] if item["id"] == booking_id)["reviewed"] is True
    notes = client.get("/api/notifications", headers=driver_headers).json()["items"]
    assert any(item["title"] == "Rating Passenger reviewed your ride" for item in notes)
    assert client.get("/api/users/999999/reviews").status_code == 404
    logs = client.get("/api/admin/audit-logs", params={"action": "review.create"}, headers=driver_headers).json()
    assert logs["total"] == 2


def test_saved_searches_and_favourite_routes_are_private():
    first = register("Saved User", "9876543305")
    headers = {"Authorization": f"Bearer {first['access_token']}"}
    second = register("Other User", "9876543306")
    other_headers = {"Authorization": f"Bearer {second['access_token']}"}
    # The shared TestClient keeps the session cookie from register, so use a fresh client.
    assert TestClient(app).get("/api/saved-searches").status_code == 401
    assert client.post("/api/saved-searches", headers=headers, json={
        "origin": "Dwarka", "departure_time": "25:00",
    }).status_code == 422
    assert client.post("/api/saved-searches", headers=headers, json={"max_price": 50}).status_code == 422
    payload = {
        "origin": "Dwarka Sector 21", "destination": "Cyber City",
        "departure_time": "08:30", "max_price": 100, "min_seats": 2,
    }
    created = client.post("/api/saved-searches", headers=headers, json=payload)
    assert created.status_code == 201
    search_id = created.json()["id"]
    assert client.post("/api/saved-searches", headers=headers, json=payload).status_code == 409
    listed = client.get("/api/saved-searches", headers=headers).json()
    assert len(listed) == 1 and listed[0]["max_price"] == 100 and listed[0]["min_seats"] == 2
    assert client.get("/api/saved-searches", headers=other_headers).json() == []
    assert client.delete(f"/api/saved-searches/{search_id}", headers=other_headers).status_code == 404
    assert client.delete(f"/api/saved-searches/{search_id}", headers=headers).status_code == 200
    assert client.get("/api/saved-searches", headers=headers).json() == []

    route = client.post("/api/favourite-routes", headers=headers, json={
        "origin": "Dwarka Sector 21", "destination": "Cyber City",
    })
    assert route.status_code == 201
    route_id = route.json()["id"]
    duplicate = client.post("/api/favourite-routes", headers=headers, json={
        "origin": "dwarka sector 21", "destination": "cyber city",
    })
    assert duplicate.status_code == 409
    assert client.post("/api/favourite-routes", headers=headers, json={
        "origin": "Saket", "destination": "saket",
    }).status_code == 422
    assert len(client.get("/api/favourite-routes", headers=headers).json()) == 1
    assert client.delete(f"/api/favourite-routes/{route_id}", headers=other_headers).status_code == 404
    assert client.delete(f"/api/favourite-routes/{route_id}", headers=headers).status_code == 200
    assert client.get("/api/favourite-routes", headers=headers).json() == []


def test_sos_alert_and_admin_analytics():
    driver_headers, _ = make_driver_admin("Safety Driver", "9876543307", "DL 01 ZZ 9107", "DL1420110091071")
    passenger_headers, _ = make_verified_passenger("Safety Passenger", "9876543308")
    outsider_headers, _ = make_verified_passenger("Safety Outsider", "9876543309")
    ride = client.post("/api/rides", headers=driver_headers, json={
        "origin": "Dwarka", "destination": "Nehru Place",
        "departure_time": "2031-08-01T08:00:00+05:30", "seats": 2,
    }).json()[0]
    booking_id = client.post(f"/api/rides/{ride['id']}/book", headers=passenger_headers).json()["id"]
    assert client.post("/api/sos", headers=outsider_headers, json={"booking_id": booking_id}).status_code == 403
    assert client.post("/api/sos", headers=passenger_headers, json={"booking_id": 999999}).status_code == 404
    assert client.post("/api/sos", headers=passenger_headers, json={
        "booking_id": booking_id, "latitude": 200,
    }).status_code == 422
    alert = client.post("/api/sos", headers=passenger_headers, json={
        "booking_id": booking_id, "message": "Driver took a different route",
        "latitude": 28.61, "longitude": 77.23,
    })
    assert alert.status_code == 200
    body = alert.json()
    assert body["status"] == "recorded"
    assert any(item["number"] == "112" for item in body["helplines"])
    assert body["guidance"]
    assert client.post("/api/sos", headers=driver_headers, json={"ride_id": ride["id"]}).status_code == 200
    notes = client.get("/api/notifications", headers=driver_headers).json()["items"]
    assert any(item["kind"] == "safety" and "Safety Passenger" in item["title"] for item in notes)

    assert client.get("/api/admin/analytics", headers=passenger_headers).status_code == 403
    analytics = client.get("/api/admin/analytics", params={"days": 7}, headers=driver_headers)
    assert analytics.status_code == 200
    data = analytics.json()
    assert data["totals"]["sos_events"] == 2 and data["totals"]["sos_events_7d"] == 2
    assert len(data["recent_sos"]) == 2 and data["recent_sos"][0]["user_name"] == "Safety Driver"
    assert data["totals"]["users"] >= 3 and data["totals"]["rides"] >= 1 and data["totals"]["bookings"] >= 1
    assert data["booking_status"].get("requested") == 1
    assert len(data["daily"]) == 7 and data["daily"][0]["date"] <= data["daily"][-1]["date"]
    assert data["daily"][-1]["new_users"] >= 3
    assert any(
        route["origin"] == "Dwarka" and route["destination"] == "Nehru Place" and route["rides"] == 1
        for route in data["top_routes"]
    )
    assert client.get("/api/admin/analytics", params={"days": 3}, headers=driver_headers).status_code == 422
    logs = client.get("/api/admin/audit-logs", params={"action": "sos.alert"}, headers=driver_headers).json()
    assert logs["total"] == 2
    assert all("message" not in (item.get("detail") or {}) for item in logs["items"])


def test_cancellation_policy_late_flag_and_history_from_dashboard():
    from backend.app.models import Booking as BookingModel, Ride as RideModel

    driver_headers, _ = make_driver_admin("Policy Driver", "9876543310", "DL 01 ZZ 9110", "DL1420110091101")
    passenger_headers, _ = make_verified_passenger("Policy Passenger", "9876543311")
    policy = client.get("/api/cancellation-policy")
    assert policy.status_code == 200
    assert policy.json()["free_cancellation_minutes"] == 60
    assert len(policy.json()["rules"]) >= 4
    ride = client.post("/api/rides", headers=driver_headers, json={
        "origin": "Saket", "destination": "Gurugram",
        "departure_time": "2031-09-01T08:00:00+05:30", "seats": 2,
    }).json()[0]
    early_booking = book_and_accept(driver_headers, passenger_headers, ride["id"])
    early = client.post(f"/api/bookings/{early_booking}/cancel", headers=passenger_headers)
    assert early.status_code == 200 and early.json()["late_cancellation"] is False

    second = client.post("/api/rides", headers=driver_headers, json={
        "origin": "Rohini", "destination": "Saket",
        "departure_time": "2031-09-02T08:00:00+05:30", "seats": 2,
    }).json()[0]
    late_booking = client.post(f"/api/rides/{second['id']}/book", headers=passenger_headers).json()["id"]
    from datetime import timedelta, timezone
    soon = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=5, minutes=50)
    with TestingSessionLocal() as db:
        db.get(RideModel, second["id"]).departure_time = soon
        db.commit()
    assert client.post(
        f"/api/bookings/{late_booking}/decision?accepted=true", headers=driver_headers
    ).status_code == 200
    late = client.post(f"/api/bookings/{late_booking}/cancel", headers=passenger_headers)
    assert late.status_code == 200 and late.json()["late_cancellation"] is True
    with TestingSessionLocal() as db:
        row = db.get(BookingModel, late_booking)
        assert row.cancelled_at is not None and row.cancelled_by_id is not None
    history = client.get("/api/dashboard", headers=passenger_headers).json()
    statuses = {item["id"]: item["status"] for item in history["bookings"]}
    assert statuses[early_booking] == "cancelled" and statuses[late_booking] == "cancelled"
    logs = client.get(
        "/api/admin/audit-logs", params={"action": "booking.cancel"}, headers=driver_headers
    ).json()["items"]
    assert any((item.get("detail") or {}).get("late_cancellation") is True for item in logs)


def test_api_rate_limiting_returns_429_with_retry_after(monkeypatch):
    register("Rate User", "9876543312")
    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "2")
    monkeypatch.setenv("API_RATE_LIMIT_PER_MINUTE", "3")
    _rate_windows.clear()
    # A cookie-free client, so the auth endpoint is checked without a signed-in session.
    anonymous = TestClient(app, headers={"Origin": "http://localhost:5173"})
    assert anonymous.get("/api/auth/me").status_code == 401
    assert anonymous.get("/api/auth/me").status_code == 401
    limited = anonymous.get("/api/auth/me")
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) > 0
    for _ in range(3):
        assert anonymous.get("/api/rides").status_code == 200
    assert anonymous.get("/api/rides").status_code == 429
    assert anonymous.get("/api/health").status_code == 200
