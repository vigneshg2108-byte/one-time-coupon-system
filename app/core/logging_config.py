"""Central logging setup."""
from __future__ import annotations

import logging

from app.core.config import get_settings


def setup_logging() -> None:
    logging.basicConfig(
        level=get_settings().log_level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )
