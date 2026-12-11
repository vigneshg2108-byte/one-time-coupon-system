from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_user_id(self, user_id: str, *, for_update: bool = False) -> User | None:
        """Fetch by public id. `for_update=True` -> SELECT ... FOR UPDATE (row lock until commit)."""
        stmt = select(User).where(User.user_id == user_id)
        if for_update:
            stmt = stmt.with_for_update()
        return self._session.execute(stmt).scalar_one_or_none()
