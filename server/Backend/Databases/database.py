from __future__ import annotations

import logging
import os
from urllib.parse import quote_plus

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

logger = logging.getLogger(__name__)


def _resolve_database_url() -> str | None:
    """Resolve and normalize DATABASE_URL or local MySQL fallback credentials."""
    url = os.getenv("DATABASE_URL")
    if url:
        url = url.strip()
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg2://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
        elif url.startswith("mysql://"):
            url = url.replace("mysql://", "mysql+pymysql://", 1)
        return url

    from Backend.config import DB_USER, DB_PASSWORD, DB_HOST, DB_NAME
    if all([DB_USER, DB_PASSWORD, DB_HOST, DB_NAME]):
        encoded_password = quote_plus(DB_PASSWORD)
        return f"mysql+pymysql://{DB_USER}:{encoded_password}@{DB_HOST}/{DB_NAME}"

    return None


# ==========================================
# ENGINE & SESSION SETUP
# ==========================================
DATABASE_URL = _resolve_database_url()
Base = declarative_base()

engine = None
_SessionFactory = None
_db_initialized = False
_db_error: str | None = None

if DATABASE_URL:
    connect_args: dict = {}
    if DATABASE_URL.startswith(("mysql", "postgresql")):
        connect_args["connect_timeout"] = 5
    if "mysql" in DATABASE_URL:
        connect_args["ssl"] = {"fake_flag_to_enable_ssl": True}

    engine = create_engine(
        DATABASE_URL,
        connect_args=connect_args,
        pool_recycle=280,
        pool_pre_ping=True,
    )
    _SessionFactory = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )


def init_db() -> bool:
    """Create database tables if configured; returns True on success."""
    global _db_initialized, _db_error
    if _db_initialized:
        return True
    if engine is None:
        _db_error = "DATABASE_URL (or DB_USER, DB_PASSWORD, DB_HOST, DB_NAME) is not configured."
        logger.warning(_db_error)
        return False

    try:
        Base.metadata.create_all(bind=engine)
        _db_initialized = True
        _db_error = None
        return True
    except Exception as exc:
        _db_error = str(exc)
        logger.error("Database initialization failed: %s", exc)
        return False


def get_db_status() -> dict:
    """Return current database readiness for health checks."""
    if engine is None:
        return {"status": "unconfigured", "detail": _db_error}
    if _db_initialized:
        return {"status": "ready"}
    return {"status": "pending", "detail": _db_error}


def SessionLocal():
    """Return a new SQLAlchemy session, ensuring the DB is configured and initialized."""
    if _SessionFactory is None:
        raise RuntimeError(
            "Database is not configured. Set DATABASE_URL (or DB_USER, DB_PASSWORD, DB_HOST, DB_NAME)."
        )
    if not _db_initialized:
        init_db()
    return _SessionFactory()


# ==========================================
# FASTAPI DEPENDENCY
# ==========================================
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()