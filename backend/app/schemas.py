import re
from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator

from .catalog import COMPANY_BY_NAME, VEHICLE_BRANDS

COMPANY_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 &.,'()\-/]{1,159}")


def canonical_company(value: object) -> object:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Enter a company name or choose one from the list")
    name = " ".join(value.split())
    if not name:
        return None
    company = COMPANY_BY_NAME.get(name.casefold())
    if company:
        return company["name"]
    if not COMPANY_NAME_PATTERN.fullmatch(name):
        raise ValueError("Enter a valid company name")
    return name


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=255)
    phone: str = Field(min_length=10, max_length=13)
    password: str = Field(min_length=8, max_length=128)
    challenge_id: int = Field(gt=0)
    company: str | None = Field(default=None, max_length=160)

    @field_validator("name", "phone")
    @classmethod
    def strip_identity_fields(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field cannot be blank")
        return normalized

    @field_validator("company", mode="before")
    @classmethod
    def normalize_company(cls, value: object) -> object:
        return canonical_company(value)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        email = value.strip().lower()
        return email or None

    @field_validator("password")
    @classmethod
    def require_password_complexity(cls, value: str) -> str:
        if not any(character.islower() for character in value):
            raise ValueError("Password must include a lowercase letter")
        if not any(character.isupper() for character in value):
            raise ValueError("Password must include an uppercase letter")
        if not any(not character.isalnum() for character in value):
            raise ValueError("Password must include a special character")
        return value


class SignupOtpRequest(BaseModel):
    phone: str = Field(pattern=r"^[6-9]\d{9}$")

    @field_validator("phone", mode="before")
    @classmethod
    def strip_phone(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class OtpVerifyRequest(BaseModel):
    challenge_id: int
    code: str = Field(pattern=r"^\d{6}$")


class OtpResendRequest(BaseModel):
    challenge_id: int


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ProfileRequest(BaseModel):
    workplace_id: int | None = None
    preferred_time: str | None = Field(default=None, max_length=30)
    phone: str | None = Field(default=None, max_length=30)
    company: str | None = Field(default=None, max_length=160)
    workplace_name: str | None = Field(default=None, max_length=160)

    @field_validator("preferred_time", "phone", "workplace_name", mode="before")
    @classmethod
    def strip_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            return " ".join(value.split()) or None
        return value

    @field_validator("company", mode="before")
    @classmethod
    def normalize_company(cls, value: object) -> object:
        return canonical_company(value)


class VehicleRequest(BaseModel):
    model: str = Field(min_length=1, max_length=120)
    registration_number: str = Field(min_length=7, max_length=15)
    license_number: str | None = Field(default=None, min_length=12, max_length=20)
    vehicle_type: str
    capacity: int
    make: str | None = Field(default=None, max_length=80)
    color: str | None = Field(default=None, max_length=40)
    license_expiry: str | None = None

    @field_validator("model", "registration_number")
    @classmethod
    def normalize_vehicle_text(cls, value: str, info: ValidationInfo) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field cannot be blank")
        if info.field_name == "registration_number":
            normalized = re.sub(r"[\s-]", "", normalized).upper()
            indian_plate = re.fullmatch(r"[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{1,6}", normalized)
            bharat_plate = re.fullmatch(r"\d{2}BH\d{4}[A-Z]{1,2}", normalized)
            if not indian_plate and not bharat_plate:
                raise ValueError("Enter a valid vehicle registration number")
        return normalized

    @field_validator("make", mode="before")
    @classmethod
    def normalize_make(cls, value: object, info: ValidationInfo) -> object:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Enter a valid vehicle brand or company")
        make = " ".join(value.split())
        if not make:
            return None
        if len(make) < 2 or len(make) > 80:
            raise ValueError("Enter a valid vehicle brand or company")
        vehicle_type = info.data.get("vehicle_type")
        brands = VEHICLE_BRANDS.get(vehicle_type) if isinstance(vehicle_type, str) else None
        if brands:
            for listed in brands:
                if listed.casefold() == make.casefold():
                    return listed
        return make

    @field_validator("color", mode="before")
    @classmethod
    def normalize_color(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("license_expiry", mode="before")
    @classmethod
    def normalize_license_expiry(cls, value: object) -> object:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Enter the licence expiry date as YYYY-MM-DD")
        expiry = value.strip()
        if not expiry:
            return None
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", expiry):
            raise ValueError("Enter the licence expiry date as YYYY-MM-DD")
        try:
            date.fromisoformat(expiry)
        except ValueError as error:
            raise ValueError("Enter a valid licence expiry date") from error
        return expiry

    @field_validator("license_number", mode="before")
    @classmethod
    def normalize_license_number(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Enter a valid Indian driving licence number")
        normalized = re.sub(r"[\s-]", "", value).upper()
        if not normalized:
            return None
        if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{10,18}", normalized):
            raise ValueError("Enter a valid Indian driving licence number")
        return normalized


class VerificationRequest(BaseModel):
    method: str = "workplace_email"
    evidence: str = Field(min_length=2, max_length=2000)

    @field_validator("method")
    @classmethod
    def check_method(cls, value: str) -> str:
        if value not in {"workplace_email", "workplace_id"}:
            raise ValueError("Choose a valid verification method")
        return value

    @field_validator("evidence", mode="before")
    @classmethod
    def strip_evidence(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class WorkplaceEmailRequest(BaseModel):
    work_email: str = Field(min_length=5, max_length=255)

    @field_validator("work_email", mode="before")
    @classmethod
    def normalize_work_email(cls, value: object) -> object:
        if not isinstance(value, str):
            raise ValueError("Enter your work email address")
        email = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Enter a valid work email address")
        return email


class WorkplaceEmailVerifyRequest(BaseModel):
    challenge_id: int
    code: str = Field(pattern=r"^\d{6}$")


class ChatMessageRequest(BaseModel):
    body: str = Field(min_length=1, max_length=1000)

    @field_validator("body", mode="before")
    @classmethod
    def strip_body(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class ReviewRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=500)

    @field_validator("comment", mode="before")
    @classmethod
    def strip_comment(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value


class SavedSearchRequest(BaseModel):
    origin: str | None = Field(default=None, max_length=255)
    destination: str | None = Field(default=None, max_length=255)
    departure_time: str | None = Field(default=None, max_length=5)
    max_price: int | None = Field(default=None, ge=0, le=5000)
    min_seats: int | None = Field(default=None, ge=1, le=8)

    @field_validator("origin", "destination", mode="before")
    @classmethod
    def strip_place(cls, value: object) -> object:
        if isinstance(value, str):
            return " ".join(value.split()) or None
        return value

    @field_validator("departure_time", mode="before")
    @classmethod
    def check_time(cls, value: object) -> object:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Enter a time as HH:MM")
        cleaned = value.strip()
        if not cleaned:
            return None
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", cleaned):
            raise ValueError("Enter a time as HH:MM")
        return cleaned

    @model_validator(mode="after")
    def require_route_or_filter(self):
        if not self.origin and not self.destination:
            raise ValueError("Add a pickup place or a destination to save this search")
        return self


class FavouriteRouteRequest(BaseModel):
    origin: str = Field(min_length=2, max_length=255)
    destination: str = Field(min_length=2, max_length=255)

    @field_validator("origin", "destination", mode="before")
    @classmethod
    def strip_place(cls, value: object) -> object:
        if isinstance(value, str):
            return " ".join(value.split())
        return value

    @model_validator(mode="after")
    def check_different_places(self):
        if self.origin.casefold() == self.destination.casefold():
            raise ValueError("Choose different pickup and destination places")
        return self


class SosRequest(BaseModel):
    booking_id: int | None = Field(default=None, gt=0)
    ride_id: int | None = Field(default=None, gt=0)
    message: str | None = Field(default=None, max_length=300)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("message", mode="before")
    @classmethod
    def strip_message(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value


class RideRequest(BaseModel):
    origin: str = Field(min_length=2, max_length=255)
    destination: str = Field(min_length=2, max_length=255)
    departure_time: datetime
    seats: int = Field(ge=1, le=8)
    pickup_location: str | None = Field(default=None, max_length=255)
    recurrence_days: list[str] = Field(default_factory=list)
    recurrence_end: str | None = None
    price_type: Literal["free", "paid"] = "free"
    price_per_seat: int | None = Field(default=None, ge=1, le=5000)

    @model_validator(mode="after")
    def check_price(self):
        if self.price_type == "paid" and self.price_per_seat is None:
            raise ValueError("Enter the price per seat for a paid ride")
        if self.price_type == "free":
            self.price_per_seat = None
        return self

    @field_validator("origin", "destination", mode="before")
    @classmethod
    def strip_places(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("pickup_location", mode="before")
    @classmethod
    def strip_pickup(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("recurrence_end", mode="before")
    @classmethod
    def strip_recurrence_end(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value
