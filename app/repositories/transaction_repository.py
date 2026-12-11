from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.transaction import Transaction


class TransactionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, transaction: Transaction) -> Transaction:
        """INSERT inside the open DB transaction (flush, no commit)."""
        self._session.add(transaction)
        self._session.flush()
        self._session.refresh(transaction)
        return transaction
