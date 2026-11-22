import os
from urllib.parse import quote_plus

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# ==========================================
# DATABASE CONNECTION URL
# ==========================================
# Check if a cloud DATABASE_URL is provided (e.g., by Railway/Aiven/Render)
DATABASE_URL = os.getenv("DATABASE_URL")

# Fix Render / Heroku postgres:// scheme for SQLAlchemy
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)

# Otherwise, fall back to building it from local config
if not DATABASE_URL:
    from Backend.config import DB_USER, DB_PASSWORD, DB_HOST, DB_NAME
    encoded_password = quote_plus(DB_PASSWORD)
    DATABASE_URL = (
        f"mysql+pymysql://"
        f"{DB_USER}:{encoded_password}"
        f"@{DB_HOST}/{DB_NAME}"
    )

# ==========================================
# ENGINE & SESSION SETUP
# ==========================================
connect_args = {"connect_timeout": 10}
if "mysql" in DATABASE_URL:
    connect_args["ssl"] = {"fake_flag_to_enable_ssl": True}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_recycle=280,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()

# ==========================================
# FASTAPI DEPENDENCY
# ==========================================
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()