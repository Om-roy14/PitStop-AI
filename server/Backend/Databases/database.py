from __future__ import annotations

import logging
import os
import threading
import time
from urllib.parse import parse_qsl, quote_plus, urlencode, urlparse, urlunparse

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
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

        # PyMySQL rejects Aiven's ?ssl-mode=REQUIRED query param; SSL is handled via connect_args
        if url.startswith("mysql+pymysql://"):
            parsed = urlparse(url)
            if parsed.query:
                filtered_q = [(k, v) for k, v in parse_qsl(parsed.query) if k.lower() != "ssl-mode"]
                url = urlunparse(parsed._replace(query=urlencode(filtered_q)))
        return url

    from Backend.config import DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DB_NAME
    if all([DB_USER, DB_PASSWORD, DB_HOST, DB_NAME]):
        encoded_password = quote_plus(DB_PASSWORD)
        host_part = f"{DB_HOST}:{DB_PORT}" if DB_PORT and ":" not in DB_HOST else DB_HOST
        return f"mysql+pymysql://{DB_USER}:{encoded_password}@{host_part}/{DB_NAME}"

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
_init_lock = threading.Lock()

if DATABASE_URL:
    connect_args: dict = {}
    if DATABASE_URL.startswith(("mysql", "postgresql")):
        # Allow enough time for sleeping serverless cloud DBs to cold-wake
        connect_args["connect_timeout"] = 20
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


def init_db(retries: int = 2, retry_delay: float = 2.0) -> bool:
    """Create database tables if configured; retries briefly if DB is waking up."""
    global _db_initialized, _db_error
    if _db_initialized:
        return True
    if engine is None:
        _db_error = "DATABASE_URL (or DB_USER, DB_PASSWORD, DB_HOST, DB_NAME) is not configured."
        logger.warning(_db_error)
        return False

    with _init_lock:
        if _db_initialized:
            return True
        for attempt in range(retries):
            try:
                Base.metadata.create_all(bind=engine)
                _db_initialized = True
                _db_error = None
                return True
            except OperationalError as exc:
                _db_error = str(exc)
                logger.warning("DB wake/init attempt %d/%d failed: %s", attempt + 1, retries, exc)
                if attempt + 1 < retries:
                    time.sleep(retry_delay)
            except Exception as exc:
                _db_error = str(exc)
                logger.error("Database initialization failed: %s", exc)
                return False
        return False


def ping_db() -> tuple[bool, str | None]:
    """Verify live database connectivity (wakes sleeping DBs on demand)."""
    if engine is None:
        return False, "Database is not configured."
    if not init_db():
        return False, _db_error
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, None
    except Exception as exc:
        return False, str(exc)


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