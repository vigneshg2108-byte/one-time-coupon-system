"""Shared fixtures.

The tests ALWAYS run against TEST_DB_NAME (default coupon_test_db), never the dev database,
because the integration fixtures delete every row between tests.
These env vars are set BEFORE the app is imported so the app's engine points at the test DB.
"""
from __future__ import annotations

import os

os.environ["DB_NAME"] = os.getenv("TEST_DB_NAME", "coupon_test_db")
os.environ["ENABLE_FAILURE_SIMULATION"] = "true"
os.environ["ENVIRONMENT"] = "test"
os.environ["ENABLE_USER_ROW_LOCK"] = "true"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.exc import OperationalError

import app.models  # noqa: F401,E402
from app.core.config import get_settings
from app.database.base import Base
from app.database.connection import SessionLocal, engine
from app.main import app
from app.models import Coupon, CouponAllowedUser, CouponRedemption, Transaction, User

settings = get_settings()
assert "test" in settings.db_name.lower(), "Refusing to run tests against a non-test database"


@pytest.fixture(scope="session")
def mysql_ready() -> bool:
    """Create the test database + tables once. Skips integration tests if MySQL is unreachable."""
    try:
        admin = create_engine(settings.server_url, isolation_level="AUTOCOMMIT")
        with admin.connect() as conn:
            conn.execute(
                text(f"CREATE DATABASE IF NOT EXISTS `{settings.db_name}` CHARACTER SET utf8mb4")
            )
        admin.dispose()
        Base.metadata.create_all(engine)
    except OperationalError as exc:  # pragma: no cover - depends on environment
        # Skip ONLY when the server cannot be reached; any other DB error is a real failure.
        if exc.orig.args and exc.orig.args[0] in (2002, 2003, 2006):
            pytest.skip(f"MySQL not reachable, integration tests skipped: {exc.orig}")
        raise
    return True


@pytest.fixture
def db(mysql_ready):
    """Wipe all tables and insert the standard seed data. Yields nothing; use the helpers below."""
    with SessionLocal() as s:
        for model in (CouponRedemption, Transaction, CouponAllowedUser, Coupon, User):
            s.execute(delete(model))
        s.add_all(
            [
                User(user_id="user-123", username="Alice"),
                User(user_id="user-456", username="Bob"),
                User(user_id="user-789", username="Carol"),
                User(user_id="user-inactive", username="Dormant", is_active=False),
                Coupon(coupon_code="WELCOME100", is_active=True),
                Coupon(coupon_code="EXPIRED100", is_active=False),
                Coupon(coupon_code="VIP100", is_active=True),
            ]
        )
        s.flush()
        vip = s.scalar(select(Coupon).where(Coupon.coupon_code == "VIP100"))
        alice = s.scalar(select(User).where(User.user_id == "user-123"))
        s.add(CouponAllowedUser(coupon_id=vip.id, user_id=alice.id))
        s.commit()
    yield
    engine.dispose()  # drop pooled connections so no stale state leaks between tests


@pytest.fixture
def client(db):
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _reset_overrides():
    yield
    app.dependency_overrides.clear()


def count_rows(model) -> int:
    with SessionLocal() as s:
        return s.scalar(select(func.count()).select_from(model))


def create_users(n: int, prefix: str = "bulk") -> list[str]:
    ids = [f"{prefix}-{i}" for i in range(n)]
    with SessionLocal() as s:
        s.add_all([User(user_id=u, username=u) for u in ids])
        s.commit()
    return ids


def body(user: str = "user-123", code: str = "WELCOME100", amount=1000) -> dict:
    return {"user_id": user, "coupon_code": code, "amount": amount}
