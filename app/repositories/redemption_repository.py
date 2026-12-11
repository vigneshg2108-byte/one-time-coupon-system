from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.redemption import CouponRedemption


class RedemptionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def exists(self, user_pk: int, coupon_id: int) -> bool:
        stmt = select(CouponRedemption.id).where(
            CouponRedemption.user_id == user_pk, CouponRedemption.coupon_id == coupon_id
        )
        return self._session.execute(stmt).first() is not None

    def add(self, redemption: CouponRedemption) -> CouponRedemption:
        """INSERT inside the open DB transaction. May raise IntegrityError (duplicate key)."""
        self._session.add(redemption)
        self._session.flush()
        self._session.refresh(redemption)
        return redemption
