"""Application configuration.

Centralized config so the data layer (db_adapter) and Flask app share one
source of truth. Reads from environment with sensible defaults for local /
preview use. When we move to Postgres, only DB_BACKEND + DATABASE_URL change.
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _secret_key() -> str:
    """Return SECRET_KEY from env; fall back to a per-process random key.

    The random fallback means every restart invalidates existing sessions,
    which is acceptable for a preview deployment but is clearly not a stable
    production secret.  A fixed known string would allow session forgery.
    """
    return os.environ.get("SECRET_KEY") or secrets.token_hex(32)


class Config:
    SECRET_KEY = _secret_key()

    # Data layer ----------------------------------------------------------
    # "sqlite" today; "postgres" later. db_adapter dispatches on this.
    DB_BACKEND = os.environ.get("DB_BACKEND", "sqlite")
    DB_PATH = os.environ.get("DB_PATH", str(BASE_DIR / "data.db"))
    DATABASE_URL = os.environ.get("DATABASE_URL")  # used by the future PG adapter

    # Session / cookies ---------------------------------------------------
    SESSION_COOKIE_NAME = "__Host-dealfinder_session"
    SESSION_COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "1") == "1"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_PATH = "/"

    # Brand ---------------------------------------------------------------
    BRAND = "Treeside Deal Finder"
    REGION = "Philadelphia · South Jersey · Eastern PA"


def get_config() -> Config:
    return Config()
