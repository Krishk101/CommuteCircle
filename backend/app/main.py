import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import smtplib
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from dotenv import load_dotenv
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import case, delete, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from .catalog import COMPANIES, VEHICLE_BRANDS, company_domains, email_matches_company, is_listed_company
from .database import engine, initialize_database, get_db, SessionLocal
from .models import (
    AuditLog, Booking, ChatMessage, CommuterProfile, EmergencyEvent, FavouriteRoute, LoginAttempt,
    Notification, OtpChallenge, RecurrenceRule, Ride, RideReview, SavedSearch, User, UserSession,
    Verification, Vehicle, Workplace, utc_now,
)
from .schemas import (
    ChatMessageRequest, FavouriteRouteRequest, LoginRequest, ProfileRequest, RegisterRequest,
    ReviewRequest, RideRequest, SavedSearchRequest, SignupOtpRequest, SosRequest,
    OtpResendRequest, OtpVerifyRequest, VerificationRequest, VehicleRequest,
    WorkplaceEmailRequest, WorkplaceEmailVerifyRequest,
)

APP_ENV = os.getenv("APP_ENV", "production").strip().lower()
if APP_ENV not in {"development", "test", "staging", "production"}:
    raise RuntimeError("APP_ENV must be development, test, staging, or production")
IS_SECURE_ENV = APP_ENV in {"staging", "production"}
SECRET_KEY = os.getenv("JWT_SECRET", "")
LICENSE_HASH_KEY = os.getenv("LICENSE_HASH_KEY", SECRET_KEY if not IS_SECURE_ENV else "")
ALGORITHM = "HS256"
SESSION_COOKIE = "commutecircle_session"
SESSION_MAX_AGE = int(os.getenv("SESSION_MAX_AGE_HOURS", "12")) * 60 * 60
OTP_RESEND_COOLDOWN = 60
LOGIN_MAX_ATTEMPTS = max(1, int(os.getenv("LOGIN_MAX_ATTEMPTS", "5")))
LOGIN_IP_MAX_ATTEMPTS = max(LOGIN_MAX_ATTEMPTS, 20)
LOGIN_LOCKOUT_SECONDS = max(60, int(os.getenv("LOGIN_LOCKOUT_SECONDS", "900")))
CANCEL_FREE_WINDOW_MINUTES = max(0, int(os.getenv("CANCEL_FREE_WINDOW_MINUTES", "60")))
SAFETY_HELPLINES = [
    {"name": "Emergency (all services)", "number": "112"},
    {"name": "Police", "number": "100"},
    {"name": "Ambulance", "number": "108"},
    {"name": "Women helpline", "number": "1091"},
]
SAFETY_GUIDANCE = [
    "If you are in immediate danger, call 112 now.",
    "Share your live location with a trusted person.",
    "Move to a public, well-lit place if you can do so safely.",
    "Tell the driver or passenger that you have shared your trip details.",
    "Keep trip details in the in-app chat so there is a written record.",
]
logger = logging.getLogger("commutecircle")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
INDIA_TZ = timezone(timedelta(hours=5, minutes=30))
ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173" if APP_ENV != "production" else "",
    ).split(",")
    if origin.strip()
]
if IS_SECURE_ENV:
    if len(SECRET_KEY) < 32 or SECRET_KEY == "development-only-change-this-secret":
        raise RuntimeError("Set JWT_SECRET to a random value of at least 32 characters in production")
    if len(LICENSE_HASH_KEY) < 32 or LICENSE_HASH_KEY == SECRET_KEY:
        raise RuntimeError("Set LICENSE_HASH_KEY to an independent random value of at least 32 characters in production")
    if not ALLOWED_ORIGINS or "*" in ALLOWED_ORIGINS:
        raise RuntimeError("Set CORS_ORIGINS to explicit production origins")
    if any(not origin.startswith("https://") for origin in ALLOWED_ORIGINS):
        raise RuntimeError("Production CORS_ORIGINS must use HTTPS")
    if engine.dialect.name != "postgresql":
        raise RuntimeError("Production and staging require PostgreSQL; SQLite is supported only in development/test")

# New passwords use Argon2id. The legacy PBKDF2 context only verifies old hashes,
# and each successful sign-in upgrades the stored hash to Argon2id.
argon2_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return argon2_hasher.hash(password)


def verify_password(password: str, stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    if stored_hash.startswith("$argon2"):
        try:
            return argon2_hasher.verify(stored_hash, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False
    try:
        return pwd_context.verify(password, stored_hash)
    except (ValueError, TypeError):
        return False


def password_needs_upgrade(stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    if not stored_hash.startswith("$argon2id$"):
        return True
    try:
        return argon2_hasher.check_needs_rehash(stored_hash)
    except InvalidHashError:
        return True

@asynccontextmanager
async def lifespan(_app: FastAPI):
    seed_demo_data()
    yield


app = FastAPI(
    title="CommuteCircle API",
    version="1.0.0",
    docs_url=None if IS_SECURE_ENV else "/docs",
    redoc_url=None if IS_SECURE_ENV else "/redoc",
    openapi_url=None if IS_SECURE_ENV else "/openapi.json",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
)
if os.getenv("COMMUTECIRCLE_SKIP_DB_INIT") != "1":
    initialize_database()


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    if IS_SECURE_ENV:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-Request-ID"] = getattr(request.state, "request_id", "")
    return response


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request.state.request_id = uuid.uuid4().hex[:16]
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        # One JSON line per request. Query strings and bodies are not logged,
        # so search terms, phone numbers, and tokens stay out of the logs.
        logger.info(json.dumps({
            "event": "http_request",
            "request_id": getattr(request.state, "request_id", ""),
            "method": request.method,
            "path": request.url.path,
            "status": status_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "client": request.client.host if request.client else None,
        }, separators=(",", ":")))


_rate_windows: dict[str, list[float]] = {}
_rate_lock = threading.Lock()


def rate_limit_for(path: str) -> int:
    if path.startswith("/api/auth/"):
        return max(1, int(os.getenv("AUTH_RATE_LIMIT_PER_MINUTE", "60")))
    return max(1, int(os.getenv("API_RATE_LIMIT_PER_MINUTE", "300")))


@app.middleware("http")
async def limit_api_rate(request: Request, call_next):
    """Sliding-window rate limit per client IP. Limits are read from the env at request time."""
    path = request.url.path
    if not path.startswith("/api/") or path == "/api/health":
        return await call_next(request)
    bucket = "auth" if path.startswith("/api/auth/") else "api"
    limit = rate_limit_for(path)
    key = f"{(request.client.host if request.client else 'unknown')}|{bucket}"
    now = time.monotonic()
    with _rate_lock:
        window = [stamp for stamp in _rate_windows.get(key, []) if now - stamp < 60]
        if len(window) >= limit:
            retry_after = max(1, int(60 - (now - window[0])))
            _rate_windows[key] = window
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please wait a moment and try again."},
                headers={"Retry-After": str(retry_after)},
            )
        window.append(now)
        _rate_windows[key] = window
        if len(_rate_windows) > 5000:
            for stale in [name for name, stamps in _rate_windows.items() if not stamps or now - stamps[-1] > 120]:
                _rate_windows.pop(stale, None)
    return await call_next(request)


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, _error: SQLAlchemyError):
    request_id = getattr(request.state, "request_id", "-")
    logger.exception("Database error (request %s) on %s %s", request_id, request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "We could not complete that request. Please try again."})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, _error: Exception):
    request_id = getattr(request.state, "request_id", "-")
    logger.exception("Unhandled error (request %s) on %s %s", request_id, request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "We could not complete that request. Please try again."})


def seed_demo_data():
    db = SessionLocal()
    try:
        admin_email = os.getenv("ADMIN_BOOTSTRAP_EMAIL", "").strip().lower()
        admin_password = os.getenv("ADMIN_BOOTSTRAP_PASSWORD", "")
        if bool(admin_email) != bool(admin_password):
            raise RuntimeError("Set both ADMIN_BOOTSTRAP_EMAIL and ADMIN_BOOTSTRAP_PASSWORD for administrator bootstrap")
        existing_admin = db.scalar(select(User).where(User.role == "admin").limit(1))
        if IS_SECURE_ENV and not existing_admin and not admin_email:
            raise RuntimeError("Create the first administrator with ADMIN_BOOTSTRAP_EMAIL and ADMIN_BOOTSTRAP_PASSWORD")
        if APP_ENV in {"development", "test"} and not db.scalar(
            select(User).where(User.email == "admin@commutecircle.local")
        ):
            admin = User(
                name="CommuteCircle Administrator",
                email="admin@commutecircle.local",
                password_hash=hash_password("Admin123!"),
                role="admin",
                is_verified=True,
            )
            db.add(admin)
        elif admin_email and admin_password:
            if (
                len(admin_password) < 16
                or not any(character.isupper() for character in admin_password)
                or not any(character.islower() for character in admin_password)
                or not any(character.isdigit() for character in admin_password)
                or not any(not character.isalnum() for character in admin_password)
            ):
                raise RuntimeError("Bootstrap admin password must be 16+ characters with mixed case, a number, and a symbol")
            bootstrap_user = db.scalar(select(User).where(User.email == admin_email))
            if bootstrap_user and bootstrap_user.role != "admin":
                raise RuntimeError("ADMIN_BOOTSTRAP_EMAIL is already assigned to a non-administrator account")
            if not bootstrap_user:
                db.add(User(
                    name="CommuteCircle Administrator",
                    email=admin_email,
                    password_hash=hash_password(admin_password),
                    role="admin",
                    is_verified=True,
                ))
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
            ("Nehru Place", "Delhi"),
            ("Saket", "Delhi"),
            ("Aerocity", "Delhi"),
            ("Dwarka Sector 21", "Delhi"),
            ("Anand Vihar", "Delhi"),
            ("Noida Sector 18", "Noida"),
            ("Noida Sector 125", "Noida"),
            ("Noida Sector 137", "Noida"),
            ("Film City", "Noida"),
            ("Pari Chowk", "Greater Noida"),
            ("Greater Noida West", "Greater Noida"),
            ("Udyog Vihar", "Gurugram"),
            ("Golf Course Road", "Gurugram"),
            ("Millennium City Centre", "Gurugram"),
            ("Manesar", "Gurugram"),
            ("Faridabad Sector 15", "Faridabad"),
            ("Surajkund", "Faridabad"),
            ("Vaishali", "Ghaziabad"),
            ("Crossings Republik", "Ghaziabad"),
            ("Raj Nagar Extension", "Ghaziabad"),
            ("Bahadurgarh", "Delhi NCR"),
            ("Sonipat", "Delhi NCR"),
        ]:
            if name not in workplace_names:
                db.add(Workplace(name=name, location=location))
                workplace_names.add(name)
        db.commit()
    finally:
        db.close()


