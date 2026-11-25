"""SQLite Database Connection and Session Management for AgriRisk AI.

Configures SQLAlchemy session factory, declarative base, and table initialization
routines for the actuarial quote, policy register, instalment financing, and
simulated outcome tables.
"""

from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from backend.config import settings

# Ensure data directory exists
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)

db_path = settings.DATA_DIR / "agririsk.db"
DATABASE_URL = settings.DATABASE_URL or f"sqlite:///{db_path}"

# SQLite requires check_same_thread=False for multi-threaded FastAPI workers
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    echo=False,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """Yield a database session context, ensuring clean closure on completion."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all configured database tables if they do not already exist."""
    # Import models here to register metadata with Base
    import backend.pricing.models  # noqa: F401
    from backend.pricing.migration import run_migrations

    Base.metadata.create_all(bind=engine)
    run_migrations(engine)
    seed_demo_user()


def seed_demo_user() -> None:
    """Ensure a verified demo farmer user exists with complete profile and consent."""
    from datetime import datetime, timezone
    from backend.auth.security import hash_password
    from backend.pricing.models import UserModel

    db = SessionLocal()
    try:
        demo_email = "demo.farmer@agririsk.ai"
        existing = db.query(UserModel).filter(UserModel.email == demo_email).first()
        if not existing:
            demo_user = UserModel(
                name="Tukaram Shinde (Demo)",
                email=demo_email,
                password_hash=hash_password("DemoFarmer123!"),
                role="farmer",
                created_at=datetime.now(timezone.utc),
                consent_at=datetime.now(timezone.utc),
                consent_text_version="v1.0",
                age=45,
                gender="Male",
                mobile="9876543210",
                preferred_language="en",
                land_reference="Gat No 142/B",
            )
            db.add(demo_user)
            db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


def reset_db() -> None:
    """Drop and recreate all tables for a clean development / testing slate."""
    import backend.pricing.models  # noqa: F401

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
