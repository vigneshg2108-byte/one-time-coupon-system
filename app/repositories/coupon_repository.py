from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.coupon import Coupon
from app.models.coupon_allowed_user import CouponAllowedUser


class CouponRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_code(self, coupon_code: str) -> Coupon | None:
        stmt = select(Coupon).where(Coupon.coupon_code == coupon_code)
        return self._session.execute(stmt).scalar_one_or_none()

    def is_user_allowed(self, coupon_id: int, user_pk: int) -> bool:
        """No allow-list rows -> open to everyone. Otherwise the user must be on the list."""
        total = self._session.execute(
            select(func.count()).select_from(CouponAllowedUser).where(
                CouponAllowedUser.coupon_id == coupon_id
            )
        ).scalar_one()
        if total == 0:
            return True
        listed = self._session.execute(
            select(func.count()).select_from(CouponAllowedUser).where(
                CouponAllowedUser.coupon_id == coupon_id, CouponAllowedUser.user_id == user_pk
            )
        ).scalar_one()
        return listed > 0
