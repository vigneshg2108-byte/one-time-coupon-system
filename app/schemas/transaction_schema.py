from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.coupon_schema import Money


class TransactionDetails(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "transaction_id": 1,
                "user_id": "user-123",
                "coupon_code": "WELCOME100",
                "original_amount": 1000,
                "discount": 1000,
                "final_amount": 0,
                "status": "SUCCESS",
                "created_at": "2026-12-11T10:30:00",
                "redeemed_at": "2026-12-11T10:30:00",
            }
        }
    )

    transaction_id: int
    user_id: str
    coupon_code: str
    original_amount: Money
    discount: Money
    final_amount: Money
    status: str
    created_at: datetime
    redeemed_at: datetime


class ApplyCouponResponse(BaseModel):
    success: bool = True
    message: str = "Coupon applied successfully"
    transaction: TransactionDetails
