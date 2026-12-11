"""Error bodies. /validate-coupon errors use `valid: false`; /apply-coupon errors use `success: false`."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ValidateErrorResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "valid": False,
                "error_code": "COUPON_NOT_FOUND",
                "message": "Coupon 'NOPE' does not exist",
            }
        }
    )

    valid: bool = False
    error_code: str
    message: str


class ApplyErrorResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": False,
                "error_code": "COUPON_ALREADY_REDEEMED",
                "message": "User 'user-123' has already redeemed coupon 'WELCOME100'",
            }
        }
    )

    success: bool = False
    error_code: str
    message: str
