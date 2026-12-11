"""Helpers to read MySQL error codes out of SQLAlchemy exceptions."""
from __future__ import annotations

from sqlalchemy.exc import DBAPIError

MYSQL_DUPLICATE_ENTRY = 1062
MYSQL_LOCK_WAIT_TIMEOUT = 1205
MYSQL_DEADLOCK = 1213


def mysql_error_code(exc: DBAPIError) -> int | None:
    args = getattr(exc.orig, "args", ())
    return args[0] if args and isinstance(args[0], int) else None


def is_duplicate_entry(exc: DBAPIError) -> bool:
    return mysql_error_code(exc) == MYSQL_DUPLICATE_ENTRY


def is_lock_conflict(exc: DBAPIError) -> bool:
    return mysql_error_code(exc) in {MYSQL_DEADLOCK, MYSQL_LOCK_WAIT_TIMEOUT}
