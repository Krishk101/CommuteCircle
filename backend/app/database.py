import os
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./commutecircle.db")

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://", "postgresql+psycopg://", 1
    )
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )


connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


class Base(DeclarativeBase):
    pass


def _make_user_email_nullable():
    email_column = next(
        column for column in inspect(engine).get_columns("users")
        if column["name"] == "email"
    )
    if email_column["nullable"]:
        return
    if engine.dialect.name == "sqlite":
        existing_columns = {column["name"] for column in inspect(engine).get_columns("users")}
        optional_columns = [
            ("profile_photo_path", "VARCHAR(500)"),
            ("profile_photo_updated_at", "TIMESTAMP"),
            ("created_at", "TIMESTAMP"),
        ]
        extra_names = [name for name, _ in optional_columns if name in existing_columns]
        extra_definitions = "".join(
            f",\n                    {name} {definition}" for name, definition in optional_columns if name in existing_columns
        )
        extra_list = "".join(f", {name}" for name in extra_names)
        connection = engine.raw_connection()
        try:
            connection.execute("PRAGMA foreign_keys=OFF")
            connection.execute(
                f"""
                CREATE TABLE users_optional_email (
                    id INTEGER NOT NULL PRIMARY KEY,
                    name VARCHAR(120) NOT NULL,
                    email VARCHAR(255),
                    password_hash VARCHAR(255) NOT NULL,
                    phone VARCHAR(32),
                    phone_verified BOOLEAN NOT NULL,
                    email_verified BOOLEAN NOT NULL,
                    status VARCHAR(30) NOT NULL,
                    is_verified BOOLEAN NOT NULL,
                    role VARCHAR(30) NOT NULL{extra_definitions}
                )
                """
            )
            connection.execute(
                f"""
                INSERT INTO users_optional_email
                    (id, name, email, password_hash, phone, phone_verified, email_verified, status, is_verified, role{extra_list})
                SELECT id, name, email, password_hash, phone, phone_verified, email_verified, status, is_verified, role{extra_list}
                FROM users
                """
            )
            connection.execute("DROP TABLE users")
            connection.execute("ALTER TABLE users_optional_email RENAME TO users")
            connection.execute("CREATE UNIQUE INDEX ix_users_email ON users (email)")
            connection.execute("CREATE UNIQUE INDEX ix_users_phone ON users (phone)")
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.execute("PRAGMA foreign_keys=ON")
            connection.close()
        return
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE users ALTER COLUMN email DROP NOT NULL"))
        return
    raise RuntimeError(f"Cannot make users.email nullable for database dialect {engine.dialect.name}")


def initialize_database():
    Base.metadata.create_all(engine)
    inspector = inspect(engine)
    migrations = {
        "users": {
            "phone": "VARCHAR(32)",
            "phone_verified": "BOOLEAN NOT NULL DEFAULT 0",
            "email_verified": "BOOLEAN NOT NULL DEFAULT 0",
            "profile_photo_path": "VARCHAR(500)",
            "profile_photo_updated_at": "TIMESTAMP",
            "created_at": "TIMESTAMP",
        },
        "commuter_profiles": {
            "company": "VARCHAR(160)",
            "custom_workplace": "VARCHAR(160)",
        },
        "verifications": {
            "work_email": "VARCHAR(255)",
        },
        "otp_challenges": {
            "verified": "BOOLEAN NOT NULL DEFAULT FALSE",
        },
        "vehicles": {
            "vehicle_type": "VARCHAR(30) NOT NULL DEFAULT 'four_wheeler'",
            "make": "VARCHAR(80)",
            "color": "VARCHAR(40)",
            "license_expiry": "VARCHAR(20)",
            "registration_number": "VARCHAR(30)",
            "license_number_hash": "VARCHAR(64)",
            "license_document_sha256": "VARCHAR(64)",
            "license_path": "VARCHAR(500)",
            "license_file_name": "VARCHAR(255)",
            "license_status": "VARCHAR(30) NOT NULL DEFAULT 'not_submitted'",
            "license_uploaded_at": "TIMESTAMP",
            "license_reviewed_at": "TIMESTAMP",
        },
        "rides": {
            "price_type": "VARCHAR(10) NOT NULL DEFAULT 'free'",
            "price_per_seat": "INTEGER",
            "created_at": "TIMESTAMP",
        },
        "bookings": {
            "cancelled_at": "TIMESTAMP",
            "cancelled_by_id": "INTEGER",
        },
    }
    with engine.begin() as connection:
        for table, columns in migrations.items():
            present = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name not in present:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
        connection.execute(text(
            "UPDATE vehicles SET registration_number = "
            "REPLACE(REPLACE(UPPER(registration_number), ' ', ''), '-', '') "
            "WHERE registration_number IS NOT NULL"
        ))
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_phone ON users (phone)"))
        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_vehicles_registration_number "
            "ON vehicles (registration_number) "
            "WHERE registration_number IS NOT NULL AND registration_number <> ''"
        ))
        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_vehicles_license_number_hash "
            "ON vehicles (license_number_hash) "
            "WHERE license_number_hash IS NOT NULL"
        ))
        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_vehicles_license_document_sha256 "
            "ON vehicles (license_document_sha256) "
            "WHERE license_document_sha256 IS NOT NULL"
        ))
        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_active_booking_per_passenger_ride "
            "ON bookings (ride_id, passenger_id) "
            "WHERE status IN ('requested', 'accepted')"
        ))
        for statement in (
            "CREATE INDEX IF NOT EXISTS ix_rides_driver_departure ON rides (driver_id, departure_time)",
            "CREATE INDEX IF NOT EXISTS ix_rides_status_departure ON rides (status, departure_time)",
            "CREATE INDEX IF NOT EXISTS ix_bookings_ride_status ON bookings (ride_id, status)",
            "CREATE INDEX IF NOT EXISTS ix_bookings_passenger_created ON bookings (passenger_id, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_chat_messages_booking_message ON chat_messages (booking_id, id)",
            "CREATE INDEX IF NOT EXISTS ix_notifications_user_read_message ON notifications (user_id, is_read, id)",
            "CREATE INDEX IF NOT EXISTS ix_verifications_status_id ON verifications (status, id)",
            "CREATE INDEX IF NOT EXISTS ix_audit_logs_action_created ON audit_logs (action, created_at)",
        ):
            connection.execute(text(statement))
    _make_user_email_nullable()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
