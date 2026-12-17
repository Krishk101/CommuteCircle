from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=255)
    phone: str = Field(min_length=10, max_length=13)
    password: str = Field(min_length=8, max_length=128)
    challenge_id: int = Field(gt=0)

    @field_validator("name", "phone")
    @classmethod
    def strip_identity_fields(cls, value: str) -> str:
        return value.strip()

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

    @field_validator("phone")
    @classmethod
    def strip_phone(cls, value: str) -> str:
        return value.strip()


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=255)
    password: str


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
    preferred_time: str | None = None
    phone: str | None = None


class VehicleRequest(BaseModel):
    model: str = Field(min_length=1, max_length=120)
    vehicle_type: str
    capacity: int

    @field_validator("model")
    @classmethod
    def strip_model(cls, value: str) -> str:
        return value.strip()


class VerificationRequest(BaseModel):
    method: str = "workplace_email"
    evidence: str = Field(min_length=2, max_length=2000)

    @field_validator("evidence")
    @classmethod
    def strip_evidence(cls, value: str) -> str:
        return value.strip()


class RideRequest(BaseModel):
    origin: str = Field(min_length=2)
    destination: str = Field(min_length=2)
    departure_time: datetime
    seats: int = Field(ge=1, le=8)
    pickup_location: str | None = None
    recurrence_days: list[str] = Field(default_factory=list)
    recurrence_end: str | None = None

    @field_validator("origin", "destination")
    @classmethod
    def strip_places(cls, value: str) -> str:
        return value.strip()
