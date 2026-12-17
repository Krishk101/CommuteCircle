from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str
    phone: str = Field(min_length=8, max_length=32)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name", "email", "phone")
    @classmethod
    def strip_identity_fields(cls, value: str) -> str:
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
