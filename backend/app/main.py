import hashlib
import hmac
import os
import re
import secrets
import smtplib
import base64
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from dotenv import load_dotenv
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.orm import Session

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from .database import initialize_database, get_db, SessionLocal
from .models import Booking, CommuterProfile, OtpChallenge, RecurrenceRule, Ride, User, Verification, Vehicle, Workplace
from .schemas import (
    LoginRequest, ProfileRequest, RegisterRequest, RideRequest, SignupOtpRequest,
    OtpResendRequest, OtpVerifyRequest, VerificationRequest, VehicleRequest,
)

SECRET_KEY = os.getenv("JWT_SECRET", "development-only-change-this-secret")
ALGORITHM = "HS256"
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
bearer = HTTPBearer()

app = FastAPI(title="CommuteCircle API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
initialize_database()


@app.on_event("startup")
def seed_demo_data():
    db = SessionLocal()
    try:
        if not db.scalar(select(User).where(User.email == "admin@commutecircle.local")):
            admin = User(
                name="CommuteCircle Administrator",
                email="admin@commutecircle.local",
                password_hash=pwd_context.hash("Admin123!"),
                role="admin",
                is_verified=True,
            )
            db.add(admin)
        existing_workplaces = db.scalars(select(Workplace)).all()
        workplace_names = {workplace.name for workplace in existing_workplaces}
        legacy_places = [
            ("Tech Park One", "Noida Sector 62", "Noida"),
            ("Central Business District", "Cyber City", "Gurugram"),
            ("Innovation Campus", "Connaught Place (CP)", "Delhi"),
        ]
        for old_name, name, location in legacy_places:
            old_place = next((workplace for workplace in existing_workplaces if workplace.name == old_name), None)
            if old_place and name not in workplace_names:
                old_place.name = name
                old_place.location = location
                workplace_names.discard(old_name)
                workplace_names.add(name)
        for name, location in [
            ("Noida Sector 62", "Noida"),
            ("Cyber City", "Gurugram"),
            ("Connaught Place (CP)", "Delhi"),
            ("Neelam Chowk Ajronda", "Faridabad"),
            ("Indirapuram", "Ghaziabad"),
        ]:
            if name not in workplace_names:
                db.add(Workplace(name=name, location=location))
                workplace_names.add(name)
        db.commit()
    finally:
        db.close()


def create_token(user_id: int) -> str:
    return jwt.encode(
        {"sub": str(user_id), "exp": datetime.utcnow() + timedelta(days=7)},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session")
    user = db.get(User, user_id)
    if not user or user.status != "active":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is unavailable")
    return user


def require_verified(user: User):
    if not user.is_verified:
        raise HTTPException(status_code=403, detail="Workplace verification is required")


def require_admin(user: User):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")


def user_payload(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "phone_verified": user.phone_verified,
        "email_verified": user.email_verified,
        "status": user.status,
        "is_verified": user.is_verified,
        "role": user.role,
    }


def otp_digest(code: str) -> str:
    return hmac.new(SECRET_KEY.encode(), code.encode(), hashlib.sha256).hexdigest()


def send_otp(destination: str, code: str, channel: str):
    message = f"Your CommuteCircle verification code is {code}. It expires in 5 minutes."
    if channel == "sms":
        provider = os.getenv("SMS_PROVIDER", "console").lower()
        if provider == "console":
            if os.getenv("APP_ENV", "development").lower() not in {"development", "test"}:
                raise HTTPException(status_code=503, detail="SMS delivery is not configured")
            print(f"Development OTP for {destination}: {code}")
            return "development"
        if provider != "twilio":
            raise HTTPException(status_code=503, detail="Unsupported SMS provider")
        account_sid = os.getenv("TWILIO_ACCOUNT_SID")
        auth_token = os.getenv("TWILIO_AUTH_TOKEN")
        api_key_sid = os.getenv("TWILIO_API_KEY_SID")
        api_key_secret = os.getenv("TWILIO_API_KEY_SECRET")
        from_number = os.getenv("TWILIO_FROM_NUMBER")
        if not account_sid or not from_number:
            raise HTTPException(status_code=503, detail="SMS delivery is not configured")
        if api_key_sid or api_key_secret:
            if not api_key_sid or not api_key_secret:
                raise HTTPException(status_code=503, detail="Both Twilio API key SID and secret are required")
            auth_username, auth_password = api_key_sid, api_key_secret
        elif auth_token:
            auth_username, auth_password = account_sid, auth_token
        else:
            raise HTTPException(status_code=503, detail="Twilio authentication is not configured")
        url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
        body = urllib.parse.urlencode({"To": destination, "From": from_number, "Body": message}).encode()
        request = urllib.request.Request(url, data=body)
        request.add_header("Authorization", "Basic " + base64.b64encode(f"{auth_username}:{auth_password}".encode()).decode())
        request.add_header("Content-Type", "application/x-www-form-urlencoded")
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                if response.status >= 300:
                    raise HTTPException(status_code=502, detail="SMS delivery failed")
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as error:
            raise HTTPException(status_code=502, detail="SMS delivery failed") from error
        return "sms"

    host = os.getenv("SMTP_HOST")
    sender = os.getenv("SMTP_FROM")
    if not host or not sender:
        if os.getenv("APP_ENV", "development").lower() in {"development", "test"}:
            print(f"Development OTP for {destination}: {code}")
            return "development"
        raise HTTPException(status_code=503, detail="Email delivery is not configured")
    email_message = EmailMessage()
    email_message["Subject"] = "Your CommuteCircle verification code"
    email_message["From"] = sender
    email_message["To"] = destination
    email_message.set_content(message)
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as server:
            server.starttls()
            username = os.getenv("SMTP_USERNAME")
            password = os.getenv("SMTP_PASSWORD")
            if username and password:
                server.login(username, password)
            server.send_message(email_message)
    except (OSError, smtplib.SMTPException, ValueError) as error:
        raise HTTPException(status_code=502, detail="Email delivery failed") from error
    return "email"


def create_otp_challenge(db: Session, *, purpose: str, channel: str, destination: str, phone: str | None = None,
                         email: str | None = None, user_id: int | None = None, name: str | None = None,
                         password_hash: str | None = None):
    recent = db.scalar(
        select(OtpChallenge).where(
            OtpChallenge.purpose == purpose,
            OtpChallenge.phone == phone if phone else OtpChallenge.email == email,
            OtpChallenge.consumed.is_(False),
            OtpChallenge.created_at > datetime.utcnow() - timedelta(seconds=60),
        ).order_by(OtpChallenge.created_at.desc())
    )
    if recent:
        raise HTTPException(status_code=429, detail="Please wait before requesting another code")
    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge = OtpChallenge(
        purpose=purpose, phone=phone, email=email, user_id=user_id, name=name,
        password_hash=password_hash, code_hash=otp_digest(code),
        expires_at=datetime.utcnow() + timedelta(minutes=5),
    )
    db.add(challenge)
    db.flush()
    delivery = send_otp(destination, code, channel)
    response = {"challenge_id": challenge.id, "expires_in_seconds": 300, "delivery": delivery}
    if delivery == "development":
        response["dev_code"] = code
    return response


def checked_challenge(challenge_id: int, code: str, purpose: str, db: Session) -> OtpChallenge:
    challenge = db.get(OtpChallenge, challenge_id)
    if not challenge or challenge.purpose != purpose or challenge.consumed:
        raise HTTPException(status_code=400, detail="This verification code is no longer valid")
    if challenge.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="This verification code has expired")
    if challenge.attempts >= 5:
        challenge.consumed = True
        db.commit()
        raise HTTPException(status_code=429, detail="Too many incorrect attempts; request a new code")
    challenge.attempts += 1
    if not hmac.compare_digest(challenge.code_hash, otp_digest(code)):
        db.commit()
        raise HTTPException(status_code=400, detail="Incorrect verification code")
    return challenge


def ride_payload(ride: Ride, db: Session, user: User | None = None) -> dict:
    confirmed = sum(1 for b in ride.bookings if b.status == "accepted")
    result = {
        "id": ride.id,
        "driver_id": ride.driver_id,
        "driver_name": ride.driver.name,
        "origin": ride.origin,
        "destination": ride.destination,
        "departure_time": ride.departure_time.isoformat(),
        "total_seats": ride.total_seats,
        "available_seats": max(0, ride.available_seats),
        "status": ride.status,
        "pickup_location": ride.pickup_location,
        "confirmed_passengers": confirmed,
    }
    if user and (ride.driver_id == user.id or any(b.passenger_id == user.id and b.status == "accepted" for b in ride.bookings)):
        result["pickup_location"] = ride.pickup_location
    else:
        result["pickup_location"] = "Approximate location until booking is confirmed"
    return result


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/register")
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    phone = normalize_indian_phone(data.phone)
    email = data.email
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    challenge = db.get(OtpChallenge, data.challenge_id)
    if not challenge or challenge.purpose != "signup" or not challenge.consumed or not challenge.verified:
        raise HTTPException(status_code=400, detail="Verify your phone number before creating an account")
    if challenge.phone != phone:
        raise HTTPException(status_code=400, detail="The verified phone number does not match")
    if db.scalar(select(User).where(User.phone == phone)) or (
        email and db.scalar(select(User).where(User.email == email))
    ):
        raise HTTPException(status_code=409, detail="An account already exists for this email or phone")
    user = User(
        name=data.name.strip(), email=email, phone=phone,
        password_hash=pwd_context.hash(data.password), phone_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(CommuterProfile(user_id=user.id))
    db.commit()
    db.refresh(user)
    return {"access_token": create_token(user.id), "token_type": "bearer", "user": user_payload(user)}


def normalize_indian_phone(value: str) -> str:
    phone = value.strip()
    if re.fullmatch(r"[6-9]\d{9}", phone):
        return f"+91{phone}"
    if re.fullmatch(r"\+91[6-9]\d{9}", phone):
        return phone
    raise HTTPException(status_code=422, detail="Enter a valid 10-digit Indian mobile number")


@app.post("/api/auth/signup-otp")
def signup_otp(data: SignupOtpRequest, db: Session = Depends(get_db)):
    phone = normalize_indian_phone(data.phone)
    if db.scalar(select(User).where(User.phone == phone)):
        raise HTTPException(status_code=409, detail="An account already exists for this phone number")
    challenge = create_otp_challenge(
        db, purpose="signup", channel="sms", destination=phone, phone=phone,
    )
    db.commit()
    return challenge


@app.post("/api/auth/login")
def login(data: LoginRequest, db: Session = Depends(get_db)):
    identifier = data.identifier.strip().lower()
    user = db.scalar(select(User).where(User.email == identifier))
    if not user:
        user = db.scalar(select(User).where(User.phone == data.identifier.strip()))
    if not user or not pwd_context.verify(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Phone/email or password is incorrect")
    if user.phone and not user.phone_verified:
        raise HTTPException(status_code=403, detail="Verify your phone number before signing in")
    return {"access_token": create_token(user.id), "token_type": "bearer", "user": user_payload(user)}


@app.post("/api/auth/verify-phone")
def verify_phone(data: OtpVerifyRequest, db: Session = Depends(get_db)):
    challenge = checked_challenge(data.challenge_id, data.code, "signup", db)
    if not challenge.phone:
        raise HTTPException(status_code=400, detail="This verification code is not linked to a phone number")
    if db.scalar(select(User).where(User.phone == challenge.phone)):
        raise HTTPException(status_code=409, detail="An account already exists for this phone number")
    challenge.consumed = True
    challenge.verified = True
    db.commit()
    return {"phone_verified": True}


@app.post("/api/auth/resend-phone")
def resend_phone_otp(data: OtpResendRequest, db: Session = Depends(get_db)):
    challenge = db.get(OtpChallenge, data.challenge_id)
    if not challenge or challenge.purpose != "signup" or challenge.consumed or not challenge.phone:
        raise HTTPException(status_code=400, detail="This signup verification cannot be resent")
    if challenge.created_at > datetime.utcnow() - timedelta(seconds=60):
        raise HTTPException(status_code=429, detail="Please wait before requesting another code")
    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge.code_hash = otp_digest(code)
    challenge.created_at = datetime.utcnow()
    challenge.expires_at = datetime.utcnow() + timedelta(minutes=5)
    challenge.attempts = 0
    delivery = send_otp(challenge.phone, code, "sms")
    db.commit()
    response = {"challenge_id": challenge.id, "expires_in_seconds": 300, "delivery": delivery}
    if delivery == "development":
        response["dev_code"] = code
    return response


@app.post("/api/auth/email-otp")
def send_email_otp(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.email:
        raise HTTPException(status_code=400, detail="Add an email address before requesting email verification")
    if user.email_verified:
        raise HTTPException(status_code=409, detail="Email is already verified")
    result = create_otp_challenge(
        db, purpose="email", channel="email", destination=user.email, email=user.email, user_id=user.id,
    )
    db.commit()
    return result


@app.post("/api/auth/verify-email")
def verify_email(data: OtpVerifyRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    challenge = checked_challenge(data.challenge_id, data.code, "email", db)
    if challenge.user_id != user.id:
        raise HTTPException(status_code=403, detail="This code belongs to another account")
    challenge.consumed = True
    user.email_verified = True
    db.commit()
    return {"email_verified": True}


@app.get("/api/auth/me")
def me(user: User = Depends(current_user)):
    return user_payload(user)


@app.get("/api/profile")
def get_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    profile = db.scalar(select(CommuterProfile).where(CommuterProfile.user_id == user.id))
    vehicle = db.scalar(select(Vehicle).where(Vehicle.owner_id == user.id))
    verification = db.scalar(
        select(Verification).where(Verification.user_id == user.id).order_by(Verification.id.desc())
    )
    return {
        "user": user_payload(user),
        "verification_status": verification.status if verification else "not_submitted",
        "profile": {
            "workplace_id": profile.workplace_id if profile else None,
            "preferred_time": profile.preferred_time if profile else None,
            "phone": profile.phone if profile else None,
        } if profile else None,
        "vehicle": {
            "id": vehicle.id,
            "model": vehicle.model,
            "vehicle_type": vehicle.vehicle_type,
            "capacity": vehicle.capacity,
            "license_status": vehicle.license_status,
            "license_file_name": vehicle.license_file_name,
        } if vehicle else None,
    }


@app.put("/api/profile")
def update_profile(data: ProfileRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    profile = db.scalar(select(CommuterProfile).where(CommuterProfile.user_id == user.id))
    if not profile:
        profile = CommuterProfile(user_id=user.id)
        db.add(profile)
    profile.workplace_id = data.workplace_id
    profile.preferred_time = data.preferred_time
    profile.phone = data.phone
    db.commit()
    return {"status": "updated"}


@app.put("/api/profile/vehicle")
def update_vehicle(data: VehicleRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.phone_verified:
        raise HTTPException(status_code=403, detail="Verify your phone number before registering a vehicle")
    capacities = {"two_wheeler": {2}, "four_wheeler": {4, 6, 7}}
    if data.vehicle_type not in capacities or data.capacity not in capacities[data.vehicle_type]:
        raise HTTPException(status_code=422, detail="Two-wheelers allow 2 seats; four-wheelers allow 4, 6, or 7 seats")
    vehicle = db.scalar(select(Vehicle).where(Vehicle.owner_id == user.id))
    if not vehicle:
        vehicle = Vehicle(owner_id=user.id)
        db.add(vehicle)
    elif (vehicle.model, vehicle.vehicle_type, vehicle.capacity) != (data.model, data.vehicle_type, data.capacity):
        vehicle.license_path = None
        vehicle.license_file_name = None
        vehicle.license_status = "not_submitted"
        vehicle.license_uploaded_at = None
        vehicle.license_reviewed_at = None
    vehicle.model = data.model
    vehicle.capacity = data.capacity
    vehicle.vehicle_type = data.vehicle_type
    user.role = "driver"
    db.commit()
    return {"model": vehicle.model, "vehicle_type": vehicle.vehicle_type, "capacity": vehicle.capacity, "license_status": vehicle.license_status}


@app.post("/api/profile/vehicle/license")
def upload_driver_license(
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    vehicle = db.scalar(select(Vehicle).where(Vehicle.owner_id == user.id))
    if not vehicle:
        raise HTTPException(status_code=400, detail="Register your vehicle before uploading a driving licence")
    allowed = {
        "application/pdf": (".pdf", b"%PDF-"),
        "image/jpeg": (".jpg", b"\xff\xd8\xff"),
        "image/png": (".png", b"\x89PNG\r\n\x1a\n"),
    }
    if file.content_type not in allowed:
        raise HTTPException(status_code=415, detail="Upload a PDF, JPG, or PNG licence image")
    content = file.file.read(5 * 1024 * 1024 + 1)
    extension, signature = allowed[file.content_type]
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Driving licence file must be 5 MB or smaller")
    if not content.startswith(signature):
        raise HTTPException(status_code=415, detail="The uploaded file does not match its declared format")
    storage_dir = Path(os.getenv("PRIVATE_UPLOAD_DIR", str(Path(__file__).parent.parent / "private_uploads"))).resolve()
    storage_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{extension}"
    destination = storage_dir / stored_name
    destination.write_bytes(content)
    vehicle.license_path = str(destination)
    vehicle.license_file_name = Path(file.filename or f"driving-licence{extension}").name[:255]
    vehicle.license_status = "pending"
    vehicle.license_uploaded_at = datetime.utcnow()
    vehicle.license_reviewed_at = None
    db.commit()
    return {"status": vehicle.license_status, "file_name": vehicle.license_file_name}


@app.get("/api/workplaces")
def workplaces(db: Session = Depends(get_db)):
    rows = db.scalars(select(Workplace)).all()
    unique = {}
    for row in rows:
        unique.setdefault(row.name.casefold(), row)
    return [{"id": row.id, "name": row.name, "location": row.location} for row in unique.values()]


@app.post("/api/verification")
def submit_verification(data: VerificationRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    pending = db.scalar(select(Verification).where(Verification.user_id == user.id, Verification.status == "pending"))
    if pending:
        raise HTTPException(status_code=409, detail="A verification request is already pending")
    verification = Verification(user_id=user.id, method=data.method, evidence=data.evidence)
    db.add(verification)
    db.commit()
    db.refresh(verification)
    return {"id": verification.id, "status": verification.status}


@app.get("/api/admin/verifications")
def pending_verifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_admin(user)
    rows = db.scalars(select(Verification).where(Verification.status == "pending")).all()
    return [{
        "id": row.id,
        "user_id": row.user_id,
        "name": db.get(User, row.user_id).name,
        "method": row.method,
        "evidence": row.evidence,
        "status": row.status,
    } for row in rows]


@app.get("/api/admin/licenses")
def pending_licenses(user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_admin(user)
    rows = db.scalars(select(Vehicle).where(Vehicle.license_status == "pending")).all()
    return [{
        "id": row.id,
        "owner_id": row.owner_id,
        "owner_name": db.get(User, row.owner_id).name,
        "vehicle_type": row.vehicle_type,
        "model": row.model,
        "capacity": row.capacity,
        "file_name": row.license_file_name,
        "uploaded_at": row.license_uploaded_at.isoformat() if row.license_uploaded_at else None,
    } for row in rows]


@app.get("/api/admin/licenses/{vehicle_id}/document")
def view_license(vehicle_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_admin(user)
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle or not vehicle.license_path:
        raise HTTPException(status_code=404, detail="Driving licence document not found")
    document = Path(vehicle.license_path).resolve()
    private_dir = Path(os.getenv("PRIVATE_UPLOAD_DIR", str(Path(__file__).parent.parent / "private_uploads"))).resolve()
    if private_dir not in document.parents or not document.is_file():
        raise HTTPException(status_code=404, detail="Driving licence document not found")
    media_type = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".png": "image/png"}.get(document.suffix, "application/octet-stream")
    return FileResponse(
        document,
        media_type=media_type,
        filename=vehicle.license_file_name or document.name,
        content_disposition_type="inline",
    )


@app.post("/api/admin/licenses/{vehicle_id}/decision")
def license_decision(
    vehicle_id: int,
    approved: bool,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_admin(user)
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle or not vehicle.license_path:
        raise HTTPException(status_code=404, detail="Driving licence submission not found")
    if vehicle.license_status != "pending":
        raise HTTPException(status_code=409, detail="Driving licence is no longer pending review")
    vehicle.license_status = "approved" if approved else "rejected"
    vehicle.license_reviewed_at = datetime.utcnow()
    db.commit()
    return {"vehicle_id": vehicle.id, "status": vehicle.license_status}


@app.post("/api/admin/verifications/{verification_id}/decision")
def verification_decision(verification_id: int, approved: bool, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_admin(user)
    row = db.get(Verification, verification_id)
    if not row:
        raise HTTPException(status_code=404, detail="Verification request not found")
    row.status = "approved" if approved else "rejected"
    row.reviewed_at = datetime.utcnow()
    account = db.get(User, row.user_id)
    account.is_verified = approved
    db.commit()
    return {"id": row.id, "status": row.status}


@app.post("/api/rides")
def create_ride(data: RideRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if data.origin.casefold() == data.destination.casefold():
        raise HTTPException(status_code=422, detail="Choose different pickup and destination places")
    current_time = datetime.now(data.departure_time.tzinfo) if data.departure_time.tzinfo else datetime.now()
    if data.departure_time <= current_time:
        raise HTTPException(status_code=422, detail="Choose a departure time in the future")
    weekdays = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
    if any(day not in weekdays for day in data.recurrence_days):
        raise HTTPException(status_code=422, detail="Choose valid weekdays for a recurring ride")
    if bool(data.recurrence_days) != bool(data.recurrence_end):
        raise HTTPException(status_code=422, detail="Recurring rides require weekdays and an end date")
    require_verified(user)
    vehicle = db.scalar(select(Vehicle).where(Vehicle.owner_id == user.id))
    if not vehicle:
        raise HTTPException(status_code=400, detail="Add a vehicle before offering rides")
    if vehicle.license_status != "approved":
        raise HTTPException(status_code=403, detail="Your driving licence must be approved before offering rides")
    if data.seats > vehicle.capacity:
        raise HTTPException(status_code=400, detail="Seats cannot exceed vehicle capacity")

    rule = None
    if data.recurrence_days and data.recurrence_end:
        try:
            recurrence_end = datetime.strptime(data.recurrence_end, "%Y-%m-%d").date()
        except ValueError as error:
            raise HTTPException(status_code=422, detail="Enter the recurrence end date as YYYY-MM-DD") from error
        if recurrence_end < data.departure_time.date():
            raise HTTPException(status_code=422, detail="Recurrence end date cannot be before the departure date")
        rule = RecurrenceRule(days=",".join(data.recurrence_days), end_date=data.recurrence_end)
        db.add(rule)
        db.flush()

    rides_created = []
    ride = Ride(
        driver_id=user.id, origin=data.origin, destination=data.destination,
        departure_time=data.departure_time, total_seats=data.seats,
        available_seats=data.seats, pickup_location=data.pickup_location,
        recurrence_rule_id=rule.id if rule else None,
    )
    db.add(ride)
    db.flush()
    rides_created.append(ride)
    if rule:
        rule.ride_id = ride.id
        end = recurrence_end
        day_names = set(data.recurrence_days)
        current = data.departure_time
        while current.date() <= end:
            weekday = current.strftime("%A")
            if weekday in day_names and current != data.departure_time:
                occurrence = Ride(
                    driver_id=user.id, origin=data.origin, destination=data.destination,
                    departure_time=current, total_seats=data.seats, available_seats=data.seats,
                    pickup_location=data.pickup_location, recurrence_rule_id=rule.id,
                )
                db.add(occurrence)
                rides_created.append(occurrence)
            current += timedelta(days=1)
    db.commit()
    for item in rides_created:
        db.refresh(item)
    return [ride_payload(item, db, user) for item in rides_created]


def bearer_optional(credentials: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)), db: Session = Depends(get_db)) -> User | None:
    if not credentials:
        return None
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        return db.get(User, int(payload["sub"]))
    except (JWTError, KeyError, ValueError):
        return None


@app.get("/api/rides")
def search_rides(origin: str = "", destination: str = "", departure_time: str = "", user: User | None = Depends(bearer_optional), db: Session = Depends(get_db)):
    rows = db.scalars(select(Ride).where(Ride.status == "scheduled", Ride.available_seats > 0)).all()
    results = []
    for ride in rows:
        if origin and origin.lower() not in ride.origin.lower():
            continue
        if destination and destination.lower() not in ride.destination.lower():
            continue
        if departure_time:
            try:
                target = datetime.fromisoformat(departure_time)
                if abs((ride.departure_time - target).total_seconds()) > 30 * 60:
                    continue
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid departure_time")
        results.append(ride_payload(ride, db, user))
    return results


@app.get("/api/rides/{ride_id}")
def ride_detail(ride_id: int, user: User | None = Depends(bearer_optional), db: Session = Depends(get_db)):
    ride = db.get(Ride, ride_id)
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")
    return ride_payload(ride, db, user)


@app.post("/api/rides/{ride_id}/book")
def request_booking(ride_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_verified(user)
    ride = db.get(Ride, ride_id)
    if not ride or ride.status != "scheduled":
        raise HTTPException(status_code=404, detail="Ride is not available")
    if ride.driver_id == user.id:
        raise HTTPException(status_code=400, detail="A driver cannot book their own ride")
    existing = db.scalar(select(Booking).where(
        Booking.ride_id == ride_id,
        Booking.passenger_id == user.id,
        Booking.status.in_(["requested", "accepted"]),
    ))
    if existing:
        raise HTTPException(status_code=409, detail="You already have an active booking for this ride")
    if ride.available_seats <= 0:
        raise HTTPException(status_code=409, detail="This ride is full")
    booking = Booking(ride_id=ride_id, passenger_id=user.id, status="requested")
    db.add(booking)
    db.commit()
    db.refresh(booking)
    return {"id": booking.id, "status": booking.status}


@app.post("/api/bookings/{booking_id}/decision")
def booking_decision(booking_id: int, accepted: bool, user: User = Depends(current_user), db: Session = Depends(get_db)):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    ride = db.get(Ride, booking.ride_id)
    if ride.driver_id != user.id:
        raise HTTPException(status_code=403, detail="Only the assigned driver can manage this booking")
    if booking.status != "requested":
        raise HTTPException(status_code=409, detail="Booking is no longer pending")
    if accepted:
        if ride.available_seats <= 0:
            raise HTTPException(status_code=409, detail="This ride is full")
        booking.status = "accepted"
        ride.available_seats -= 1
    else:
        booking.status = "rejected"
    db.commit()
    return {"id": booking.id, "status": booking.status}


@app.post("/api/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    ride = db.get(Ride, booking.ride_id)
    if user.id not in (booking.passenger_id, ride.driver_id):
        raise HTTPException(status_code=403, detail="You cannot cancel this booking")
    if booking.status not in ("requested", "accepted"):
        raise HTTPException(status_code=409, detail="Booking cannot be cancelled")
    if booking.status == "accepted":
        ride.available_seats = min(ride.total_seats, ride.available_seats + 1)
    booking.status = "cancelled"
    db.commit()
    return {"id": booking.id, "status": booking.status}


@app.post("/api/rides/{ride_id}/cancel")
def cancel_ride(ride_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ride = db.get(Ride, ride_id)
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")
    if ride.driver_id != user.id:
        raise HTTPException(status_code=403, detail="Only the assigned driver can cancel this ride")
    if ride.status != "scheduled":
        raise HTTPException(status_code=409, detail="Ride cannot be cancelled")
    ride.status = "cancelled"
    for booking in ride.bookings:
        if booking.status in ("requested", "accepted"):
            booking.status = "cancelled"
    db.commit()
    return {"id": ride.id, "status": ride.status}


@app.get("/api/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    offered = db.scalars(select(Ride).where(Ride.driver_id == user.id)).all()
    passenger_bookings = db.scalars(select(Booking).where(Booking.passenger_id == user.id)).all()
    offered_ids = [ride.id for ride in offered]
    incoming = []
    if offered_ids:
        incoming = db.scalars(select(Booking).where(Booking.ride_id.in_(offered_ids))).all()
    return {
        "offered_rides": [ride_payload(ride, db, user) for ride in offered],
        "bookings": [{
            "id": item.id,
            "status": item.status,
            "ride": ride_payload(db.get(Ride, item.ride_id), db, user),
        } for item in passenger_bookings],
        "incoming_bookings": [{
            "id": item.id,
            "status": item.status,
            "passenger_name": item.passenger.name,
            "ride": ride_payload(db.get(Ride, item.ride_id), db, user),
        } for item in incoming],
    }
