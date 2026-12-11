import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

def _clean_env(name: str):
    val = os.getenv(name)
    if val is None:
        return None
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        val = val[1:-1].strip()
    return val or None


# =========================================
# DATABASE CONFIGURATION (LOCAL FALLBACK)
# =========================================
DB_USER = _clean_env("DB_USER")
DB_PASSWORD = _clean_env("DB_PASSWORD")
DB_HOST = _clean_env("DB_HOST")
DB_PORT = _clean_env("DB_PORT")
DB_NAME = _clean_env("DB_NAME")