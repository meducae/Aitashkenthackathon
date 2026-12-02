"""Application factory: `uvicorn xray.app:app` (or `xray serve`)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from xray import __version__
from xray.app_modules import load_job_handlers, load_routers
from xray.core.db import get_engine
from xray.core.errors import install_error_handlers
from xray.core.logging import configure_logging
from xray.core.middleware import RequestContextMiddleware, StreamingBodyLimitMiddleware
from xray.modules.iam.service import sync_roles
from xray.modules.ops.router import health_router
from xray.settings import Settings, get_settings

log = logging.getLogger("xray.app")
API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_format)
    if settings.env == "prod":
        settings.require_pseudonym_key()
        if not settings.cookie_secure:
            raise RuntimeError("XRAY_COOKIE_SECURE must be true in production")
        from xray.modules.analyst.config import check_production_config

        check_production_config()  # recorded model replay is a development tool only

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        with get_engine().begin() as conn:
            sync_roles(conn)
        load_job_handlers()
        yield

    app = FastAPI(
        title="Narxlar skriningi API",
        version=__version__,
        description="Market surveillance and competition-screening API. All analytical values are computed from "
        "the current analytical snapshot; see docs/architecture.",
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs" if settings.env != "prod" else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    # Added first, so it runs inside the request context: its 413 carries the request id and security headers.
    app.add_middleware(StreamingBodyLimitMiddleware, max_body_bytes=settings.max_upload_mb * 1024 * 1024)
    app.add_middleware(RequestContextMiddleware, max_body_bytes=settings.max_upload_mb * 1024 * 1024)
    if settings.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.allowed_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
            expose_headers=["X-Request-ID", "Content-Disposition"],
            max_age=600,
        )
    install_error_handlers(app)
    app.include_router(health_router)
    for router in load_routers(settings.env):
        app.include_router(router, prefix=API_PREFIX)
    return app


def __getattr__(name: str):  # lazy module attribute so importing xray.app does not configure logging in tests
    if name == "app":
        return create_app()
    raise AttributeError(name)
