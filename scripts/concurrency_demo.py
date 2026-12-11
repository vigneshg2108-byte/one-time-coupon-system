"""Fire N simultaneous /apply-coupon requests at a RUNNING server and print what happened.

Usage (server must be running, DB seeded):
    python scripts/concurrency_demo.py --requests 10 --user-id user-123 --coupon WELCOME100 --reset

--reset deletes that user's earlier redemptions/transactions first so the demo can be repeated.
"""
from __future__ import annotations

import argparse
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def reset_user(user_id: str, coupon: str) -> None:
    from sqlalchemy import delete, select

    from app.database.connection import SessionLocal
    from app.models import Coupon, CouponRedemption, Transaction, User

    with SessionLocal() as s:
        user_pk = s.scalar(select(User.id).where(User.user_id == user_id))
        coupon_pk = s.scalar(select(Coupon.id).where(Coupon.coupon_code == coupon.upper()))
        s.execute(delete(CouponRedemption).where(CouponRedemption.user_id == user_pk, CouponRedemption.coupon_id == coupon_pk))
        s.execute(delete(Transaction).where(Transaction.user_id == user_pk, Transaction.coupon_id == coupon_pk))
        s.commit()


def db_counts(user_id: str, coupon: str) -> tuple[int, int]:
    from sqlalchemy import func, select

    from app.database.connection import SessionLocal
    from app.models import Coupon, CouponRedemption, Transaction, User

    with SessionLocal() as s:
        u = s.scalar(select(User.id).where(User.user_id == user_id))
        c = s.scalar(select(Coupon.id).where(Coupon.coupon_code == coupon.upper()))
        reds = s.scalar(select(func.count()).select_from(CouponRedemption).where(CouponRedemption.user_id == u, CouponRedemption.coupon_id == c))
        txns = s.scalar(select(func.count()).select_from(Transaction).where(Transaction.user_id == u, Transaction.coupon_id == c))
        return reds, txns


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--requests", type=int, default=10)
    p.add_argument("--user-id", default="user-123")
    p.add_argument("--coupon", default="WELCOME100")
    p.add_argument("--amount", type=float, default=1000)
    p.add_argument("--reset", action="store_true", help="clear this user's previous redemption first")
    a = p.parse_args()

    if a.reset:
        reset_user(a.user_id, a.coupon)

    barrier = threading.Barrier(a.requests)
    payload = {"user_id": a.user_id, "coupon_code": a.coupon, "amount": a.amount}

    def one(i: int) -> tuple[int, int, str]:
        with httpx.Client(base_url=a.base_url, timeout=30) as c:
            barrier.wait()  # release all threads at the same instant
            r = c.post("/apply-coupon", json=payload)
        data = r.json()
        return i, r.status_code, data.get("error_code") or f"transaction_id={data['transaction']['transaction_id']}"

    with ThreadPoolExecutor(max_workers=a.requests) as pool:
        results = sorted(pool.map(one, range(a.requests)))

    print(f"\nFired {a.requests} simultaneous POST /apply-coupon for {a.user_id} / {a.coupon}\n")
    for i, status, detail in results:
        print(f"  request {i + 1:>2}: HTTP {status}  {'SUCCESS' if status == 201 else 'REJECTED':8} {detail}")
    tally = Counter(status for _, status, _ in results)
    print(f"\nSummary: {tally.get(201, 0)} succeeded, {a.requests - tally.get(201, 0)} rejected  {dict(tally)}")
    if a.reset or True:
        reds, txns = db_counts(a.user_id, a.coupon)
        print(f"Database now holds: {reds} redemption row(s), {txns} transaction row(s) for this user+coupon")
    return 0 if tally.get(201, 0) == 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
