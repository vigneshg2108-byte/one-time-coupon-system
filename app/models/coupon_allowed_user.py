from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import MYSQL_TABLE_ARGS, Base

if TYPE_CHECKING:
    from app.models.coupon import Coupon


class CouponAllowedUser(Base):
    """Optional allow-list. A coupon with no rows here is open to every active user."""

    __tablename__ = "coupon_allowed_users"
    __table_args__ = (
        UniqueConstraint("coupon_id", "user_id", name="uq_allowed_coupon_user"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    coupon_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("coupons.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    coupon: Mapped["Coupon"] = relationship("Coupon", back_populates="allowed_users")

