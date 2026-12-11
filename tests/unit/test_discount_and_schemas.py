"""Pure unit tests: no database needed."""
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.coupon_schema import CouponRequest, ValidateCouponResponse
from app.services.coupon_service import calculate_discount

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "amount, pct, discount, final",
    [
        ("1000", "100", "1000.00", "0.00"),
        ("0.01", "100", "0.01", "0.00"),
        ("99.99", "100", "99.99", "0.00"),
        ("1000", "50", "500.00", "500.00"),
        ("10.05", "33.33", "3.35", "6.70"),
        ("999999999.99", "100", "999999999.99", "0.00"),
    ],
)
def test_calculate_discount_uses_exact_decimals(amount, pct, discount, final):
    d, f = calculate_discount(Decimal(amount), Decimal(pct))
    assert (d, f) == (Decimal(discount), Decimal(final))
    assert isinstance(d, Decimal) and isinstance(f, Decimal)


def test_request_is_trimmed_and_code_uppercased():
    r = CouponRequest(user_id="  user-1 ", coupon_code=" welcome100 ", amount="10")
    assert (r.user_id, r.coupon_code, r.amount) == ("user-1", "WELCOME100", Decimal("10"))


@pytest.mark.parametrize("amount", [0, -1, "1.234", "abc", None, "NaN", "Infinity"])
def test_bad_amounts_rejected(amount):
    with pytest.raises(ValidationError):
        CouponRequest(user_id="u", coupon_code="C", amount=amount)


def test_response_serialises_money_as_json_numbers():
    resp = ValidateCouponResponse(original_amount=Decimal("1000.00"), discount=Decimal("1000.00"), final_amount=Decimal("0.00"))
    assert resp.model_dump_json() == '{"valid":true,"original_amount":1000,"discount":1000,"final_amount":0}'
    resp = ValidateCouponResponse(original_amount=Decimal("12.50"), discount=Decimal("12.50"), final_amount=Decimal("0.00"))
    assert '"original_amount":12.5' in resp.model_dump_json()
