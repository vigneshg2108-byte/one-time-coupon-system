"""Real-MySQL concurrency tests. Nothing is mocked: requests overlap in separate threads, each with
its own DB connection, and the outcome is verified directly in the database."""
from __future__ import annotations

import asyncio
import threading
import time

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import get_payment_processor
from app.core.config import get_settings
from app.database.connection import SessionLocal
from app.main import app
from app.models import Coupon, CouponRedemption, Transaction, User
from tests.conftest import body, count_rows, create_users

pytestmark = pytest.mark.integration


class SlowProcessor:
    """Holds every request inside the DB transaction for a moment so they all genuinely overlap."""

    def __init__(self, delay: float = 0.3) -> None:
        self.delay = delay

    def process(self, transaction) -> None:
        time.sleep(self.delay)


def fire(payloads: list[dict]) -> list[httpx.Response]:
    """Send all requests at the same time against the real ASGI app (separate worker threads)."""

    async def _run() -> list[httpx.Response]:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test", timeout=60) as c:
            return await asyncio.gather(*(c.post("/apply-coupon", json=p) for p in payloads))

    return asyncio.run(_run())


def summarise(responses: list[httpx.Response]) -> tuple[int, list[int]]:
    ok = sum(r.status_code == 201 for r in responses)
    return ok, sorted(r.status_code for r in responses if r.status_code != 201)


N = 10


@pytest.mark.parametrize("slow", [False, True], ids=["fast", "slow-overlap"])
@pytest.mark.parametrize("row_lock", [True, False], ids=["lock+unique", "unique-only"])
def test_same_user_concurrent_requests_only_one_succeeds(db, monkeypatch, row_lock, slow):
    monkeypatch.setattr(get_settings(), "enable_user_row_lock", row_lock)
    if slow:
        app.dependency_overrides[get_payment_processor] = lambda: SlowProcessor()

    for _ in range(3 if not slow else 1):  # repeat to shake out flakiness
        with SessionLocal() as s:  # reset this user between rounds
            s.query(CouponRedemption).delete()
            s.query(Transaction).delete()
            s.commit()
        responses = fire([body()] * N)
        ok, failures = summarise(responses)
        assert ok == 1, [r.text for r in responses]
        assert failures == [409] * (N - 1), [r.text for r in responses if r.status_code != 201]
        codes = {r.json()["error_code"] for r in responses if r.status_code == 409}
        assert codes <= {"COUPON_ALREADY_REDEEMED", "CONCURRENT_REQUEST_CONFLICT"}
        assert count_rows(CouponRedemption) == 1
        assert count_rows(Transaction) == 1  # losers' transaction rows were rolled back


def test_many_users_same_coupon_all_succeed(db):
    users = create_users(N)
    responses = fire([body(user=u) for u in users])
    assert [r.status_code for r in responses] == [201] * N, [r.text for r in responses]
    assert count_rows(CouponRedemption) == N and count_rows(Transaction) == N


def test_many_users_same_coupon_with_slow_overlap(db):
    app.dependency_overrides[get_payment_processor] = lambda: SlowProcessor(0.2)
    users = create_users(N)
    started = time.perf_counter()
    responses = fire([body(user=u) for u in users])
    elapsed = time.perf_counter() - started
    assert [r.status_code for r in responses] == [201] * N
    assert elapsed < N * 0.2, "different users must not block each other"


def test_mixed_load_one_duplicating_user_and_independent_users(db):
    others = create_users(5, prefix="other")
    payloads = [body(user="user-123")] * 5 + [body(user=u) for u in others]
    responses = fire(payloads)
    by_user: dict[str, list[int]] = {}
    for p, r in zip(payloads, responses):
        by_user.setdefault(p["user_id"], []).append(r.status_code)
    assert sorted(by_user["user-123"]) == [201, 409, 409, 409, 409]
    assert all(by_user[u] == [201] for u in others)
    assert count_rows(CouponRedemption) == 6


def test_database_unique_key_alone_resolves_a_race_without_any_service_code(db):
    """Raw threads insert the same (user, coupon) redemption simultaneously, bypassing every
    application check. MySQL's UNIQUE(user_id, coupon_id) must let exactly one commit."""
    with SessionLocal() as s:
        user_pk = s.scalar(select(User.id).where(User.user_id == "user-123"))
        coupon_pk = s.scalar(select(Coupon.id).where(Coupon.coupon_code == "WELCOME100"))

    barrier = threading.Barrier(N)
    results: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        with SessionLocal() as s:
            txn = Transaction(
                user_id=user_pk, coupon_id=coupon_pk, original_amount=1000,
                discount_amount=1000, final_amount=0, status="SUCCESS",
            )
            s.add(txn)
            s.flush()
            barrier.wait()  # every thread has its transaction row; now race on the redemption insert
            try:
                s.add(CouponRedemption(user_id=user_pk, coupon_id=coupon_pk, transaction_id=txn.id))
                s.commit()
                outcome = "committed"
            except IntegrityError as exc:
                s.rollback()
                outcome = f"duplicate:{exc.orig.args[0]}"
            with lock:
                results.append(outcome)

    threads = [threading.Thread(target=worker) for _ in range(N)]
    [t.start() for t in threads]
    [t.join() for t in threads]

    assert results.count("committed") == 1, results
    assert results.count("duplicate:1062") == N - 1, results
    assert count_rows(CouponRedemption) == 1
    assert count_rows(Transaction) == 1  # the 9 losers rolled their transaction rows back