def create_token(user: User, db: Session) -> str:
    now = datetime.now(timezone.utc)
    expires = now + timedelta(seconds=SESSION_MAX_AGE)
    jti = secrets.token_urlsafe(24)
    # Remove expired session rows for this user so the table does not grow forever.
    db.execute(delete(UserSession).where(UserSession.expires_at < utc_now()))
    db.add(UserSession(user_id=user.id, jti=jti, expires_at=expires.replace(tzinfo=None)))
    db.commit()
    return jwt.encode(
        {
            "sub": str(user.id),
            "jti": jti,
            "iat": int(now.timestamp()),
            "exp": expires,
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


def set_session_cookie(response: Response, token: str):
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        secure=IS_SECURE_ENV,
        samesite="strict",
        path="/api",
    )


def decode_user_token(token: str, db: Session) -> User:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM], options={"require_exp": True})
        user_id = int(payload["sub"])
        jti = str(payload["jti"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session")
    session_row = db.scalar(
        select(UserSession).where(UserSession.jti == jti, UserSession.user_id == user_id)
    )
    if not session_row or session_row.revoked_at is not None or session_row.expires_at <= utc_now():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Your session has ended. Sign in again.")
    user = db.get(User, user_id)
    if not user or user.status != "active":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is unavailable")
    return user


def same_origin_request(request: Request) -> bool:
    """CSRF check for cookie-authenticated unsafe requests.

    Accept an allowed Origin or Referer. If the browser sends neither, require the
    custom X-Requested-With header, which cross-origin pages cannot add without a
    CORS preflight that this API rejects.
    """
    origin = request.headers.get("origin")
    if origin:
        return origin.rstrip("/") in ALLOWED_ORIGINS
    referer = request.headers.get("referer")
    if referer:
        parts = urlsplit(referer)
        if parts.scheme and parts.netloc:
            return f"{parts.scheme}://{parts.netloc}" in ALLOWED_ORIGINS
    return request.headers.get("x-requested-with", "").lower() == "xmlhttprequest"


def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    token = credentials.credentials if credentials else request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in to continue")
    if not credentials and request.method not in {"GET", "HEAD", "OPTIONS"}:
        if not same_origin_request(request):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Request origin is not allowed")
    return decode_user_token(token, db)


def require_verified(user: User):
    if not user.is_verified:
        raise HTTPException(status_code=403, detail="Workplace verification is required")


def require_admin(user: User):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")


def client_ip(request: Request | None) -> str | None:
    if request is None or request.client is None:
        return None
    return request.client.host


def audit(
    db: Session,
    action: str,
    *,
    actor_id: int | None = None,
    target_type: str | None = None,
    target_id: int | str | None = None,
    detail: dict | None = None,
    request: Request | None = None,
):
    """Record an important security or administrative event. Never pass secrets or full tokens."""
    db.add(AuditLog(
        actor_id=actor_id,
        action=action[:80],
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        ip_address=client_ip(request),
        user_agent=(request.headers.get("user-agent", "")[:255] or None) if request else None,
        detail=json.dumps(detail, default=str, separators=(",", ":")) if detail else None,
    ))


def audit_payload(row: AuditLog) -> dict:
    detail = None
    if row.detail:
        try:
            detail = json.loads(row.detail)
        except ValueError:
            detail = None
    return {
        "id": row.id,
        "actor_id": row.actor_id,
        "action": row.action,
        "target_type": row.target_type,
        "target_id": row.target_id,
        "ip_address": row.ip_address,
        "detail": detail,
        "created_at": row.created_at.replace(tzinfo=timezone.utc).isoformat(),
    }


def rate_limit_key(scope: str, value: str) -> str:
    return hashlib.sha256(f"{scope}|{value}".encode()).hexdigest()[:64]


def check_login_limit(db: Session, key: str):
    row = db.get(LoginAttempt, key)
    if not row or not row.locked_until:
        return
    now = utc_now()
    if row.locked_until > now:
        wait = int((row.locked_until - now).total_seconds())
        raise HTTPException(
            status_code=429,
            detail="Too many sign-in attempts. Try again later.",
            headers={"Retry-After": str(max(1, wait))},
        )
    # Lockout window expired: reset the counter.
    row.failed_count = 0
    row.locked_until = None
    row.updated_at = now
    db.commit()


def record_login_failure(db: Session, key: str, limit: int):
    now = utc_now()
    row = db.get(LoginAttempt, key)
    if not row:
        row = LoginAttempt(key=key, failed_count=0, updated_at=now)
        db.add(row)
    row.failed_count = (row.failed_count or 0) + 1
    row.updated_at = now
    if row.failed_count >= limit:
        row.locked_until = now + timedelta(seconds=LOGIN_LOCKOUT_SECONDS)
    return row.failed_count >= limit


def clear_login_failures(db: Session, keys: list[str]):
    if keys:
        db.execute(delete(LoginAttempt).where(LoginAttempt.key.in_(keys)))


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
        "photo_url": (
            f"/api/profile/photo?v={int(user.profile_photo_updated_at.timestamp())}"
            if user.profile_photo_path and user.profile_photo_updated_at
            else None
        ),
    }


def otp_digest(code: str) -> str:
    return hmac.new(SECRET_KEY.encode(), code.encode(), hashlib.sha256).hexdigest()


def license_number_digest(value: str) -> str:
    return hmac.new(LICENSE_HASH_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def india_local_datetime(value: datetime) -> datetime:
    if value.tzinfo:
        return value.astimezone(INDIA_TZ).replace(tzinfo=None)
    return value


def remove_private_upload(path: str | None):
    if not path:
        return
    storage_dir = Path(os.getenv("PRIVATE_UPLOAD_DIR", str(Path(__file__).parent.parent / "private_uploads"))).resolve()
    document = Path(path).resolve()
    if storage_dir in document.parents and document.is_file():
        document.unlink()


def send_otp(destination: str, code: str, channel: str):
    message = f"Your CommuteCircle verification code is {code}. It expires in 5 minutes."
    if channel == "sms":
        if os.getenv("APP_ENV", APP_ENV).lower() not in {"development", "test"}:
            raise HTTPException(status_code=503, detail="In-app OTP is available only in development")
        print(f"Development OTP: {code}")
        return "development"

    host = os.getenv("SMTP_HOST")
    sender = os.getenv("SMTP_FROM")
    if not host or not sender:
        if os.getenv("APP_ENV", APP_ENV).lower() in {"development", "test"}:
            print(f"Development OTP: {code}")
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
            OtpChallenge.created_at > utc_now() - timedelta(seconds=OTP_RESEND_COOLDOWN),
        ).order_by(OtpChallenge.created_at.desc())
    )
    if recent:
        raise HTTPException(status_code=429, detail="Please wait before requesting another code")
    previous_challenges = update(OtpChallenge).where(
        OtpChallenge.purpose == purpose,
        OtpChallenge.phone == phone if phone else OtpChallenge.email == email,
        OtpChallenge.consumed.is_(False),
    ).values(consumed=True)
    db.execute(previous_challenges)
    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge = OtpChallenge(
        purpose=purpose, phone=phone, email=email, user_id=user_id, name=name,
        password_hash=password_hash, code_hash=otp_digest(code),
        expires_at=utc_now() + timedelta(minutes=5),
    )
    db.add(challenge)
    db.flush()
    delivery = send_otp(destination, code, channel)
    response = {
        "challenge_id": challenge.id,
        "expires_in_seconds": 300,
        "resend_after_seconds": OTP_RESEND_COOLDOWN,
        "delivery": delivery,
    }
    if delivery == "development":
        response["dev_code"] = code
    return response


def checked_challenge(challenge_id: int, code: str, purpose: str, db: Session) -> OtpChallenge:
    challenge = db.get(OtpChallenge, challenge_id)
    if not challenge or challenge.purpose != purpose or challenge.consumed:
        raise HTTPException(status_code=400, detail="This verification code is no longer valid")
    if challenge.expires_at < utc_now():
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


def driver_ratings(db: Session, driver_ids: set[int]) -> dict[int, tuple[float, int]]:
    if not driver_ids:
        return {}
    rows = db.execute(
        select(RideReview.reviewee_id, func.avg(RideReview.rating), func.count(RideReview.id))
        .where(RideReview.reviewee_id.in_(driver_ids))
        .group_by(RideReview.reviewee_id)
    ).all()
    return {driver_id: (round(float(average), 2), int(total)) for driver_id, average, total in rows}


def reviewer_display_name(user: User | None) -> str:
    if not user:
        return "CommuteCircle member"
    parts = [part for part in user.name.split() if part]
    if not parts:
        return "CommuteCircle member"
    if len(parts) > 1:
        return f"{parts[0]} {parts[-1][0].upper()}."
    return parts[0]


def ride_payload(
    ride: Ride,
    db: Session,
    user: User | None = None,
    vehicle_type: str | None = None,
    ratings: dict[int, tuple[float, int]] | None = None,
) -> dict:
    if vehicle_type is None:
        vehicle = db.scalar(select(Vehicle).where(Vehicle.owner_id == ride.driver_id))
        vehicle_type = vehicle.vehicle_type if vehicle else None
    confirmed = sum(1 for b in ride.bookings if b.status == "accepted")
    can_see_pickup = bool(user) and (
        ride.driver_id == user.id
        or any(b.passenger_id == user.id and b.status == "accepted" for b in ride.bookings)
    )
    rating = (ratings or {}).get(ride.driver_id)
    return {
        "id": ride.id,
        "driver_id": ride.driver_id,
        "driver_name": ride.driver.name,
        "driver_rating": rating[0] if rating else None,
        "driver_review_count": rating[1] if rating else 0,
        "origin": ride.origin,
        "destination": ride.destination,
        "departure_time": ride.departure_time.replace(tzinfo=INDIA_TZ).isoformat(),
        "vehicle_type": vehicle_type,
        "total_seats": ride.total_seats,
        "available_seats": max(0, ride.available_seats),
        "status": ride.status,
        "price_type": ride.price_type or "free",
        "price_per_seat": ride.price_per_seat,
        "pickup_location": (
            ride.pickup_location or "Pickup details shared after acceptance"
            if can_see_pickup
            else "Approximate location until booking is confirmed"
        ),
        "confirmed_passengers": confirmed,
    }


def notify(db: Session, user_id: int, kind: str, title: str, body: str, booking_id: int | None = None):
    if user_id:
        db.add(Notification(user_id=user_id, kind=kind, title=title, body=body, booking_id=booking_id))


def notification_payload(row: Notification) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "title": row.title,
        "body": row.body,
        "booking_id": row.booking_id,
        "is_read": row.is_read,
        "created_at": row.created_at.replace(tzinfo=timezone.utc).isoformat(),
    }


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("Health check database failure")
        return JSONResponse(status_code=503, content={"status": "degraded", "database": "unavailable"})
    return {"status": "ok", "database": "ok"}


