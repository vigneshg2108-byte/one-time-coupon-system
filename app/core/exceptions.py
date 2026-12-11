"""Domain exceptions. Each one carries the HTTP status and a stable machine-readable error code."""
from __future__ import annotations


class AppError(Exception):
    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class CouponNotFoundError(AppError):
    status_code = 404
    error_code = "COUPON_NOT_FOUND"


class UserNotFoundError(AppError):
    status_code = 404
    error_code = "USER_NOT_FOUND"


class CouponInactiveError(AppError):
    status_code = 400
    error_code = "COUPON_INACTIVE"


class UserNotEligibleError(AppError):
    status_code = 400
    error_code = "USER_NOT_ELIGIBLE"


class CouponAlreadyRedeemedError(AppError):
    status_code = 409
    error_code = "COUPON_ALREADY_REDEEMED"


class ConcurrentRedemptionError(AppError):
    """Raised when the database aborts a request because of a lock conflict (e.g. deadlock victim)."""

    status_code = 409
    error_code = "CONCURRENT_REQUEST_CONFLICT"


class TransactionProcessingError(AppError):
    status_code = 500
    error_code = "TRANSACTION_FAILED"
