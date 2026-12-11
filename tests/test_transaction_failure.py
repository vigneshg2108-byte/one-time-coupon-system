"""Rollback behaviour: Scenario A (success), B (failure), C (retry after failure)."""
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.database.connection import SessionLocal
from app.models import CouponRedemption, Transaction
from tests.conftest import body, count_rows

pytestmark = pytest.mark.integration
FAIL = {"X-Simulate-Transaction-Failure": "true"}


def test_scenario_a_success_records_both_rows(client):
    assert client.post("/apply-coupon", json=body()).status_code == 201
    assert count_rows(Transaction) == 1 and count_rows(CouponRedemption) == 1


def test_scenario_b_failure_rolls_everything_back(client):
    r = client.post("/apply-coupon", json=body(), headers=FAIL)
    assert r.status_code == 500
    assert r.json() == {
        "success": False,
        "error_code": "TRANSACTION_FAILED",
        "message": "Transaction processing failed; coupon was not consumed",
    }
    # The transaction row was INSERTed before the failure; rollback must have removed it.
    assert count_rows(Transaction) == 0
    assert count_rows(CouponRedemption) == 0


def test_coupon_remains_unused_after_failure(client):
    client.post("/apply-coupon", json=body(), headers=FAIL)
    r = client.post("/validate-coupon", json=body())
    assert r.status_code == 200 and r.json()["valid"] is True


def test_scenario_c_user_can_retry_after_failure(client):
    assert client.post("/apply-coupon", json=body(), headers=FAIL).status_code == 500
    assert client.post("/apply-coupon", json=body(), headers=FAIL).status_code == 500
    r = client.post("/apply-coupon", json=body())
    assert r.status_code == 201
    assert count_rows(Transaction) == 1 and count_rows(CouponRedemption) == 1
    # and now it really is consumed
    assert client.post("/apply-coupon", json=body()).status_code == 409


def test_failure_for_one_user_does_not_affect_another(client):
    assert client.post("/apply-coupon", json=body(user="user-123"), headers=FAIL).status_code == 500
    assert client.post("/apply-coupon", json=body(user="user-456")).status_code == 201
    assert count_rows(Transaction) == 1


def test_redemptions_and_transactions_stay_consistent(client):
    client.post("/apply-coupon", json=body(user="user-123"), headers=FAIL)
    client.post("/apply-coupon", json=body(user="user-123"))
    client.post("/apply-coupon", json=body(user="user-456"), headers=FAIL)
    client.post("/apply-coupon", json=body(user="user-789"))
    with SessionLocal() as s:
        txns = s.scalars(select(Transaction)).all()
        reds = s.scalars(select(CouponRedemption)).all()
        assert len(txns) == len(reds) == 2
        assert {t.id for t in txns} == {r.transaction_id for r in reds}  # 1:1 pairing
        assert all(t.status == "SUCCESS" for t in txns)


def test_failure_header_is_ignored_when_simulation_disabled(client, monkeypatch):
    """Safety: with the flag off (as in production) the header must have no effect."""
    monkeypatch.setattr(get_settings(), "enable_failure_simulation", False)
    assert client.post("/apply-coupon", json=body(), headers=FAIL).status_code == 201


def test_failure_header_is_ignored_in_production(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    assert client.post("/apply-coupon", json=body(), headers=FAIL).status_code == 201
