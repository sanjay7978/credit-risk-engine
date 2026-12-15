"""Database connection, engine, session factory, and FastAPI dependencies."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

# Load .env if present
env_path = Path(__file__).resolve().parent.parent / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)

DEFAULT_DATABASE_URL = "postgresql+psycopg://credit_risk_user:credit_risk_password@localhost:5432/credit_risk"


def normalize_database_url(url: str) -> str:
    """Use the psycopg 3 driver for plain Postgres URLs.

    Hosting platforms (Render, Heroku, Railway) hand out `postgres://` or `postgresql://`
    connection strings; SQLAlchemy would read those as psycopg2, which is not installed.
    """
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL))

# SQLAlchemy 2.0 Engine with pre-ping connection liveness verification. The pool is sized for one
# small worker; raise DB_POOL_SIZE / DB_MAX_OVERFLOW only for a bigger database plan.
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=int(os.getenv("DB_POOL_SIZE", "5")),
    max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "5")),
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db() -> Generator:
    """FastAPI dependency yielding a transactional SQLAlchemy session.

    An exception raised by the route rolls the transaction back before the session closes, so the
    API's database-error handler (backend/deps.py) never leaves a half-done write behind.
    """
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_database_health() -> bool:
    """Check whether PostgreSQL database is accessible and responsive."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
