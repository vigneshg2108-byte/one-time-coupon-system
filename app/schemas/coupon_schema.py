"""Request / response models for the coupon endpoints."""
from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator


def _money_to_json(value: Decimal) -> int | float:
    """Render money as a JSON number (1000 not "1000.00"). Values have <= 12 digits so this is exact."""
    return int(value) if value == value.to_integral_value() else float(value)


# Money is Decimal everywhere in the application; only the final JSON rendering becomes a number.
Money = Annotated[Decimal, PlainSerializer(_money_to_json, return_type=int | float, when_used="json")]


class CouponRequest(BaseModel):
    """Body shared by /validate-coupon and /apply-coupon."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        json_schema_extra={
            "example": {"user_id": "user-123", "coupon_code": "WELCOME100", "amount": 1000}
        },
    )

    user_id: str = Field(min_length=1, max_length=64, description="Public user id, e.g. 'user-123'")
    coupon_code: str = Field(
        min_length=1, max_length=64, description="Coupon code (case-insensitive)"
    )
    amount: Decimal = Field(
        gt=0, max_digits=12, decimal_places=2, description="Order amount, max 2 decimal places"
    )

    @field_validator("coupon_code")
    @classmethod
    def normalise_code(cls, value: str) -> str:
        return value.upper()


class ValidateCouponResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {"valid": True, "original_amount": 1000, "discount": 1000, "final_amount": 0}
        }
    )

    valid: bool = True
    original_amount: Money
    discount: Money
    final_amount: Money
