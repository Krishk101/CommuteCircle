import os
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./commutecircle.db")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def initialize_database():
    Base.metadata.create_all(engine)
    inspector = inspect(engine)
    migrations = {
        "users": {
            "phone": "VARCHAR(32)",
            "phone_verified": "BOOLEAN NOT NULL DEFAULT 0",
            "email_verified": "BOOLEAN NOT NULL DEFAULT 0",
        },
        "vehicles": {
            "vehicle_type": "VARCHAR(30) NOT NULL DEFAULT 'four_wheeler'",
            "license_path": "VARCHAR(500)",
            "license_file_name": "VARCHAR(255)",
            "license_status": "VARCHAR(30) NOT NULL DEFAULT 'not_submitted'",
            "license_uploaded_at": "TIMESTAMP",
            "license_reviewed_at": "TIMESTAMP",
        },
    }
    with engine.begin() as connection:
        for table, columns in migrations.items():
            present = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name not in present:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_phone ON users (phone)"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
