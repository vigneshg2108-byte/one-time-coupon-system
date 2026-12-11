"""POST /validate-coupon (MySQL integration)."""
import pytest

from app.models import CouponRedemption, Transaction
from tests.conftest import body, count_rows

pytestmark = pytest.mark.integration


def test_valid_coupon(client):
    r = client.post("/validate-coupon", json=body())
    assert r.status_code == 200
    assert r.json() == {"valid": True, "original_amount": 1000, "discount": 1000, "final_amount": 0}


def test_discount_is_100_percent_with_decimals(client):
    r = client.post("/validate-coupon", json=body(amount=99.99))
    assert r.status_code == 200
    assert r.json() == {"valid": True, "original_amount": 99.99, "discount": 99.99, "final_amount": 0}


def test_coupon_code_is_case_insensitive_and_trimmed(client):
    r = client.post("/validate-coupon", json=body(code="  welcome100 "))
    assert r.status_code == 200 and r.json()["valid"] is True


def test_nonexistent_coupon(client):
    r = client.post("/validate-coupon", json=body(code="DOESNOTEXIST"))
    assert r.status_code == 404
    assert r.json()["valid"] is False and r.json()["error_code"] == "COUPON_NOT_FOUND"


def test_inactive_coupon(client):
    r = client.post("/validate-coupon", json=body(code="EXPIRED100"))
    assert r.status_code == 400
    assert r.json()["error_code"] == "COUPON_INACTIVE"


def test_already_used_coupon(client):
    assert client.post("/apply-coupon", json=body()).status_code == 201
    r = client.post("/validate-coupon", json=body())
    assert r.status_code == 409
    assert r.json() == {
        "valid": False,
        "error_code": "COUPON_ALREADY_REDEEMED",
        "message": "User 'user-123' has already redeemed coupon 'WELCOME100'",
    }


def test_already_used_by_one_user_does_not_affect_another(client):
    client.post("/apply-coupon", json=body(user="user-123"))
    assert client.post("/validate-coupon", json=body(user="user-456")).status_code == 200


def test_unknown_user(client):
    r = client.post("/validate-coupon", json=body(user="ghost"))
    assert r.status_code == 404 and r.json()["error_code"] == "USER_NOT_FOUND"


def test_inactive_user_is_not_eligible(client):
    r = client.post("/validate-coupon", json=body(user="user-inactive"))
    assert r.status_code == 400 and r.json()["error_code"] == "USER_NOT_ELIGIBLE"


def test_restricted_coupon_allowed_and_blocked_user(client):
    assert client.post("/validate-coupon", json=body(user="user-123", code="VIP100")).status_code == 200
    r = client.post("/validate-coupon", json=body(user="user-456", code="VIP100"))
    assert r.status_code == 400 and r.json()["error_code"] == "USER_NOT_ELIGIBLE"


def test_validate_is_read_only(client):
    for _ in range(3):
        assert client.post("/validate-coupon", json=body()).status_code == 200
    assert count_rows(Transaction) == 0
    assert count_rows(CouponRedemption) == 0
    # ...and the coupon can still be applied afterwards
    assert client.post("/apply-coupon", json=body()).status_code == 201


@pytest.mark.parametrize(
    "payload",
    [
        {"user_id": "user-123", "coupon_code": "WELCOME100", "amount": 0},
        {"user_id": "user-123", "coupon_code": "WELCOME100", "amount": -5},
        {"user_id": "user-123", "coupon_code": "WELCOME100", "amount": 10.123},
        {"user_id": "user-123", "coupon_code": "WELCOME100", "amount": "abc"},
        {"user_id": "user-123", "coupon_code": "WELCOME100"},
        {"user_id": "", "coupon_code": "WELCOME100", "amount": 10},
        {"user_id": "user-123", "coupon_code": "   ", "amount": 10},
        {},
    ],
)
def test_invalid_input_returns_422(client, payload):
    r = client.post("/validate-coupon", json=payload)
    assert r.status_code == 422
    assert r.json()["valid"] is False and r.json()["error_code"] == "INVALID_INPUT"
