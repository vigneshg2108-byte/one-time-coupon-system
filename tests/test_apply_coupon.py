"""POST /apply-coupon (MySQL integration)."""
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database.connection import SessionLocal
from app.models import Coupon, CouponRedemption, Transaction, User
from tests.conftest import body, count_rows

pytestmark = pytest.mark.integration


def test_successful_application(client):
    r = client.post("/apply-coupon", json=body())
    assert r.status_code == 201
    data = r.json()
    assert data["success"] is True
    txn = data["transaction"]
    assert txn["user_id"] == "user-123" and txn["coupon_code"] == "WELCOME100"
    assert (txn["original_amount"], txn["discount"], txn["final_amount"]) == (1000, 1000, 0)
    assert txn["status"] == "SUCCESS"
    assert txn["transaction_id"] > 0 and txn["created_at"] and txn["redeemed_at"]

    with SessionLocal() as s:
        t = s.scalar(select(Transaction))
        red = s.scalar(select(CouponRedemption))
        assert t.status == "SUCCESS" and t.original_amount == Decimal("1000.00")
        assert t.discount_amount == Decimal("1000.00") and t.final_amount == Decimal("0.00")
        assert red.transaction_id == t.id == txn["transaction_id"]


def test_second_apply_is_rejected_and_no_extra_rows(client):
    assert client.post("/apply-coupon", json=body()).status_code == 201
    r = client.post("/apply-coupon", json=body())
    assert r.status_code == 409
    assert r.json()["success"] is False and r.json()["error_code"] == "COUPON_ALREADY_REDEEMED"
    assert count_rows(Transaction) == 1 and count_rows(CouponRedemption) == 1


def test_multiple_users_can_each_redeem_the_same_coupon(client):
    for user in ("user-123", "user-456", "user-789"):
        assert client.post("/apply-coupon", json=body(user=user)).status_code == 201
    assert count_rows(CouponRedemption) == 3 and count_rows(Transaction) == 3


def test_same_user_can_redeem_different_coupons(client):
    assert client.post("/apply-coupon", json=body(code="WELCOME100")).status_code == 201
    assert client.post("/apply-coupon", json=body(code="VIP100")).status_code == 201


@pytest.mark.parametrize(
    "payload, status, code",
    [
        (body(code="NOPE"), 404, "COUPON_NOT_FOUND"),
        (body(code="EXPIRED100"), 400, "COUPON_INACTIVE"),
        (body(user="ghost"), 404, "USER_NOT_FOUND"),
        (body(user="user-inactive"), 400, "USER_NOT_ELIGIBLE"),
        (body(user="user-456", code="VIP100"), 400, "USER_NOT_ELIGIBLE"),
        (body(amount=-1), 422, "INVALID_INPUT"),
    ],
)
def test_rejections_create_no_rows(client, payload, status, code):
    r = client.post("/apply-coupon", json=payload)
    assert r.status_code == status
    assert r.json()["success"] is False and r.json()["error_code"] == code
    assert count_rows(Transaction) == 0 and count_rows(CouponRedemption) == 0


def test_database_unique_constraint_blocks_duplicates_even_without_app_checks(client):
    """Bypass the service layer entirely: the DB itself must refuse a second (user, coupon) row."""
    client.post("/apply-coupon", json=body())
    with SessionLocal() as s:
        user = s.scalar(select(User).where(User.user_id == "user-123"))
        coupon = s.scalar(select(Coupon).where(Coupon.coupon_code == "WELCOME100"))
        txn = Transaction(
            user_id=user.id, coupon_id=coupon.id, original_amount=1, discount_amount=1,
            final_amount=0, status="SUCCESS",
        )
        s.add(txn)
        s.flush()
        s.add(CouponRedemption(user_id=user.id, coupon_id=coupon.id, transaction_id=txn.id))
        with pytest.raises(IntegrityError) as exc:
            s.flush()
        assert exc.value.orig.args[0] == 1062  # MySQL "Duplicate entry"
        s.rollback()


def test_money_is_stored_as_exact_decimal(client):
    assert client.post("/apply-coupon", json=body(amount="1234.56")).status_code == 201
    with SessionLocal() as s:
        t = s.scalar(select(Transaction))
        assert t.original_amount == Decimal("1234.56") and t.final_amount == Decimal("0.00")
