"""FastAPI application factory."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response, status
from sqlalchemy import text

from app.api.routes.coupon_routes import router as coupon_router
from app.core.config import get_settings
from app.core.logging_config import setup_logging
from app.database.connection import engine
from app.utils.response_handler import register_exception_handlers

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    settings = get_settings()
    logger.info(
        "starting env=%s db=%s@%s:%s failure_simulation=%s user_row_lock=%s",
        settings.environment, settings.db_name, settings.db_host, settings.db_port,
        settings.failure_simulation_allowed, settings.enable_user_row_lock,
    )
    yield
    engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description=(
            "One-time coupon redemption API. A coupon gives a 100% discount and can be redeemed "
            "once per user, safely under concurrent requests (MySQL UNIQUE constraint)."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    register_exception_handlers(app)
    app.include_router(coupon_router)

    @app.get("/health", tags=["Health"], summary="Liveness + database check")
    def health(response: Response) -> dict[str, str]:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            logger.exception("health_check_failed")
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "degraded", "database": "down"}
        return {"status": "ok", "database": "up"}

    return app


app = create_app()
