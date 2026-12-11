from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import MYSQL_TABLE_ARGS, Base
from app.models.coupon import Coupon
from app.models.transaction import Transaction
from app.models.user import User


class CouponRedemption(Base):
    """One row == "this user has consumed this coupon".

    UNIQUE(user_id, coupon_id) is the database-level guarantee that a user can redeem a coupon once,
    no matter how many requests race each other.
    """

    __tablename__ = "coupon_redemptions"
    __table_args__ = (
        UniqueConstraint("user_id", "coupon_id", name="uq_redemption_user_coupon"),
        UniqueConstraint("transaction_id", name="uq_redemption_transaction"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    coupon_id: Mapped[int] = mapped_column(Integer, ForeignKey("coupons.id"), nullable=False, index=True)
    transaction_id: Mapped[int] = mapped_column(Integer, ForeignKey("transactions.id"), nullable=False)
    redeemed_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    user: Mapped[User] = relationship("User")
    coupon: Mapped[Coupon] = relationship("Coupon")
    transaction: Mapped[Transaction] = relationship("Transaction")
