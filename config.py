"""Application configuration.

Centralized config so the data layer (db_adapter) and Flask app share one
source of truth. Reads from environment with sensible defaults for local /
preview use. When we move to Postgres, only DB_BACKEND + DATABASE_URL change.
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-treeside-deal-finder-v2")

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
