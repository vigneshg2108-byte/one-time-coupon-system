"""Application settings, loaded from environment variables (and an optional .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy.engine import URL

load_dotenv()  # does not override variables that are already set in the environment


def _get_bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    app_name: str
    environment: str
    db_host: str
    db_port: int
    db_user: str
    db_password: str
    db_name: str
    db_pool_size: int
    db_max_overflow: int
    enable_user_row_lock: bool
    enable_failure_simulation: bool
    log_level: str

    @property
    def database_url(self) -> URL:
        """SQLAlchemy URL (built with URL.create so special characters in the password are safe)."""
        return URL.create(
            "mysql+pymysql",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
            query={"charset": "utf8mb4"},
        )

    @property
    def server_url(self) -> URL:
        """Same server but without a default database (used to CREATE DATABASE in tests)."""
        return URL.create(
            "mysql+pymysql",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            query={"charset": "utf8mb4"},
        )

    @property
    def failure_simulation_allowed(self) -> bool:
        """Failure simulation can never be switched on in production."""
        return self.enable_failure_simulation and self.environment.lower() != "production"


@lru_cache
def get_settings() -> Settings:
    return Settings(
        app_name=os.getenv("APP_NAME", "One-Time Coupon System"),
        environment=os.getenv("ENVIRONMENT", "development"),
        db_host=os.getenv("DB_HOST", "127.0.0.1"),
        db_port=int(os.getenv("DB_PORT", "3306")),
        db_user=os.getenv("DB_USER", "root"),
        db_password=os.getenv("DB_PASSWORD", ""),
        db_name=os.getenv("DB_NAME", "coupon_db"),
        db_pool_size=int(os.getenv("DB_POOL_SIZE", "20")),
        db_max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "20")),
        enable_user_row_lock=_get_bool("ENABLE_USER_ROW_LOCK", True),
        enable_failure_simulation=_get_bool("ENABLE_FAILURE_SIMULATION", False),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
    )
