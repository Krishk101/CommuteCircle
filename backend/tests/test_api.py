import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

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
def clean_database(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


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
        files={"file": ("licence.pdf", b"%PDF-1.4 test document", "application/pdf")},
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
        files={"file": ("another-licence.pdf", b"%PDF-1.4 test document", "application/pdf")},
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
    assert response.json() == {"status": "ok"}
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
        files={"file": ("licence.pdf", b"%PDF-1.4 test document", "application/pdf")},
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
        "file": ("me.png", b"\x89PNG\r\n\x1a\nprofile-photo", "image/png"),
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
        files={"file": ("licence.pdf", b"%PDF-1.4 test document", "application/pdf")},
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
        "file": ("licence.pdf", b"%PDF-1.4 chat driver licence", "application/pdf"),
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

    assert client.post(f"/api/bookings/{booking_id}/decision?accepted=true", headers=headers).status_code == 200
    accepted_note = client.get("/api/notifications", headers=passenger_headers).json()["items"][0]
    assert accepted_note["title"] == "Ride accepted"
    assert "Phone numbers are now shared" in accepted_note["body"]
    shared = client.get(f"/api/bookings/{booking_id}/messages", headers=passenger_headers).json()
    assert shared["other_phone"] == "+919876543230"
    assert client.get(f"/api/bookings/{booking_id}/messages", headers=headers).json()["other_phone"] == "+919876543231"
    passenger_dashboard = client.get("/api/dashboard", headers=passenger_headers).json()
    assert passenger_dashboard["bookings"][0]["driver_phone"] == "+919876543230"
    driver_dashboard = client.get("/api/dashboard", headers=headers).json()
    incoming = next(item for item in driver_dashboard["incoming_bookings"] if item["id"] == booking_id)
    assert incoming["passenger_phone"] == "+919876543231"
    assert client.post("/api/notifications/read-all", headers=passenger_headers).status_code == 200
    assert client.get("/api/notifications", headers=passenger_headers).json()["unread_count"] == 0
    assert client.post("/api/notifications/999999/read", headers=passenger_headers).status_code == 404
    assert client.post(f"/api/bookings/{booking_id}/cancel", headers=passenger_headers).status_code == 200
    assert client.get("/api/notifications", headers=headers).json()["items"][0]["title"] == "Booking cancelled"
    assert client.post(f"/api/bookings/{booking_id}/messages", headers=passenger_headers, json={"body": "Still there?"}).status_code == 409
