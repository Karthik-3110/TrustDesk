import os
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker

# Configuration loads the shared environment once, with process variables first.
from app.core.config import settings
from app.db.base import Base

# Database configuration
DB_NAME = os.getenv("POSTGRES_DB")
DB_USER = os.getenv("POSTGRES_USER")
DB_PASSWORD = os.getenv("POSTGRES_PASSWORD")
DB_HOST = os.getenv("POSTGRES_HOST", "localhost")
DB_PORT = os.getenv("POSTGRES_PORT", "15432")


if settings.app_env == "test" and not (DB_NAME or "").endswith("_test"):
    raise RuntimeError("Test mode requires an isolated database ending in _test.")

if not all([DB_NAME, DB_USER, DB_PASSWORD]):
    raise RuntimeError("Missing database configuration")


# Safely construct connection URL
DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=int(DB_PORT),
    database=DB_NAME,
)


# SQLAlchemy engine
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    hide_parameters=True,
    connect_args={"connect_timeout": 8, "options": "-c statement_timeout=30000"},
)


# Database session factory
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


# FastAPI database dependency
def get_db() -> Iterator[Session]:

    db = SessionLocal()

    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


DB = Annotated[Session, Depends(get_db)]
__all__ = ["DATABASE_URL", "DB", "Base", "SessionLocal", "engine", "get_db"]
