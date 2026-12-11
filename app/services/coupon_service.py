"""Business logic: validation (read-only) and redemption (transactional).

Both endpoints share `validate()` so the rules live in exactly one place.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    AppError,
    ConcurrentRedemptionError,
    CouponAlreadyRedeemedError,
    CouponInactiveError,
    CouponNotFoundError,
    TransactionProcessingError,
    UserNotEligibleError,
    UserNotFoundError,
)
from app.models.coupon import Coupon
from app.models.redemption import CouponRedemption
from app.models.transaction import Transaction
from app.models.user import User
from app.repositories.coupon_repository import CouponRepository
from app.repositories.redemption_repository import RedemptionRepository
from app.repositories.user_repository import UserRepository
from app.services.redemption_service import RedemptionService
from app.services.transaction_service import TransactionService
from app.utils.db_errors import is_lock_conflict

logger = logging.getLogger(__name__)

TWO_PLACES = Decimal("0.01")
HUNDRED = Decimal("100")


def calculate_discount(amount: Decimal, percentage: Decimal) -> tuple[Decimal, Decimal]:
    """Return (discount, final_amount) using Decimal arithmetic, rounded to 2 places."""
    amount = amount.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    discount = (amount * percentage / HUNDRED).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    discount = min(discount, amount)
    return discount, amount - discount


@dataclass(frozen=True)
class ValidationResult:
    user: User
    coupon: Coupon
    original_amount: Decimal
    discount: Decimal
    final_amount: Decimal


@dataclass(frozen=True)
class AppliedCoupon:
    user: User
    coupon: Coupon
    transaction: Transaction
    redemption: CouponRedemption


class CouponService:
    def __init__(
        self,
        session: Session,
        user_repository: UserRepository,
        coupon_repository: CouponRepository,
        redemption_repository: RedemptionRepository,
        transaction_service: TransactionService,
        redemption_service: RedemptionService,
        use_user_row_lock: bool = True,
    ) -> None:
        self._session = session
        self._users = user_repository
        self._coupons = coupon_repository
        self._redemptions = redemption_repository
        self._transaction_service = transaction_service
        self._redemption_service = redemption_service
        self._use_user_row_lock = use_user_row_lock

    # ------------------------------------------------------------------ validation (read-only)
    def validate(
        self, user_id: str, coupon_code: str, amount: Decimal, *, lock_user: bool = False
    ) -> ValidationResult:
        """Run every check in order. Never writes. `lock_user` only adds a row lock (used by apply)."""
        coupon = self._coupons.get_by_code(coupon_code)
        if coupon is None:
            raise CouponNotFoundError(f"Coupon '{coupon_code}' does not exist")
        if not coupon.is_active:
            raise CouponInactiveError(f"Coupon '{coupon_code}' is not active")

        user = self._users.get_by_user_id(user_id, for_update=lock_user)
        if user is None:
            raise UserNotFoundError(f"User '{user_id}' does not exist")
        if not user.is_active:
            raise UserNotEligibleError(f"User '{user_id}' is not active")
        if not self._coupons.is_user_allowed(coupon.id, user.id):
            raise UserNotEligibleError(f"User '{user_id}' is not eligible for coupon '{coupon_code}'")

        if self._redemptions.exists(user.id, coupon.id):
            raise CouponAlreadyRedeemedError(
                f"User '{user_id}' has already redeemed coupon '{coupon_code}'"
            )

        discount, final = calculate_discount(amount, coupon.discount_percentage)
        return ValidationResult(user, coupon, amount.quantize(TWO_PLACES), discount, final)

    # ------------------------------------------------------------------ redemption (transactional)
    def apply_coupon(self, user_id: str, coupon_code: str, amount: Decimal) -> AppliedCoupon:
        """Validate again, create the transaction and redemption, commit once at the very end.

        Any failure rolls back the whole DB transaction, so nothing is consumed.
        """
        try:
            result = self.validate(user_id, coupon_code, amount, lock_user=self._use_user_row_lock)
            transaction = self._transaction_service.create_and_process(
                result.user, result.coupon, result.original_amount, result.discount, result.final_amount
            )
            redemption = self._redemption_service.redeem(result.user, result.coupon, transaction)
            self._session.commit()
        except AppError:
            self._session.rollback()
            raise
        except DBAPIError as exc:
            self._session.rollback()
            if is_lock_conflict(exc):
                logger.warning("lock_conflict user=%s coupon=%s", user_id, coupon_code)
                raise ConcurrentRedemptionError(
                    "Request conflicted with a concurrent redemption; please retry"
                ) from exc
            logger.exception("database_error_during_apply")
            raise TransactionProcessingError("Database error while applying coupon") from exc
        except Exception as exc:
            self._session.rollback()
            logger.exception("unexpected_error_during_apply")
            raise TransactionProcessingError("Unexpected error while applying coupon") from exc

        logger.info(
            "coupon_redeemed user=%s coupon=%s transaction_id=%s",
            user_id, coupon_code, transaction.id,
        )
        return AppliedCoupon(result.user, result.coupon, transaction, redemption)
