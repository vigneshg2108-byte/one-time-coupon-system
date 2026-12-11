"""FastAPI dependency wiring: one session + one service graph per request."""
from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.connection import get_db
from app.repositories.coupon_repository import CouponRepository
from app.repositories.redemption_repository import RedemptionRepository
from app.repositories.transaction_repository import TransactionRepository
from app.repositories.user_repository import UserRepository
from app.services.coupon_service import CouponService
from app.services.redemption_service import RedemptionService
from app.services.transaction_service import (
    DefaultPaymentProcessor,
    FailingPaymentProcessor,
    TransactionService,
    PaymentProcessor,
)

SIMULATE_FAILURE_HEADER = "X-Simulate-Transaction-Failure"


def get_payment_processor(request: Request) -> PaymentProcessor:
    """Failure simulation only works when explicitly enabled and never in production."""
    settings = get_settings()
    wants_failure = request.headers.get(SIMULATE_FAILURE_HEADER, "").strip().lower() == "true"
    if wants_failure and settings.failure_simulation_allowed:
        return FailingPaymentProcessor()
    return DefaultPaymentProcessor()


def get_coupon_service(
    session: Session = Depends(get_db),
    processor: PaymentProcessor = Depends(get_payment_processor),
) -> CouponService:
    return CouponService(
        session=session,
        user_repository=UserRepository(session),
        coupon_repository=CouponRepository(session),
        redemption_repository=RedemptionRepository(session),
        transaction_service=TransactionService(TransactionRepository(session), processor),
        redemption_service=RedemptionService(RedemptionRepository(session)),
        use_user_row_lock=get_settings().enable_user_row_lock,
    )
