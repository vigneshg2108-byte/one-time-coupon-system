"""Creates and processes the transaction record for a redemption."""
from __future__ import annotations

import logging
from decimal import Decimal
from typing import Protocol

from app.core.exceptions import AppError, TransactionProcessingError
from app.models.coupon import Coupon
from app.models.transaction import STATUS_PENDING, STATUS_SUCCESS, Transaction
from app.models.user import User
from app.repositories.transaction_repository import TransactionRepository

logger = logging.getLogger(__name__)


class PaymentProcessor(Protocol):
    """Anything that can 'process' a transaction. Swap it to simulate failures in tests."""

    def process(self, transaction: Transaction) -> None: ...


class DefaultPaymentProcessor:
    """Always succeeds. (A 100% discount needs no real payment gateway.)"""

    def process(self, transaction: Transaction) -> None:
        return None


class FailingPaymentProcessor:
    """Failure simulation: raises after the transaction row has already been INSERTed."""

    def process(self, transaction: Transaction) -> None:
        raise RuntimeError("Simulated transaction processing failure")


class TransactionService:
    def __init__(
        self, repository: TransactionRepository, processor: PaymentProcessor | None = None
    ) -> None:
        self._repository = repository
        self._processor: PaymentProcessor = processor or DefaultPaymentProcessor()

    def create_and_process(
        self, user: User, coupon: Coupon, original: Decimal, discount: Decimal, final: Decimal
    ) -> Transaction:
        """INSERT the row as PENDING, run the processor, then mark it SUCCESS.

        Nothing is committed here: if the processor raises, the caller rolls back and the PENDING
        row disappears with the rest of the DB transaction.
        """
        transaction = self._repository.add(
            Transaction(
                user_id=user.id,
                coupon_id=coupon.id,
                original_amount=original,
                discount_amount=discount,
                final_amount=final,
                status=STATUS_PENDING,
            )
        )
        try:
            self._processor.process(transaction)
        except AppError:
            raise
        except Exception as exc:
            logger.error("transaction_processing_failed user=%s coupon=%s", user.user_id, coupon.coupon_code)
            raise TransactionProcessingError("Transaction processing failed; coupon was not consumed") from exc

        transaction.status = STATUS_SUCCESS
        return transaction
