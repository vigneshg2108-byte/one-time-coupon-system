"""Import every model so Base.metadata knows all tables."""
from app.models.coupon import Coupon
from app.models.coupon_allowed_user import CouponAllowedUser
from app.models.redemption import CouponRedemption
from app.models.transaction import Transaction
from app.models.user import User

__all__ = ["Coupon", "CouponAllowedUser", "CouponRedemption", "Transaction", "User"]
