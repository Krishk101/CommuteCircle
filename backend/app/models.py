from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(32), unique=True, index=True, nullable=True)
    phone_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(30), default="active")
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    role: Mapped[str] = mapped_column(String(30), default="commuter")
    profile_photo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    profile_photo_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    profile: Mapped["CommuterProfile | None"] = relationship(back_populates="user", uselist=False)
    vehicle: Mapped["Vehicle | None"] = relationship(back_populates="owner", uselist=False)
    rides: Mapped[list["Ride"]] = relationship(back_populates="driver")
    bookings: Mapped[list["Booking"]] = relationship(back_populates="passenger")


class CommuterProfile(Base):
    __tablename__ = "commuter_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    workplace_id: Mapped[int | None] = mapped_column(ForeignKey("workplaces.id"), nullable=True)
    preferred_time: Mapped[str | None] = mapped_column(String(30), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    company: Mapped[str | None] = mapped_column(String(160), nullable=True)
    custom_workplace: Mapped[str | None] = mapped_column(String(160), nullable=True)
    user: Mapped["User"] = relationship(back_populates="profile")


class Workplace(Base):
    __tablename__ = "workplaces"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    location: Mapped[str] = mapped_column(String(255))


class Verification(Base):
    __tablename__ = "verifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    method: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(30), default="pending")
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    work_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Vehicle(Base):
    __tablename__ = "vehicles"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    model: Mapped[str] = mapped_column(String(120))
    registration_number: Mapped[str | None] = mapped_column(String(30), nullable=True)
    license_number_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    license_document_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    capacity: Mapped[int] = mapped_column(Integer)
    vehicle_type: Mapped[str] = mapped_column(String(30), default="four_wheeler")
    make: Mapped[str | None] = mapped_column(String(80), nullable=True)
    color: Mapped[str | None] = mapped_column(String(40), nullable=True)
    license_expiry: Mapped[str | None] = mapped_column(String(20), nullable=True)
    license_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    license_file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    license_status: Mapped[str] = mapped_column(String(30), default="not_submitted")
    license_uploaded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    license_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    owner: Mapped["User"] = relationship(back_populates="vehicle")


class OtpChallenge(Base):
    __tablename__ = "otp_challenges"
    id: Mapped[int] = mapped_column(primary_key=True)
    purpose: Mapped[str] = mapped_column(String(30), index=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    code_hash: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)


class Ride(Base):
    __tablename__ = "rides"
    id: Mapped[int] = mapped_column(primary_key=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    origin: Mapped[str] = mapped_column(String(255))
    destination: Mapped[str] = mapped_column(String(255))
    departure_time: Mapped[datetime] = mapped_column(DateTime)
    total_seats: Mapped[int] = mapped_column(Integer)
    available_seats: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="scheduled", index=True)
    recurrence_rule_id: Mapped[int | None] = mapped_column(ForeignKey("recurrence_rules.id"), nullable=True)
    pickup_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    price_type: Mapped[str] = mapped_column(String(10), default="free")
    price_per_seat: Mapped[int | None] = mapped_column(Integer, nullable=True)
    driver: Mapped["User"] = relationship(back_populates="rides")
    bookings: Mapped[list["Booking"]] = relationship(back_populates="ride")


class RecurrenceRule(Base):
    __tablename__ = "recurrence_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    ride_id: Mapped[int | None] = mapped_column(ForeignKey("rides.id"), nullable=True)
    days: Mapped[str] = mapped_column(String(100))
    end_date: Mapped[str] = mapped_column(String(20))


class Booking(Base):
    __tablename__ = "bookings"
    id: Mapped[int] = mapped_column(primary_key=True)
    ride_id: Mapped[int] = mapped_column(ForeignKey("rides.id"), index=True)
    passenger_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(30), default="requested", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    ride: Mapped["Ride"] = relationship(back_populates="bookings")
    passenger: Mapped["User"] = relationship(back_populates="bookings")


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    booking: Mapped["Booking"] = relationship()
    sender: Mapped["User"] = relationship()


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    booking_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
