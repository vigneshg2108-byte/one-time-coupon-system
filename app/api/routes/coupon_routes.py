from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.dependencies import get_coupon_service
from app.schemas.coupon_schema import CouponRequest, ValidateCouponResponse
from app.schemas.response_schema import ApplyErrorResponse, ValidateErrorResponse
from app.schemas.transaction_schema import ApplyCouponResponse, TransactionDetails
from app.services.coupon_service import CouponService

router = APIRouter(tags=["Coupons"])


def _errors(model: type, flag: dict, rows: dict[int, tuple[str, str]]) -> dict:
    """Build OpenAPI `responses` with an example body per status code."""
    return {
        code: {
            "model": model,
            "description": desc,
            "content": {
                "application/json": {"example": {**flag, "error_code": err, "message": desc}}
            },
        }
        for code, (err, desc) in rows.items()
    }


VALIDATE_ERRORS = _errors(
    ValidateErrorResponse,
    {"valid": False},
    {
        400: ("COUPON_INACTIVE", "Coupon is inactive, or the user is not eligible (USER_NOT_ELIGIBLE)"),
        404: ("COUPON_NOT_FOUND", "Coupon or user does not exist (COUPON_NOT_FOUND / USER_NOT_FOUND)"),
        409: ("COUPON_ALREADY_REDEEMED", "User has already redeemed this coupon"),
        422: ("INVALID_INPUT", "Request body failed validation"),
    },
)

APPLY_ERRORS = _errors(
    ApplyErrorResponse,
    {"success": False},
    {
        400: ("COUPON_INACTIVE", "Coupon is inactive, or the user is not eligible (USER_NOT_ELIGIBLE)"),
        404: ("COUPON_NOT_FOUND", "Coupon or user does not exist (COUPON_NOT_FOUND / USER_NOT_FOUND)"),
        409: (
            "COUPON_ALREADY_REDEEMED",
            "Already redeemed, or lost a concurrent race (COUPON_ALREADY_REDEEMED / CONCURRENT_REQUEST_CONFLICT)",
        ),
        422: ("INVALID_INPUT", "Request body failed validation"),
        500: ("TRANSACTION_FAILED", "Transaction processing failed; everything was rolled back"),
    },
)


@router.post(
    "/validate-coupon",
    response_model=ValidateCouponResponse,
    summary="Validate a coupon (read-only)",
    description=(
        "Checks that the coupon exists and is active, that the user exists and is eligible, and that "
        "the user has not already redeemed it. Calculates the discount. **Never modifies any data.**"
    ),
    responses=VALIDATE_ERRORS,
)
def validate_coupon(
    payload: CouponRequest, service: CouponService = Depends(get_coupon_service)
) -> ValidateCouponResponse:
    result = service.validate(payload.user_id, payload.coupon_code, payload.amount)
    return ValidateCouponResponse(
        valid=True,
        original_amount=result.original_amount,
        discount=result.discount,
        final_amount=result.final_amount,
    )


@router.post(
    "/apply-coupon",
    response_model=ApplyCouponResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Apply (redeem) a coupon",
    description=(
        "Re-validates, then in ONE database transaction creates the transaction record and the "
        "redemption record. Any failure rolls everything back and the coupon stays unused. Under "
        "concurrent requests for the same user + coupon exactly one succeeds; the rest get 409."
    ),
    responses=APPLY_ERRORS,
)
def apply_coupon(
    payload: CouponRequest, service: CouponService = Depends(get_coupon_service)
) -> ApplyCouponResponse:
    applied = service.apply_coupon(payload.user_id, payload.coupon_code, payload.amount)
    txn = applied.transaction
    return ApplyCouponResponse(
        transaction=TransactionDetails(
            transaction_id=txn.id,
            user_id=applied.user.user_id,
            coupon_code=applied.coupon.coupon_code,
            original_amount=txn.original_amount,
            discount=txn.discount_amount,
            final_amount=txn.final_amount,
            status=txn.status,
            created_at=txn.created_at,
            redeemed_at=applied.redemption.redeemed_at,
        )
    )