@app.get("/api/cancellation-policy")
def cancellation_policy():
    return {
        "free_cancellation_minutes": CANCEL_FREE_WINDOW_MINUTES,
        "summary": (
            "You can cancel a booking or ride before departure. "
            f"Cancel at least {CANCEL_FREE_WINDOW_MINUTES} minutes before departure to avoid a late cancellation."
        ),
        "rules": [
            "A pending request can be cancelled at any time.",
            "An accepted booking can be cancelled by the passenger or the driver.",
            f"A cancellation within {CANCEL_FREE_WINDOW_MINUTES} minutes of departure is recorded as late.",
            "If a driver cancels a ride, all active bookings for that ride are cancelled and commuters are notified.",
            "Repeated late cancellations may be reviewed by an administrator.",
            "Free rides have no charge. Paid rides are settled directly between the driver and passenger.",
        ],
    }


@app.post("/api/auth/register")
def register(data: RegisterRequest, response: Response, db: Session = Depends(get_db)):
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
        password_hash=hash_password(data.password), phone_verified=True,
    )
    try:
        db.add(user)
        db.flush()
        db.add(CommuterProfile(user_id=user.id, company=data.company))
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account already exists for this phone number or email") from error
    db.refresh(user)
    audit(db, "user.register", actor_id=user.id, target_type="user", target_id=user.id)
    token = create_token(user, db)
    set_session_cookie(response, token)
    return {"token_type": "bearer", "user": user_payload(user)}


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
def login(data: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    identifier = data.identifier.strip().lower()
    ip = client_ip(request) or "unknown"
    keys = [rate_limit_key("login", f"{identifier}|{ip}"), rate_limit_key("login-ip", ip)]
    for key, limit in ((keys[0], LOGIN_MAX_ATTEMPTS), (keys[1], LOGIN_IP_MAX_ATTEMPTS)):
        check_login_limit(db, key)
    user = db.scalar(select(User).where(User.email == identifier))
    if not user:
        phone_input = re.sub(r"[\s()-]", "", data.identifier.strip())
        if re.fullmatch(r"(?:\+91)?[6-9]\d{9}", phone_input):
            phone = normalize_indian_phone(phone_input)
            user = db.scalar(select(User).where(User.phone == phone))
    if not user or not verify_password(data.password, user.password_hash):
        for key, limit in ((keys[0], LOGIN_MAX_ATTEMPTS), (keys[1], LOGIN_IP_MAX_ATTEMPTS)):
            record_login_failure(db, key, limit)
        audit(
            db, "auth.login_failed", actor_id=user.id if user else None,
            detail={"identifier_hint": identifier[:3] + "***"}, request=request,
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Phone/email or password is incorrect")
    if user.phone and not user.phone_verified:
        raise HTTPException(status_code=403, detail="Verify your phone number before signing in")
    if password_needs_upgrade(user.password_hash):
        # Safe migration: replace the legacy PBKDF2 hash with Argon2id after a valid sign-in.
        user.password_hash = hash_password(data.password)
        audit(db, "auth.password_rehash", actor_id=user.id, target_type="user", target_id=user.id, request=request)
    clear_login_failures(db, keys)
    audit(db, "auth.login", actor_id=user.id, target_type="user", target_id=user.id, request=request)
    token = create_token(user, db)
    set_session_cookie(response, token)
    return {"token_type": "bearer", "user": user_payload(user)}


@app.post("/api/auth/logout")
def logout(
    request: Request,
    response: Response,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)] = None,
    db: Session = Depends(get_db),
):
    token = credentials.credentials if credentials else request.cookies.get(SESSION_COOKIE)
    if not credentials and not same_origin_request(request):
        raise HTTPException(status_code=403, detail="Request origin is not allowed")
    if token:
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            jti = str(payload.get("jti", ""))
        except (JWTError, KeyError, ValueError):
            jti = ""
        if jti:
            session_row = db.scalar(select(UserSession).where(UserSession.jti == jti))
            if session_row and session_row.revoked_at is None:
                session_row.revoked_at = utc_now()
                audit(db, "auth.logout", actor_id=session_row.user_id, target_type="session", target_id=session_row.id, request=request)
                db.commit()
    response.delete_cookie(
        key=SESSION_COOKIE,
        path="/api",
        secure=IS_SECURE_ENV,
        httponly=True,
        samesite="strict",
    )
    return {"status": "signed_out"}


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
    if challenge.created_at > utc_now() - timedelta(seconds=OTP_RESEND_COOLDOWN):
        raise HTTPException(status_code=429, detail="Please wait before requesting another code")
    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge.code_hash = otp_digest(code)
    challenge.created_at = utc_now()
    challenge.expires_at = utc_now() + timedelta(minutes=5)
    challenge.attempts = 0
    delivery = send_otp(challenge.phone, code, "sms")
    db.commit()
    response = {
        "challenge_id": challenge.id,
        "expires_in_seconds": 300,
        "resend_after_seconds": OTP_RESEND_COOLDOWN,
        "delivery": delivery,
    }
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


@app.get("/api/companies")
def companies():
    return [{"name": company["name"], "domains": company["domains"]} for company in COMPANIES]


@app.get("/api/vehicle-catalog")
def vehicle_catalog():
    return VEHICLE_BRANDS


@app.get("/api/profile")
def get_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    profile = db.scalar(select(CommuterProfile).where(CommuterProfile.user_id == user.id))
    vehicle = db.scalar(select(Vehicle).where(Vehicle.owner_id == user.id))
    verification = db.scalar(
        select(Verification).where(Verification.user_id == user.id).order_by(Verification.id.desc())
    )
    workplace = db.get(Workplace, profile.workplace_id) if profile and profile.workplace_id else None
    rating_summary = db.execute(
        select(func.avg(RideReview.rating), func.count(RideReview.id)).where(RideReview.reviewee_id == user.id)
    ).one()
    return {
        "user": user_payload(user),
        "verification_status": verification.status if verification else "not_submitted",
        "rating": {
            "average": round(float(rating_summary[0]), 2) if rating_summary[0] is not None else None,
            "count": int(rating_summary[1] or 0),
        },
        "profile": {
            "workplace_id": profile.workplace_id if profile else None,
            "workplace_name": (workplace.name if workplace else None) or (profile.custom_workplace if profile else None),
            "preferred_time": profile.preferred_time if profile else None,
            "phone": profile.phone if profile else None,
            "company": profile.company if profile else None,
        } if profile else None,
        "vehicle": {
            "id": vehicle.id,
            "make": vehicle.make,
            "model": vehicle.model,
            "color": vehicle.color,
            "license_expiry": vehicle.license_expiry,
            "registration_number": vehicle.registration_number,
            "license_number_set": bool(vehicle.license_number_hash),
            "vehicle_type": vehicle.vehicle_type,
            "capacity": vehicle.capacity,
            "license_status": vehicle.license_status,
            "license_file_name": vehicle.license_file_name,
        } if vehicle else None,
    }


