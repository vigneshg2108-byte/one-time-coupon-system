"""Records that a user consumed a coupon."""
from __future__ import annotations

import logging

from sqlalchemy.exc import IntegrityError

from app.core.exceptions import CouponAlreadyRedeemedError
from app.models.coupon import Coupon
from app.models.redemption import CouponRedemption
from app.models.transaction import Transaction
from app.models.user import User
from app.repositories.redemption_repository import RedemptionRepository
from app.utils.db_errors import is_duplicate_entry

logger = logging.getLogger(__name__)


class RedemptionService:
    def __init__(self, repository: RedemptionRepository) -> None:
        self._repository = repository

    def redeem(self, user: User, coupon: Coupon, transaction: Transaction) -> CouponRedemption:
        """INSERT the redemption row. The UNIQUE(user_id, coupon_id) key decides races.

        A duplicate-key error means another request already consumed the coupon -> 409.
        """
        # Read these BEFORE the INSERT: after a failed flush the session is expired and any
        # attribute access would raise PendingRollbackError.
        public_user_id, coupon_code = user.user_id, coupon.coupon_code
        redemption = CouponRedemption(
            user_id=user.id, coupon_id=coupon.id, transaction_id=transaction.id
        )
        try:
            return self._repository.add(redemption)
        except IntegrityError as exc:
            if is_duplicate_entry(exc):
                logger.info("duplicate_redemption_blocked user=%s coupon=%s", public_user_id, coupon_code)
                raise CouponAlreadyRedeemedError(
                    f"User '{public_user_id}' has already redeemed coupon '{coupon_code}'"
                ) from exc
            raise
