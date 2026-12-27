from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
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
    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=utc_now, nullable=True)
    profile_photo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    profile_photo_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    profile: Mapped["CommuterProfile | None"] = relationship(back_populates="user", uselist=False)
    vehicle: Mapped["Vehicle | None"] = relationship(back_populates="owner", uselist=False)
    rides: Mapped[list["Ride"]] = relationship(back_populates="driver")
    bookings: Mapped[list["Booking"]] = relationship(back_populates="passenger")


class UserSession(Base):
    """Server-side record for each issued bearer/cookie token, so it can be revoked."""
    __tablename__ = "user_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class LoginAttempt(Base):
    """Failed sign-in counter and lockout window, keyed by a hashed identifier/IP pair."""
    __tablename__ = "login_attempts"
    key: Mapped[str] = mapped_column(String(96), primary_key=True)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    target_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, index=True)
    __table_args__ = (Index("ix_audit_logs_action_created", "action", "created_at"),)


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
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    work_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    __table_args__ = (Index("ix_verifications_status_id", "status", "id"),)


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
    license_status: Mapped[str] = mapped_column(String(30), default="not_submitted", index=True)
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
    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=utc_now, nullable=True)
    driver: Mapped["User"] = relationship(back_populates="rides")
    bookings: Mapped[list["Booking"]] = relationship(back_populates="ride")
    __table_args__ = (
        CheckConstraint("available_seats >= 0", name="ck_rides_available_seats_nonnegative"),
        CheckConstraint("available_seats <= total_seats", name="ck_rides_available_within_total"),
        CheckConstraint("total_seats >= 1", name="ck_rides_total_seats_positive"),
        Index("ix_rides_driver_departure", "driver_id", "departure_time"),
        Index("ix_rides_status_departure", "status", "departure_time"),
    )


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
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cancelled_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    ride: Mapped["Ride"] = relationship(back_populates="bookings")
    passenger: Mapped["User"] = relationship(back_populates="bookings")
    __table_args__ = (
        Index("ix_bookings_ride_status", "ride_id", "status"),
        Index("ix_bookings_passenger_created", "passenger_id", "created_at"),
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    booking: Mapped["Booking"] = relationship()
    sender: Mapped["User"] = relationship()
    __table_args__ = (Index("ix_chat_messages_booking_message", "booking_id", "id"),)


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
    __table_args__ = (Index("ix_notifications_user_read_message", "user_id", "is_read", "id"),)


class RideReview(Base):
    """One review per participant for a completed ride booking."""
    __tablename__ = "ride_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    ride_id: Mapped[int] = mapped_column(ForeignKey("rides.id"), index=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    reviewee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_ride_reviews_rating_range"),
        UniqueConstraint("booking_id", "reviewer_id", name="uq_ride_review_booking_reviewer"),
        Index("ix_ride_reviews_reviewee_created", "reviewee_id", "created_at"),
    )


class SavedSearch(Base):
    __tablename__ = "saved_searches"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    origin: Mapped[str | None] = mapped_column(String(255), nullable=True)
    destination: Mapped[str | None] = mapped_column(String(255), nullable=True)
    departure_time: Mapped[str | None] = mapped_column(String(5), nullable=True)
    max_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_seats: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    __table_args__ = (Index("ix_saved_searches_user_created", "user_id", "created_at"),)


class FavouriteRoute(Base):
    __tablename__ = "favourite_routes"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    origin: Mapped[str] = mapped_column(String(255))
    destination: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    __table_args__ = (
        UniqueConstraint("user_id", "origin", "destination", name="uq_favourite_route_user_pair"),
        Index("ix_favourite_routes_user_created", "user_id", "created_at"),
    )


class EmergencyEvent(Base):
    """Safety alert raised from a ride or booking. Reviewed by administrators."""
    __tablename__ = "emergency_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    ride_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    booking_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    __table_args__ = (Index("ix_emergency_events_created", "created_at"),)