@app.put("/api/profile")
def update_profile(data: ProfileRequest, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    profile = db.scalar(select(CommuterProfile).where(CommuterProfile.user_id == user.id))
    if not profile:
        profile = CommuterProfile(user_id=user.id)
        db.add(profile)
    if data.workplace_id is not None and db.get(Workplace, data.workplace_id) is None:
        raise HTTPException(status_code=422, detail="Choose a valid workplace")
    profile.workplace_id = data.workplace_id
    if data.workplace_name:
        matched_workplace = db.scalar(
            select(Workplace).where(func.lower(Workplace.name) == data.workplace_name.lower()).order_by(Workplace.id)
        )
        if matched_workplace:
            profile.workplace_id = matched_workplace.id
            profile.custom_workplace = None
        else:
            profile.workplace_id = None
            profile.custom_workplace = data.workplace_name
    else:
        profile.custom_workplace = None
    profile.preferred_time = data.preferred_time or None
    profile.phone = data.phone or None
    if "company" in data.model_fields_set:
        company_changed = profile.company != data.company
        profile.company = data.company
        if company_changed and user.is_verified:
            user.is_verified = False
            audit(db, "profile.company_changed_reset_verification", actor_id=user.id, target_type="user", target_id=user.id, request=request)
    audit(db, "profile.update", actor_id=user.id, target_type="user", target_id=user.id, request=request)
    db.commit()
    return {"status": "updated"}


@app.post("/api/profile/photo")
def upload_profile_photo(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    allowed = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    if file.content_type not in allowed:
        raise HTTPException(status_code=415, detail="Upload a JPG, PNG, or WebP photo")
    content = file.file.read(2 * 1024 * 1024 + 1)
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Profile photo must be 2 MB or smaller")
    extension = allowed[file.content_type]
    if len(content) < 12:
        raise HTTPException(status_code=415, detail="The uploaded photo is empty or damaged")
    if extension == ".jpg":
        valid_signature = content.startswith(b"\xff\xd8\xff") and content.endswith(b"\xff\xd9")
    elif extension == ".png":
        valid_signature = content.startswith(b"\x89PNG\r\n\x1a\n") and b"IHDR" in content[:32]
    else:
        valid_signature = content[:4] == b"RIFF" and content[8:12] == b"WEBP" and len(content) > 16
    if not valid_signature:
        raise HTTPException(status_code=415, detail="The uploaded photo does not match its file format")
    storage_dir = Path(os.getenv("PRIVATE_UPLOAD_DIR", str(Path(__file__).parent.parent / "private_uploads"))).resolve()
    storage_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"profile-{uuid.uuid4().hex}{extension}"
    destination = storage_dir / stored_name
    destination.write_bytes(content)
    previous_photo = user.profile_photo_path
    user.profile_photo_path = str(destination)
    user.profile_photo_updated_at = utc_now()
    audit(db, "profile.photo_upload", actor_id=user.id, target_type="user", target_id=user.id, request=request)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        remove_private_upload(str(destination))
        raise HTTPException(status_code=409, detail="Could not save your profile photo") from error
    if previous_photo != str(destination):
        remove_private_upload(previous_photo)
    return {"user": user_payload(user)}


@app.get("/api/profile/photo")
def get_profile_photo(user: User = Depends(current_user)):
    if not user.profile_photo_path:
        raise HTTPException(status_code=404, detail="Profile photo not found")
    document = Path(user.profile_photo_path).resolve()
    private_dir = Path(os.getenv("PRIVATE_UPLOAD_DIR", str(Path(__file__).parent.parent / "private_uploads"))).resolve()
    if private_dir not in document.parents or not document.is_file():
        raise HTTPException(status_code=404, detail="Profile photo not found")
    media_type = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}.get(document.suffix, "application/octet-stream")
    return FileResponse(
        document,
        media_type=media_type,
        headers={"Cache-Control": "private, no-store", "Content-Security-Policy": "default-src 'none'; sandbox"},
    )


@app.delete("/api/profile/photo")
def delete_profile_photo(user: User = Depends(current_user), db: Session = Depends(get_db)):
    previous_photo = user.profile_photo_path
    if not previous_photo:
        raise HTTPException(status_code=404, detail="Profile photo not found")
    user.profile_photo_path = None
    user.profile_photo_updated_at = None
    db.commit()
    remove_private_upload(previous_photo)
    return {"user": user_payload(user)}


@app.put("/api/profile/vehicle")
def update_vehicle(data: VehicleRequest, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not user.phone_verified:
        raise HTTPException(status_code=403, detail="Verify your phone number before registering a vehicle")
    capacities = {"two_wheeler": {2}, "four_wheeler": {4, 6, 7}}
    if data.vehicle_type not in capacities or data.capacity not in capacities[data.vehicle_type]:
        raise HTTPException(status_code=422, detail="Two-wheelers allow 2 seats; four-wheelers allow 4, 6, or 7 seats")
    vehicle = db.scalar(select(Vehicle).where(Vehicle.owner_id == user.id))
    if not data.license_number and not vehicle:
        raise HTTPException(status_code=422, detail="Enter your driving licence number to register as a driver")
    make = data.make or (vehicle.make if vehicle else None)
    color = data.color or (vehicle.color if vehicle else None)
    license_expiry = data.license_expiry or (vehicle.license_expiry if vehicle else None)
    if license_expiry and datetime.strptime(license_expiry, "%Y-%m-%d").date() < datetime.now(INDIA_TZ).date():
        raise HTTPException(status_code=422, detail="Driving licence expiry date must be in the future")
    license_hash = license_number_digest(data.license_number) if data.license_number else (
        vehicle.license_number_hash if vehicle else None
    )
    existing_vehicle = db.scalar(select(Vehicle).where(
        Vehicle.registration_number == data.registration_number,
        Vehicle.owner_id != user.id,
    ))
    if existing_vehicle:
        raise HTTPException(status_code=409, detail="This vehicle registration number is already registered")
    if license_hash:
        existing_license = db.scalar(select(Vehicle).where(
            Vehicle.license_number_hash == license_hash,
            Vehicle.owner_id != user.id,
        ))
        if existing_license:
            raise HTTPException(status_code=409, detail="This driving licence number is already registered")
    new_vehicle = vehicle is None
    if not vehicle:
        vehicle = Vehicle(owner_id=user.id)
        db.add(vehicle)
        previous_license_path = None
    elif (
        vehicle.make,
        vehicle.model,
        vehicle.registration_number,
        vehicle.license_number_hash,
        vehicle.license_expiry,
        vehicle.vehicle_type,
        vehicle.capacity,
    ) != (
        make,
        data.model,
        data.registration_number,
        license_hash,
        license_expiry,
        data.vehicle_type,
        data.capacity,
    ):
        previous_license_path = vehicle.license_path
        vehicle.license_path = None
        vehicle.license_file_name = None
        vehicle.license_document_sha256 = None
        vehicle.license_status = "not_submitted"
        vehicle.license_uploaded_at = None
        vehicle.license_reviewed_at = None
    else:
        previous_license_path = None
    vehicle.make = make
    vehicle.model = data.model
    vehicle.color = color
    vehicle.license_expiry = license_expiry
    vehicle.registration_number = data.registration_number
    vehicle.license_number_hash = license_hash
    vehicle.capacity = data.capacity
    vehicle.vehicle_type = data.vehicle_type
    if user.role == "commuter":
        user.role = "driver"
    if new_vehicle:
        notify(db, user.id, "driver", "Driver profile started", f"Your {make or 'vehicle'} {data.model} is saved. Upload your driving licence so an administrator can review it.")
    audit(db, "vehicle.save", actor_id=user.id, target_type="vehicle", target_id=vehicle.id, detail={"vehicle_type": data.vehicle_type}, request=request)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="This vehicle registration or driving licence is already registered") from error
    remove_private_upload(previous_license_path)
    return {
        "make": vehicle.make,
        "model": vehicle.model,
        "color": vehicle.color,
        "license_expiry": vehicle.license_expiry,
        "registration_number": vehicle.registration_number,
        "license_number_set": bool(vehicle.license_number_hash),
        "vehicle_type": vehicle.vehicle_type,
        "capacity": vehicle.capacity,
        "license_status": vehicle.license_status,
        "license_file_name": vehicle.license_file_name,
    }


@app.post("/api/profile/vehicle/license")
def upload_driver_license(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    vehicle = db.scalar(select(Vehicle).where(Vehicle.owner_id == user.id))
    if not vehicle:
        raise HTTPException(status_code=400, detail="Register your vehicle before uploading a driving licence")
    if not vehicle.license_number_hash:
        raise HTTPException(status_code=400, detail="Add your driving licence number before uploading the document")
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
    if len(content) < 12 or not content.startswith(signature):
        raise HTTPException(status_code=415, detail="The uploaded file does not match its declared format")
    if extension == ".pdf" and b"%%EOF" not in content[-2048:]:
        raise HTTPException(status_code=415, detail="The uploaded PDF is damaged or incomplete")
    if extension == ".jpg" and not content.endswith(b"\xff\xd9"):
        raise HTTPException(status_code=415, detail="The uploaded JPEG is damaged or incomplete")
    if extension == ".png" and b"IHDR" not in content[:32]:
        raise HTTPException(status_code=415, detail="The uploaded PNG is damaged or incomplete")
    document_hash = hashlib.sha256(content).hexdigest()
    duplicate_document = db.scalar(select(Vehicle).where(
        Vehicle.license_document_sha256 == document_hash,
        Vehicle.owner_id != user.id,
    ))
    if duplicate_document:
        raise HTTPException(status_code=409, detail="This driving licence document has already been submitted")
    storage_dir = Path(os.getenv("PRIVATE_UPLOAD_DIR", str(Path(__file__).parent.parent / "private_uploads"))).resolve()
    storage_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{extension}"
    destination = storage_dir / stored_name
    previous_license_path = vehicle.license_path
    destination.write_bytes(content)
    vehicle.license_path = str(destination)
    vehicle.license_file_name = f"driving-licence{extension}"
    vehicle.license_document_sha256 = document_hash
    vehicle.license_status = "pending"
    vehicle.license_uploaded_at = utc_now()
    vehicle.license_reviewed_at = None
    notify(db, user.id, "licence", "Driving licence submitted", "An administrator will review your licence. We will notify you when it is approved.")
    audit(db, "licence.upload", actor_id=user.id, target_type="vehicle", target_id=vehicle.id, request=request)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        remove_private_upload(str(destination))
        raise HTTPException(status_code=409, detail="This driving licence is already registered") from error
    if previous_license_path != str(destination):
        remove_private_upload(previous_license_path)
    return {"status": vehicle.license_status, "file_name": vehicle.license_file_name}


@app.get("/api/workplaces")
def workplaces(db: Session = Depends(get_db)):
    rows = db.scalars(select(Workplace).order_by(Workplace.location, Workplace.name)).all()
    unique = {}
    for row in rows:
        unique.setdefault(row.name.casefold(), row)
    return [{"id": row.id, "name": row.name, "location": row.location} for row in unique.values()]


@app.post("/api/verification")
def submit_verification(data: VerificationRequest, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    pending = db.scalar(select(Verification).where(Verification.user_id == user.id, Verification.status == "pending"))
    if pending:
        raise HTTPException(status_code=409, detail="A verification request is already pending")
    work_email = data.evidence.lower() if data.method == "workplace_email" and "@" in data.evidence else None
    verification = Verification(user_id=user.id, method=data.method, evidence=data.evidence, work_email=work_email)
    db.add(verification)
    db.flush()
    audit(db, "verification.submit", actor_id=user.id, target_type="verification", target_id=verification.id, request=request)
    db.commit()
    db.refresh(verification)
    return {"id": verification.id, "status": verification.status}


@app.post("/api/verification/email-otp")
def send_workplace_email_otp(data: WorkplaceEmailRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.is_verified:
        raise HTTPException(status_code=409, detail="Your workplace is already verified")
    pending = db.scalar(select(Verification).where(Verification.user_id == user.id, Verification.status == "pending"))
    if pending:
        raise HTTPException(status_code=409, detail="A verification request is already pending review")
    profile = db.scalar(select(CommuterProfile).where(CommuterProfile.user_id == user.id))
    company = profile.company if profile else None
    if not company:
        raise HTTPException(status_code=422, detail="Select your company in your profile before workplace verification")
    domains = company_domains(company)
    if not email_matches_company(data.work_email, company):
        if domains:
            raise HTTPException(
                status_code=422,
                detail=f"Use your {company} work email address (for example name@{domains[0]})",
            )
        raise HTTPException(status_code=422, detail="Use your work email address, not a personal email address")
    challenge = create_otp_challenge(
        db, purpose="workplace_email", channel="email", destination=data.work_email,
        email=data.work_email, user_id=user.id,
    )
    db.commit()
    return challenge


@app.post("/api/verification/email-verify")
def verify_workplace_email(data: WorkplaceEmailVerifyRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    challenge = checked_challenge(data.challenge_id, data.code, "workplace_email", db)
    if challenge.user_id != user.id:
        raise HTTPException(status_code=403, detail="This verification code belongs to another account")
    if user.is_verified:
        raise HTTPException(status_code=409, detail="Your workplace is already verified")
    pending = db.scalar(select(Verification).where(Verification.user_id == user.id, Verification.status == "pending"))
    if pending:
        raise HTTPException(status_code=409, detail="A verification request is already pending review")
    challenge.consumed = True
    profile = db.scalar(select(CommuterProfile).where(CommuterProfile.user_id == user.id))
    if is_listed_company(profile.company if profile else None):
        db.add(Verification(
            user_id=user.id, method="workplace_email", status="approved",
            evidence=challenge.email, work_email=challenge.email, reviewed_at=utc_now(),
        ))
        user.is_verified = True
        verification_status = "approved"
    else:
        # The company was entered by hand, so an administrator must review the work email.
        db.add(Verification(
            user_id=user.id, method="workplace_email", status="pending",
            evidence=challenge.email, work_email=challenge.email,
        ))
        verification_status = "pending"
    db.commit()
    return {"status": verification_status, "work_email": challenge.email, "user": user_payload(user)}


def admin_verification_payload(row: Verification, db: Session) -> dict:
    account = db.get(User, row.user_id)
    profile = db.scalar(select(CommuterProfile).where(CommuterProfile.user_id == row.user_id))
    return {
        "id": row.id,
        "user_id": row.user_id,
        "name": account.name if account else "Unknown user",
        "email": account.email if account else None,
        "phone": account.phone if account else None,
        "company": profile.company if profile else None,
        "method": row.method,
        "work_email": row.work_email,
        "evidence": row.evidence,
        "status": row.status,
    }


def admin_license_payload(row: Vehicle, db: Session) -> dict:
    account = db.get(User, row.owner_id)
    profile = db.scalar(select(CommuterProfile).where(CommuterProfile.user_id == row.owner_id))
    return {
        "id": row.id,
        "owner_id": row.owner_id,
        "owner_name": account.name if account else "Unknown driver",
        "owner_email": account.email if account else None,
        "owner_phone": account.phone if account else None,
        "company": profile.company if profile else None,
        "vehicle_type": row.vehicle_type,
        "make": row.make,
        "model": row.model,
        "color": row.color,
        "license_expiry": row.license_expiry,
        "registration_number": row.registration_number,
        "capacity": row.capacity,
        "file_name": row.license_file_name,
        "uploaded_at": row.license_uploaded_at.isoformat() if row.license_uploaded_at else None,
    }


def like_pattern(value: str) -> str:
    escaped = value.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@app.get("/api/admin/verifications")
def pending_verifications(
    q: str = Query("", max_length=120),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_admin(user)
    query = (
        select(Verification)
        .join(User, User.id == Verification.user_id)
        .outerjoin(CommuterProfile, CommuterProfile.user_id == Verification.user_id)
        .where(Verification.status == "pending")
    )
    if q.strip():
        pattern = like_pattern(q)
        query = query.where(or_(
            func.lower(User.name).like(pattern, escape="\\"),
            func.lower(User.email).like(pattern, escape="\\"),
            func.lower(func.coalesce(Verification.work_email, "")).like(pattern, escape="\\"),
            func.lower(func.coalesce(CommuterProfile.company, "")).like(pattern, escape="\\"),
        ))
    rows = db.scalars(query.order_by(Verification.id.desc()).limit(limit).offset(offset)).all()
    return [admin_verification_payload(row, db) for row in rows]


@app.get("/api/admin/licenses")
def pending_licenses(
    q: str = Query("", max_length=120),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_admin(user)
    query = (
        select(Vehicle)
        .join(User, User.id == Vehicle.owner_id)
        .outerjoin(CommuterProfile, CommuterProfile.user_id == Vehicle.owner_id)
        .where(Vehicle.license_status == "pending")
    )
    if q.strip():
        pattern = like_pattern(q)
        query = query.where(or_(
            func.lower(User.name).like(pattern, escape="\\"),
            func.lower(func.coalesce(Vehicle.registration_number, "")).like(pattern, escape="\\"),
            func.lower(func.coalesce(Vehicle.make, "")).like(pattern, escape="\\"),
            func.lower(func.coalesce(Vehicle.model, "")).like(pattern, escape="\\"),
            func.lower(func.coalesce(CommuterProfile.company, "")).like(pattern, escape="\\"),
        ))
    rows = db.scalars(query.order_by(Vehicle.id.desc()).limit(limit).offset(offset)).all()
    return [admin_license_payload(row, db) for row in rows]


@app.get("/api/admin/overview")
def admin_overview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_admin(user)
    pending_verification_rows = db.scalars(
        select(Verification).where(Verification.status == "pending").order_by(Verification.id.desc())
    ).all()
    pending_license_rows = db.scalars(
        select(Vehicle).where(Vehicle.license_status == "pending").order_by(Vehicle.id.desc())
    ).all()
    recent_users = db.scalars(select(User).order_by(User.id.desc()).limit(6)).all()
    recent_ids = [account.id for account in recent_users]
    profiles = {
        profile.user_id: profile.company
        for profile in db.scalars(select(CommuterProfile).where(CommuterProfile.user_id.in_(recent_ids)))
    } if recent_ids else {}
    verified_percent = 0
    total_users_count = db.scalar(select(func.count()).select_from(User)) or 0
    verified_users_count = db.scalar(select(func.count()).select_from(User).where(User.is_verified.is_(True))) or 0
    if total_users_count:
        verified_percent = round(verified_users_count * 100 / total_users_count)
    return {
        "stats": {
            "pending_verifications": len(pending_verification_rows),
            "pending_licenses": len(pending_license_rows),
            "pending_approvals": len(pending_verification_rows) + len(pending_license_rows),
            "verified_percent": verified_percent,
            "total_users": db.scalar(select(func.count()).select_from(User)) or 0,
            "verified_users": db.scalar(select(func.count()).select_from(User).where(User.is_verified.is_(True))) or 0,
            "total_drivers": db.scalar(select(func.count()).select_from(User).where(User.role == "driver")) or 0,
            "scheduled_rides": db.scalar(select(func.count()).select_from(Ride).where(Ride.status == "scheduled")) or 0,
            "total_bookings": db.scalar(select(func.count()).select_from(Booking)) or 0,
            "pending_bookings": db.scalar(select(func.count()).select_from(Booking).where(Booking.status == "requested")) or 0,
        },
        "pending_verifications": [admin_verification_payload(row, db) for row in pending_verification_rows],
        "pending_licenses": [admin_license_payload(row, db) for row in pending_license_rows],
        "recent_users": [{
            "id": account.id,
            "name": account.name,
            "role": account.role,
            "company": profiles.get(account.id),
            "is_verified": account.is_verified,
            "phone": account.phone,
        } for account in recent_users],
    }


@app.get("/api/admin/users")
def admin_users(
    q: str = Query("", max_length=120),
    role: str = Query("", max_length=30),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_admin(user)
    query = select(User)
    count_query = select(func.count()).select_from(User)
    conditions = []
    if q.strip():
        pattern = like_pattern(q)
        conditions.append(or_(
            func.lower(User.name).like(pattern, escape="\\"),
            func.lower(func.coalesce(User.email, "")).like(pattern, escape="\\"),
            func.lower(func.coalesce(User.phone, "")).like(pattern, escape="\\"),
        ))
    if role.strip() in {"commuter", "driver", "admin"}:
        conditions.append(User.role == role.strip())
    for condition in conditions:
        query = query.where(condition)
        count_query = count_query.where(condition)
    rows = db.scalars(query.order_by(User.id.desc()).limit(limit).offset(offset)).all()
    ids = [row.id for row in rows]
    profiles = {
        profile.user_id: profile.company
        for profile in db.scalars(select(CommuterProfile).where(CommuterProfile.user_id.in_(ids)))
    } if ids else {}
    return {
        "total": db.scalar(count_query) or 0,
        "items": [{
            "id": row.id,
            "name": row.name,
            "email": row.email,
            "phone": row.phone,
            "role": row.role,
            "company": profiles.get(row.id),
            "is_verified": row.is_verified,
            "status": row.status,
        } for row in rows],
    }


@app.get("/api/admin/audit-logs")
def admin_audit_logs(
    action: str = Query("", max_length=80),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_admin(user)
    query = select(AuditLog)
    count_query = select(func.count()).select_from(AuditLog)
    if action.strip():
        query = query.where(AuditLog.action.like(like_pattern(action), escape="\\"))
        count_query = count_query.where(AuditLog.action.like(like_pattern(action), escape="\\"))
    rows = db.scalars(query.order_by(AuditLog.id.desc()).limit(limit).offset(offset)).all()
    return {"total": db.scalar(count_query) or 0, "items": [audit_payload(row) for row in rows]}


@app.get("/api/admin/licenses/{vehicle_id}/document")
def view_license(vehicle_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_admin(user)
    audit(db, "admin.license_view", actor_id=user.id, target_type="vehicle", target_id=vehicle_id, request=request)
    db.commit()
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
        headers={"Cache-Control": "private, no-store", "Content-Security-Policy": "default-src 'none'; sandbox"},
    )


@app.post("/api/admin/licenses/{vehicle_id}/decision")
def license_decision(
    vehicle_id: int,
    approved: bool,
    request: Request,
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
    vehicle.license_reviewed_at = utc_now()
    notify(
        db, vehicle.owner_id, "licence",
        "Driving licence approved" if approved else "Driving licence needs attention",
        "Your driving licence is approved. You can publish rides now." if approved
        else "Your driving licence was rejected. Open Profile and upload a clear document to try again.",
    )
    audit(db, "admin.license_decision", actor_id=user.id, target_type="vehicle", target_id=vehicle.id, detail={"approved": approved}, request=request)
    db.commit()
    return {"vehicle_id": vehicle.id, "status": vehicle.license_status}


@app.post("/api/admin/verifications/{verification_id}/decision")
def verification_decision(verification_id: int, approved: bool, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_admin(user)
    row = db.get(Verification, verification_id)
    if not row:
        raise HTTPException(status_code=404, detail="Verification request not found")
    if row.status != "pending":
        raise HTTPException(status_code=409, detail="Verification request is no longer pending")
    row.status = "approved" if approved else "rejected"
    row.reviewed_at = utc_now()
    account = db.get(User, row.user_id)
    account.is_verified = approved
    notify(
        db, row.user_id, "verification",
        "Workplace verified" if approved else "Workplace verification rejected",
        "Your workplace is verified. You can book and offer rides now." if approved
        else "Your workplace verification was rejected. Check your company and work email in Profile.",
    )
    audit(db, "admin.verification_decision", actor_id=user.id, target_type="verification", target_id=row.id, detail={"approved": approved}, request=request)
    db.commit()
    return {"id": row.id, "status": row.status}


@app.post("/api/rides")
def create_ride(data: RideRequest, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if data.origin.casefold() == data.destination.casefold():
        raise HTTPException(status_code=422, detail="Choose different pickup and destination places")
    departure_time = india_local_datetime(data.departure_time)
    current_time = datetime.now(INDIA_TZ).replace(tzinfo=None)
    if departure_time <= current_time:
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
        if recurrence_end < departure_time.date():
            raise HTTPException(status_code=422, detail="Recurrence end date cannot be before the departure date")
        if recurrence_end > departure_time.date() + timedelta(days=180):
            raise HTTPException(status_code=422, detail="Recurrence end date must be within 180 days of the departure date")
        rule = RecurrenceRule(days=",".join(data.recurrence_days), end_date=data.recurrence_end)
        db.add(rule)
        db.flush()

    rides_created = []
    ride = Ride(
        driver_id=user.id, origin=data.origin, destination=data.destination,
        departure_time=departure_time, total_seats=data.seats,
        available_seats=data.seats, pickup_location=data.pickup_location,
        price_type=data.price_type, price_per_seat=data.price_per_seat,
        recurrence_rule_id=rule.id if rule else None,
    )
    db.add(ride)
    db.flush()
    rides_created.append(ride)
    if rule:
        rule.ride_id = ride.id
        end = recurrence_end
        day_names = set(data.recurrence_days)
        current = departure_time + timedelta(days=1)
        while current.date() <= end:
            if current.strftime("%A") in day_names:
                occurrence = Ride(
                    driver_id=user.id, origin=data.origin, destination=data.destination,
                    departure_time=current, total_seats=data.seats, available_seats=data.seats,
                    pickup_location=data.pickup_location, recurrence_rule_id=rule.id,
                    price_type=data.price_type, price_per_seat=data.price_per_seat,
                )
                db.add(occurrence)
                rides_created.append(occurrence)
            current += timedelta(days=1)
    schedule_note = f" · {len(rides_created)} rides in this schedule" if len(rides_created) > 1 else ""
    notify(
        db, user.id, "ride", "Ride published",
        f"{data.origin} → {data.destination} · {departure_time.strftime('%d %b, %I:%M %p')}{schedule_note}",
    )
    audit(db, "ride.publish", actor_id=user.id, target_type="ride", target_id=ride.id, detail={"count": len(rides_created)}, request=request)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Ride publish failed for driver %s", user.id)
        raise HTTPException(status_code=500, detail="Could not publish this ride. Please try again.")
    for item in rides_created:
        db.refresh(item)
    return [ride_payload(item, db, user, vehicle.vehicle_type) for item in rides_created]


def bearer_optional(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User | None:
    token = credentials.credentials if credentials else request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    try:
        return decode_user_token(token, db)
    except (HTTPException, JWTError, KeyError, ValueError):
        return None


@app.get("/api/auth/session")
def session(user: User | None = Depends(bearer_optional)):
    return {"user": user_payload(user) if user else None}


def parse_clock(value: str) -> tuple[int, int]:
    match = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", value.strip())
    if not match:
        raise HTTPException(status_code=400, detail="Invalid time. Use HH:MM")
    return int(match.group(1)), int(match.group(2))


@app.get("/api/rides")
def search_rides(
    origin: str = "",
    destination: str = "",
    departure_time: str = "",
    date: str = "",
    time_from: str = "",
    time_to: str = "",
    max_price: int | None = Query(None, ge=0, le=5000),
    min_seats: int | None = Query(None, ge=1, le=8),
    vehicle_type: str = "",
    price_type: str = "",
    sort: str = "time",
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User | None = Depends(bearer_optional),
    db: Session = Depends(get_db),
):
    now_ist = datetime.now(INDIA_TZ).replace(tzinfo=None)
    price_expr = case((Ride.price_type == "paid", func.coalesce(Ride.price_per_seat, 0)), else_=0)
    query = select(Ride).options(
        selectinload(Ride.driver),
        selectinload(Ride.bookings),
    ).where(Ride.status == "scheduled", Ride.available_seats > 0, Ride.departure_time > now_ist)
    if origin:
        escaped_origin = origin.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.where(Ride.origin.ilike(f"%{escaped_origin}%", escape="\\"))
    if destination:
        escaped_destination = destination.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.where(Ride.destination.ilike(f"%{escaped_destination}%", escape="\\"))
    if departure_time:
        try:
            target = india_local_datetime(datetime.fromisoformat(departure_time))
        except ValueError as error:
            raise HTTPException(status_code=400, detail="Invalid departure_time") from error
        query = query.where(
            Ride.departure_time >= target - timedelta(minutes=30),
            Ride.departure_time <= target + timedelta(minutes=30),
        )
    if date.strip():
        try:
            target_date = datetime.strptime(date.strip(), "%Y-%m-%d").date()
        except ValueError as error:
            raise HTTPException(status_code=400, detail="Invalid date. Use YYYY-MM-DD") from error
        lower = datetime(target_date.year, target_date.month, target_date.day)
        if time_from.strip():
            hour, minute = parse_clock(time_from)
            lower = lower + timedelta(hours=hour, minutes=minute)
            query = query.where(Ride.departure_time >= lower)
        upper = lower + timedelta(days=1)
        if time_from.strip():
            hour, minute = parse_clock(time_to) if time_to.strip() else (23, 59)
            upper = datetime(target_date.year, target_date.month, target_date.day) + timedelta(hours=hour, minutes=minute, seconds=59)
        elif time_to.strip():
            hour, minute = parse_clock(time_to)
            upper = datetime(target_date.year, target_date.month, target_date.day) + timedelta(hours=hour, minutes=minute, seconds=59)
        query = query.where(Ride.departure_time <= upper)
    if max_price is not None:
        query = query.where(price_expr <= max_price)
    if min_seats is not None:
        query = query.where(Ride.available_seats >= min_seats)
    if vehicle_type in {"two_wheeler", "four_wheeler"}:
        query = query.where(Ride.driver_id.in_(select(Vehicle.owner_id).where(Vehicle.vehicle_type == vehicle_type)))
    if price_type == "free":
        query = query.where(or_(Ride.price_type == "free", Ride.price_type.is_(None)))
    elif price_type == "paid":
        query = query.where(Ride.price_type == "paid")
    if sort == "price":
        order = (price_expr.asc(), Ride.departure_time.asc())
    elif sort == "seats":
        order = (Ride.available_seats.desc(), Ride.departure_time.asc())
    else:
        order = (Ride.departure_time.asc(),)
    rides = db.scalars(query.order_by(*order).offset(offset).limit(limit)).all()
    vehicle_types = {
        vehicle.owner_id: vehicle.vehicle_type
        for vehicle in db.scalars(select(Vehicle).where(Vehicle.owner_id.in_({ride.driver_id for ride in rides})))
    } if rides else {}
    ratings = driver_ratings(db, {ride.driver_id for ride in rides})
    return [ride_payload(ride, db, user, vehicle_types.get(ride.driver_id), ratings) for ride in rides]


@app.get("/api/rides/{ride_id}")
def ride_detail(ride_id: int, user: User | None = Depends(bearer_optional), db: Session = Depends(get_db)):
    ride = db.get(Ride, ride_id)
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")
    vehicle = db.scalar(select(Vehicle).where(Vehicle.owner_id == ride.driver_id))
    ratings = driver_ratings(db, {ride.driver_id})
    return ride_payload(ride, db, user, vehicle.vehicle_type if vehicle else None, ratings)


@app.post("/api/rides/{ride_id}/book")
def request_booking(ride_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_verified(user)
    ride = db.scalar(select(Ride).where(Ride.id == ride_id).with_for_update())
    if not ride or ride.status != "scheduled":
        raise HTTPException(status_code=404, detail="Ride is not available")
    if ride.departure_time <= datetime.now(INDIA_TZ).replace(tzinfo=None):
        raise HTTPException(status_code=409, detail="This ride has already departed")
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
    try:
        db.add(booking)
        db.flush()
        driver = db.get(User, ride.driver_id)
        notify(
            db, user.id, "booking", "Booking request sent",
            f"Your request for {ride.origin} → {ride.destination} is with {driver.name if driver else 'the driver'}. "
            "We will notify you when the driver responds.", booking.id,
        )
        notify(
            db, ride.driver_id, "request", "New ride request",
            f"{user.name} requested a seat on {ride.origin} → {ride.destination} · "
            f"{ride.departure_time.strftime('%d %b, %I:%M %p')}. Review it in My rides.", booking.id,
        )
        audit(db, "booking.request", actor_id=user.id, target_type="booking", target_id=booking.id, detail={"ride_id": ride.id}, request=request)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="You already have an active booking for this ride") from error
    db.refresh(booking)
    return {"id": booking.id, "status": booking.status}


@app.post("/api/bookings/{booking_id}/decision")
def booking_decision(booking_id: int, accepted: bool, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    ride = db.scalar(select(Ride).where(Ride.id == booking.ride_id).with_for_update())
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")
    if ride.driver_id != user.id:
        raise HTTPException(status_code=403, detail="Only the assigned driver can manage this booking")
    db.refresh(booking)
    if booking.status != "requested":
        raise HTTPException(status_code=409, detail="Booking is no longer pending")
    if ride.status != "scheduled":
        raise HTTPException(status_code=409, detail="This ride is no longer available")
    if accepted:
        reserved_seat = db.execute(
            update(Ride)
            .where(
                Ride.id == ride.id,
                Ride.status == "scheduled",
                Ride.available_seats > 0,
            )
            .values(available_seats=Ride.available_seats - 1)
        )
        if reserved_seat.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=409, detail="This ride is full")
        accepted_booking = db.execute(
            update(Booking)
            .where(Booking.id == booking.id, Booking.status == "requested")
            .values(status="accepted")
        )
        if accepted_booking.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=409, detail="Booking is no longer pending")
        booking_status = "accepted"
    else:
        rejected_booking = db.execute(
            update(Booking)
            .where(Booking.id == booking.id, Booking.status == "requested")
            .values(status="rejected")
        )
        if rejected_booking.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=409, detail="Booking is no longer pending")
        booking_status = "rejected"
    driver = db.get(User, ride.driver_id)
    if accepted:
        pickup = ride.pickup_location or "Agree on a pickup point in chat"
        notify(
            db, booking.passenger_id, "accepted", "Ride accepted",
            f"{driver.name if driver else 'Your driver'} accepted your request for {ride.origin} → {ride.destination}. "
            f"Pickup: {pickup}. Phone numbers are now shared.", booking.id,
        )
    else:
        notify(
            db, booking.passenger_id, "rejected", "Booking declined",
            f"Your request for {ride.origin} → {ride.destination} was not accepted. Search for another ride.",
            booking.id,
        )
    audit(db, "booking.decision", actor_id=user.id, target_type="booking", target_id=booking.id, detail={"accepted": accepted}, request=request)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Booking decision failed for booking %s", booking_id)
        raise HTTPException(status_code=500, detail="Could not update this booking. Please try again.")
    return {"id": booking.id, "status": booking_status}


@app.post("/api/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    ride = db.scalar(select(Ride).where(Ride.id == booking.ride_id).with_for_update())
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")
    if user.id not in (booking.passenger_id, ride.driver_id):
        raise HTTPException(status_code=403, detail="You cannot cancel this booking")
    db.refresh(booking)
    if booking.status not in ("requested", "accepted"):
        raise HTTPException(status_code=409, detail="Booking cannot be cancelled")
    previous_status = booking.status
    cancelled = db.execute(
        update(Booking)
        .where(Booking.id == booking.id, Booking.status == previous_status)
        .values(status="cancelled", cancelled_at=utc_now(), cancelled_by_id=user.id)
    )
    if cancelled.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Booking cannot be cancelled")
    if previous_status == "accepted":
        db.execute(
            update(Ride)
            .where(Ride.id == ride.id, Ride.available_seats < Ride.total_seats)
            .values(available_seats=Ride.available_seats + 1)
        )
    now_ist = datetime.now(INDIA_TZ).replace(tzinfo=None)
    minutes_to_departure = (ride.departure_time - now_ist).total_seconds() / 60
    late_cancellation = 0 <= minutes_to_departure < CANCEL_FREE_WINDOW_MINUTES
    other_id = ride.driver_id if user.id == booking.passenger_id else booking.passenger_id
    late_note = " This was a late cancellation." if late_cancellation else ""
    notify(
        db, other_id, "cancelled", "Booking cancelled",
        f"{user.name} cancelled the booking for {ride.origin} → {ride.destination}.{late_note}", booking.id,
    )
    audit(
        db, "booking.cancel", actor_id=user.id, target_type="booking", target_id=booking.id,
        detail={"late_cancellation": late_cancellation}, request=request,
    )
    db.commit()
    return {"id": booking.id, "status": "cancelled", "late_cancellation": late_cancellation}


@app.post("/api/rides/{ride_id}/cancel")
def cancel_ride(ride_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ride = db.scalar(select(Ride).where(Ride.id == ride_id).with_for_update())
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")
    if ride.driver_id != user.id:
        raise HTTPException(status_code=403, detail="Only the assigned driver can cancel this ride")
    if ride.status != "scheduled":
        raise HTTPException(status_code=409, detail="Ride cannot be cancelled")
    active_bookings = db.scalars(
        select(Booking).where(Booking.ride_id == ride.id, Booking.status.in_(["requested", "accepted"]))
    ).all()
    ride.status = "cancelled"
    db.execute(
        update(Booking)
        .where(Booking.ride_id == ride.id, Booking.status.in_(["requested", "accepted"]))
        .values(status="cancelled")
    )
    for item in active_bookings:
        notify(
            db, item.passenger_id, "cancelled", "Ride cancelled",
            f"{user.name} cancelled the ride {ride.origin} → {ride.destination} on "
            f"{ride.departure_time.strftime('%d %b, %I:%M %p')}.", item.id,
        )
    audit(db, "ride.cancel", actor_id=user.id, target_type="ride", target_id=ride.id, detail={"bookings": len(active_bookings)}, request=request)
    db.commit()
    return {"id": ride.id, "status": ride.status}


def chat_context(booking: Booking, user: User, db: Session) -> Ride:
    ride = db.get(Ride, booking.ride_id)
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")
    if user.id not in (booking.passenger_id, ride.driver_id):
        raise HTTPException(status_code=403, detail="Only the driver and passenger can use this chat")
    return ride


def message_payload(message: ChatMessage, viewer_id: int) -> dict:
    return {
        "id": message.id,
        "sender_id": message.sender_id,
        "body": message.body,
        "created_at": message.created_at.replace(tzinfo=timezone.utc).isoformat(),
        "mine": message.sender_id == viewer_id,
    }


@app.get("/api/bookings/{booking_id}/messages")
def booking_messages(
    booking_id: int,
    after_id: int | None = Query(None, ge=0),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    ride = chat_context(booking, user, db)
    other_id = ride.driver_id if booking.passenger_id == user.id else booking.passenger_id
    other = db.get(User, other_id)
    base = select(ChatMessage).where(ChatMessage.booking_id == booking.id)
    total = db.scalar(
        select(func.count()).select_from(ChatMessage).where(ChatMessage.booking_id == booking.id)
    ) or 0
    if after_id is not None:
        # Incremental poll: only messages newer than the last known message.
        rows = db.scalars(base.where(ChatMessage.id > after_id).order_by(ChatMessage.id).limit(limit + 1)).all()
        has_more = len(rows) > limit
        messages = rows[:limit]
    else:
        # Newest page of history, returned in chronological order.
        rows = db.scalars(base.order_by(ChatMessage.id.desc()).offset(offset).limit(limit + 1)).all()
        has_more = len(rows) > limit
        messages = list(reversed(rows[:limit]))
    return {
        "booking_id": booking.id,
        "status": booking.status,
        "other_name": other.name if other else "CommuteCircle user",
        "other_phone": other.phone if other and booking.status == "accepted" else None,
        "ride": {
            "origin": ride.origin,
            "destination": ride.destination,
            "departure_time": ride.departure_time.replace(tzinfo=INDIA_TZ).isoformat(),
            "price_type": ride.price_type or "free",
            "price_per_seat": ride.price_per_seat,
        },
        "total": total,
        "has_more": has_more,
        "messages": [message_payload(message, user.id) for message in messages],
    }


@app.post("/api/bookings/{booking_id}/messages")
def send_booking_message(
    booking_id: int,
    data: ChatMessageRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    ride = chat_context(booking, user, db)
    if booking.status not in ("requested", "accepted"):
        raise HTTPException(status_code=409, detail="This chat is closed because the booking was cancelled or rejected")
    message = ChatMessage(booking_id=booking.id, sender_id=user.id, body=data.body)
    db.add(message)
    db.flush()
    other_id = ride.driver_id if booking.passenger_id == user.id else booking.passenger_id
    notify(db, other_id, "message", f"New message from {user.name}", data.body[:160], booking.id)
    db.commit()
    db.refresh(message)
    return message_payload(message, user.id)


@app.get("/api/notifications")
def notifications(
    limit: int = Query(30, ge=1, le=50),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    total = db.scalar(
        select(func.count()).select_from(Notification).where(Notification.user_id == user.id)
    ) or 0
    unread = db.scalar(
        select(func.count()).select_from(Notification).where(
            Notification.user_id == user.id, Notification.is_read.is_(False)
        )
    ) or 0
    return {"unread_count": unread, "total": total, "items": [notification_payload(row) for row in rows]}


@app.post("/api/notifications/{notification_id}/read")
def read_notification(notification_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(Notification).where(
        Notification.id == notification_id, Notification.user_id == user.id
    ))
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found")
    row.is_read = True
    db.commit()
    return {"id": row.id, "is_read": True}


@app.post("/api/notifications/read-all")
def read_all_notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    db.commit()
    return {"status": "read"}


@app.get("/api/dashboard")
def dashboard(
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    offered_query = select(Ride).where(Ride.driver_id == user.id)
    offered = db.scalars(
        offered_query
        .options(selectinload(Ride.driver), selectinload(Ride.bookings))
        .order_by(Ride.departure_time.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    offered_total = db.scalar(select(func.count()).select_from(Ride).where(Ride.driver_id == user.id)) or 0
    # Use every offered ride id (not only the current page) to find incoming bookings.
    offered_ids = db.scalars(select(Ride.id).where(Ride.driver_id == user.id)).all()
    bookings_with_ride = (
        selectinload(Booking.ride).selectinload(Ride.driver),
        selectinload(Booking.ride).selectinload(Ride.bookings),
    )
    passenger_bookings = db.scalars(
        select(Booking)
        .where(Booking.passenger_id == user.id)
        .options(*bookings_with_ride)
        .order_by(Booking.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    passenger_total = db.scalar(
        select(func.count()).select_from(Booking).where(Booking.passenger_id == user.id)
    ) or 0
    incoming_query = select(Booking).where(Booking.ride_id.in_(offered_ids))
    incoming = db.scalars(
        incoming_query
        .options(selectinload(Booking.passenger), *bookings_with_ride)
        .order_by(Booking.id.desc())
        .limit(limit)
        .offset(offset)
    ).all() if offered_ids else []
    incoming_total = (
        db.scalar(select(func.count()).select_from(Booking).where(Booking.ride_id.in_(offered_ids))) or 0
        if offered_ids else 0
    )
    rated_driver_ids = {
        item.ride.driver_id for item in passenger_bookings
        if item.ride is not None and item.ride.driver is not None
    }
    ratings = driver_ratings(db, rated_driver_ids)
    reviewed_ids = set(db.scalars(
        select(RideReview.booking_id).where(RideReview.reviewer_id == user.id)
    ).all())
    return {
        "totals": {
            "offered_rides": offered_total,
            "bookings": passenger_total,
            "incoming_bookings": incoming_total,
        },
        "offered_rides": [ride_payload(ride, db, user) for ride in offered],
        "bookings": [{
            "id": item.id,
            "status": item.status,
            "driver_phone": item.ride.driver.phone if item.status == "accepted" and item.ride.driver else None,
            "ride": ride_payload(item.ride, db, user, None, ratings),
            "reviewed": item.id in reviewed_ids,
        } for item in passenger_bookings if item.ride is not None],
        "incoming_bookings": [{
            "id": item.id,
            "status": item.status,
            "passenger_id": item.passenger_id,
            "passenger_name": item.passenger.name,
            "passenger_phone": item.passenger.phone if item.status == "accepted" else None,
            "ride": ride_payload(item.ride, db, user),
            "reviewed": item.id in reviewed_ids,
        } for item in incoming if item.ride is not None],
        "reviewed_booking_ids": sorted(reviewed_ids),
        "cancellation_policy": {
            "free_cancellation_minutes": CANCEL_FREE_WINDOW_MINUTES,
        },
    }


@app.get("/api/users/{user_id}/reviews")
def user_reviews(
    user_id: int,
    limit: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target or target.status != "active":
        raise HTTPException(status_code=404, detail="User not found")
    summary = db.execute(
        select(func.avg(RideReview.rating), func.count(RideReview.id)).where(RideReview.reviewee_id == user_id)
    ).one()
    rows = db.scalars(
        select(RideReview).where(RideReview.reviewee_id == user_id)
        .order_by(RideReview.id.desc()).limit(limit).offset(offset)
    ).all()
    reviewers = {
        account.id: account
        for account in db.scalars(select(User).where(User.id.in_({row.reviewer_id for row in rows})))
    } if rows else {}
    return {
        "user_id": user_id,
        "average_rating": round(float(summary[0]), 2) if summary[0] is not None else None,
        "review_count": int(summary[1] or 0),
        "items": [{
            "id": row.id,
            "rating": row.rating,
            "comment": row.comment,
            "reviewer_name": reviewer_display_name(reviewers.get(row.reviewer_id)),
            "created_at": row.created_at.replace(tzinfo=timezone.utc).isoformat(),
        } for row in rows],
    }


@app.post("/api/bookings/{booking_id}/review")
def review_booking(
    booking_id: int,
    data: ReviewRequest,
    request: Request,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    ride = db.get(Ride, booking.ride_id)
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")
    if user.id not in (booking.passenger_id, ride.driver_id):
        raise HTTPException(status_code=403, detail="Only the driver and passenger can review this ride")
    if booking.status != "accepted":
        raise HTTPException(status_code=409, detail="You can review a ride only after the booking is accepted")
    if ride.status == "cancelled":
        raise HTTPException(status_code=409, detail="This ride was cancelled")
    if ride.departure_time > datetime.now(INDIA_TZ).replace(tzinfo=None):
        raise HTTPException(status_code=409, detail="You can review the ride after it has departed")
    existing = db.scalar(select(RideReview).where(
        RideReview.booking_id == booking.id, RideReview.reviewer_id == user.id
    ))
    if existing:
        raise HTTPException(status_code=409, detail="You have already reviewed this ride")
    reviewee_id = ride.driver_id if user.id == booking.passenger_id else booking.passenger_id
    review = RideReview(
        booking_id=booking.id, ride_id=ride.id, reviewer_id=user.id,
        reviewee_id=reviewee_id, rating=data.rating, comment=data.comment,
    )
    db.add(review)
    comment_note = f" “{data.comment[:120]}”" if data.comment else ""
    notify(
        db, reviewee_id, "review", f"{user.name} reviewed your ride",
        f"{data.rating}/5 stars for {ride.origin} → {ride.destination}.{comment_note}", booking.id,
    )
    audit(
        db, "review.create", actor_id=user.id, target_type="booking", target_id=booking.id,
        detail={"rating": data.rating}, request=request,
    )
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="You have already reviewed this ride") from error
    db.refresh(review)
    return {
        "id": review.id,
        "booking_id": review.booking_id,
        "rating": review.rating,
        "comment": review.comment,
        "created_at": review.created_at.replace(tzinfo=timezone.utc).isoformat(),
    }


def saved_search_payload(row: SavedSearch) -> dict:
    return {
        "id": row.id,
        "origin": row.origin,
        "destination": row.destination,
        "departure_time": row.departure_time,
        "max_price": row.max_price,
        "min_seats": row.min_seats,
        "created_at": row.created_at.replace(tzinfo=timezone.utc).isoformat(),
    }


@app.get("/api/saved-searches")
def list_saved_searches(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(SavedSearch).where(SavedSearch.user_id == user.id)
        .order_by(SavedSearch.created_at.desc(), SavedSearch.id.desc())
    ).all()
    return [saved_search_payload(row) for row in rows]


@app.post("/api/saved-searches", status_code=201)
def create_saved_search(data: SavedSearchRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    count = db.scalar(select(func.count()).select_from(SavedSearch).where(SavedSearch.user_id == user.id)) or 0
    if count >= 10:
        raise HTTPException(status_code=409, detail="You can save up to 10 searches. Delete one first.")
    duplicate = db.scalar(select(SavedSearch).where(
        SavedSearch.user_id == user.id,
        SavedSearch.origin == data.origin,
        SavedSearch.destination == data.destination,
        SavedSearch.departure_time == data.departure_time,
        SavedSearch.max_price == data.max_price,
        SavedSearch.min_seats == data.min_seats,
    ))
    if duplicate:
        raise HTTPException(status_code=409, detail="You already saved this search")
    row = SavedSearch(
        user_id=user.id, origin=data.origin, destination=data.destination,
        departure_time=data.departure_time, max_price=data.max_price, min_seats=data.min_seats,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return saved_search_payload(row)


@app.delete("/api/saved-searches/{search_id}")
def delete_saved_search(search_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(SavedSearch, search_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Saved search not found")
    db.delete(row)
    db.commit()
    return {"status": "deleted"}


def favourite_route_payload(row: FavouriteRoute) -> dict:
    return {
        "id": row.id,
        "origin": row.origin,
        "destination": row.destination,
        "created_at": row.created_at.replace(tzinfo=timezone.utc).isoformat(),
    }


@app.get("/api/favourite-routes")
def list_favourite_routes(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(FavouriteRoute).where(FavouriteRoute.user_id == user.id)
        .order_by(FavouriteRoute.created_at.desc(), FavouriteRoute.id.desc())
    ).all()
    return [favourite_route_payload(row) for row in rows]


@app.post("/api/favourite-routes", status_code=201)
def create_favourite_route(data: FavouriteRouteRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    count = db.scalar(select(func.count()).select_from(FavouriteRoute).where(FavouriteRoute.user_id == user.id)) or 0
    if count >= 20:
        raise HTTPException(status_code=409, detail="You can save up to 20 favourite routes. Delete one first.")
    duplicate = db.scalar(select(FavouriteRoute).where(
        FavouriteRoute.user_id == user.id,
        func.lower(FavouriteRoute.origin) == data.origin.lower(),
        func.lower(FavouriteRoute.destination) == data.destination.lower(),
    ))
    if duplicate:
        raise HTTPException(status_code=409, detail="This route is already in your favourites")
    row = FavouriteRoute(user_id=user.id, origin=data.origin, destination=data.destination)
    db.add(row)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="This route is already in your favourites") from error
    db.refresh(row)
    return favourite_route_payload(row)


@app.delete("/api/favourite-routes/{route_id}")
def delete_favourite_route(route_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(FavouriteRoute, route_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Favourite route not found")
    db.delete(row)
    db.commit()
    return {"status": "deleted"}


@app.post("/api/sos")
def raise_sos(
    data: SosRequest,
    request: Request,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    ride_id = data.ride_id
    other_id: int | None = None
    if data.booking_id is not None:
        booking = db.get(Booking, data.booking_id)
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found")
        booking_ride = db.get(Ride, booking.ride_id)
        if not booking_ride:
            raise HTTPException(status_code=404, detail="Ride not found")
        if user.id not in (booking.passenger_id, booking_ride.driver_id):
            raise HTTPException(status_code=403, detail="You can raise an alert only for your own ride")
        ride_id = booking_ride.id
        other_id = booking_ride.driver_id if user.id == booking.passenger_id else booking.passenger_id
    elif ride_id is not None:
        ride = db.get(Ride, ride_id)
        if not ride:
            raise HTTPException(status_code=404, detail="Ride not found")
        if ride.driver_id != user.id:
            raise HTTPException(status_code=403, detail="You can raise an alert only for your own ride")
    event = EmergencyEvent(
        user_id=user.id, ride_id=ride_id, booking_id=data.booking_id, message=data.message,
        latitude=data.latitude, longitude=data.longitude,
    )
    db.add(event)
    db.flush()
    if other_id:
        notify(
            db, other_id, "safety", f"Safety alert from {user.name}",
            f"{user.name} raised a safety alert for your ride. Contact them now. If there is danger, call 112.",
            data.booking_id,
        )
    audit(
        db, "sos.alert", actor_id=user.id, target_type="emergency_event", target_id=event.id,
        detail={
            "booking_id": data.booking_id,
            "ride_id": ride_id,
            "has_location": data.latitude is not None and data.longitude is not None,
        },
        request=request,
    )
    db.commit()
    db.refresh(event)
    return {
        "id": event.id,
        "status": "recorded",
        "created_at": event.created_at.replace(tzinfo=timezone.utc).isoformat(),
        "helplines": SAFETY_HELPLINES,
        "guidance": SAFETY_GUIDANCE,
    }


@app.get("/api/admin/analytics")
def admin_analytics(
    days: int = Query(14, ge=7, le=30),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    require_admin(user)
    now_ist = datetime.now(INDIA_TZ).replace(tzinfo=None)
    start_day = (now_ist - timedelta(days=days - 1)).date()
    window_start = datetime(start_day.year, start_day.month, start_day.day)
    week_ago = now_ist - timedelta(days=7)

    def count(model, *conditions) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0

    daily: dict[str, dict[str, int]] = {
        (start_day + timedelta(days=index)).isoformat(): {"new_users": 0, "rides": 0, "bookings": 0}
        for index in range(days)
    }
    for timestamp in db.scalars(
        select(User.created_at).where(User.created_at.is_not(None), User.created_at >= window_start)
    ):
        bucket = daily.get((timestamp + timedelta(hours=5, minutes=30)).date().isoformat())
        if bucket is not None:
            bucket["new_users"] += 1
    for timestamp in db.scalars(
        select(Ride.created_at).where(Ride.created_at.is_not(None), Ride.created_at >= window_start)
    ):
        bucket = daily.get((timestamp + timedelta(hours=5, minutes=30)).date().isoformat())
        if bucket is not None:
            bucket["rides"] += 1
    for timestamp in db.scalars(
        select(Booking.created_at).where(Booking.created_at >= window_start)
    ):
        bucket = daily.get((timestamp + timedelta(hours=5, minutes=30)).date().isoformat())
        if bucket is not None:
            bucket["bookings"] += 1

    booking_status = {
        status_name: total
        for status_name, total in db.execute(
            select(Booking.status, func.count(Booking.id)).group_by(Booking.status)
        ).all()
    }
    booking_counts: dict[tuple[str, str], int] = {}
    for origin, destination, total in db.execute(
        select(Ride.origin, Ride.destination, func.count(Booking.id))
        .join(Booking, Booking.ride_id == Ride.id)
        .group_by(Ride.origin, Ride.destination)
    ).all():
        booking_counts[(origin, destination)] = int(total)
    top_routes = [{
        "origin": origin,
        "destination": destination,
        "rides": int(total),
        "bookings": booking_counts.get((origin, destination), 0),
    } for origin, destination, total in db.execute(
        select(Ride.origin, Ride.destination, func.count(Ride.id))
        .group_by(Ride.origin, Ride.destination)
        .order_by(func.count(Ride.id).desc())
        .limit(5)
    ).all()]

    rating_summary = db.execute(
        select(func.avg(RideReview.rating), func.count(RideReview.id))
    ).one()
    recent_sos_rows = db.scalars(select(EmergencyEvent).order_by(EmergencyEvent.id.desc()).limit(10)).all()
    sos_users = {
        account.id: account
        for account in db.scalars(select(User).where(User.id.in_({row.user_id for row in recent_sos_rows})))
    } if recent_sos_rows else {}

    return {
        "days": days,
        "totals": {
            "users": count(User),
            "new_users_7d": count(User, User.created_at.is_not(None), User.created_at >= week_ago),
            "verified_users": count(User, User.is_verified.is_(True)),
            "drivers": count(User, User.role == "driver"),
            "rides": count(Ride),
            "scheduled_rides": count(Ride, Ride.status == "scheduled"),
            "completed_rides": count(Ride, Ride.status == "scheduled", Ride.departure_time < now_ist),
            "cancelled_rides": count(Ride, Ride.status == "cancelled"),
            "bookings": count(Booking),
            "accepted_bookings": count(Booking, Booking.status == "accepted"),
            "cancelled_bookings": count(Booking, Booking.status == "cancelled"),
            "pending_bookings": count(Booking, Booking.status == "requested"),
            "reviews": int(rating_summary[1] or 0),
            "average_rating": round(float(rating_summary[0]), 2) if rating_summary[0] is not None else None,
            "sos_events": count(EmergencyEvent),
            "sos_events_7d": count(EmergencyEvent, EmergencyEvent.created_at >= week_ago),
        },
        "daily": [{"date": key, **values} for key, values in daily.items()],
        "booking_status": booking_status,
        "top_routes": top_routes,
        "recent_sos": [{
            "id": row.id,
            "user_id": row.user_id,
            "user_name": (sos_users.get(row.user_id).name if sos_users.get(row.user_id) else "Unknown user"),
            "ride_id": row.ride_id,
            "booking_id": row.booking_id,
            "created_at": row.created_at.replace(tzinfo=timezone.utc).isoformat(),
        } for row in recent_sos_rows],
    }
