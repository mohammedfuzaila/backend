"""FastAPI application entrypoint preserving Django URL routes, middleware, and rate limiting."""

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app.api.routes import analytics as analytics_router
from app.api.routes import auth as auth_router
from app.api.routes import contact as contact_router
from app.api.routes import media as media_router
from app.api.routes import public as public_router
from app.api.routes import resources as resources_router
from app.api.routes import sections as sections_router
from app.core.config import get_settings
from app.core.rate_limit import limiter

logger = logging.getLogger(__name__)


def _format_validation_errors(exc: RequestValidationError) -> dict[str, list[str]]:
    """Map Pydantic validation failures into flat field-error dicts compatible with DRF 400 responses."""
    formatted: dict[str, list[str]] = {}
    for err in exc.errors():
        loc = [str(part) for part in err.get("loc", ()) if part not in ("body", "query")]
        field_name = ".".join(loc) if loc else "detail"
        formatted.setdefault(field_name, []).append(err.get("msg", "Invalid value."))
    return formatted


def create_app() -> FastAPI:
    """Create and configure the FastAPI application; fails fast if required settings are missing."""
    settings = get_settings()
    cors_origins = settings.cors_origins_list

    fastapi_kwargs: dict[str, Any] = {
        "title": "Fuzail Portfolio API",
        "version": "2.0.0",
        "docs_url": "/docs" if settings.DEBUG else None,
        "redoc_url": None,
    }
    telemetry_disabled = {
        "tracing": False,
        "metrics": False,
        "logs": False,
        "operation_spans": False,
        "auto_configure": False,
    }
    try:
        application = FastAPI(**fastapi_kwargs, telemetry=telemetry_disabled)
    except TypeError:
        application = FastAPI(**fastapi_kwargs)

    # Guard against OTel/instrumentation wrappers that intercept FastAPI.__init__
    # or preloaded older opentelemetry-api modules on hosting runtimes like Render.
    raw_telemetry = getattr(application, "_telemetry", None)
    if isinstance(raw_telemetry, dict):
        raw_telemetry.update(telemetry_disabled)

    native_telemetry = getattr(application, "_native_telemetry", None)
    if native_telemetry is not None:
        native_cfg = getattr(native_telemetry, "config", None)
        if isinstance(native_cfg, dict):
            native_cfg.update(telemetry_disabled)
        native_telemetry.enabled = lambda: False

    application.state.limiter = limiter

    @application.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": f"Request was throttled. {exc.detail}"},
        )

    @application.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        content = exc.detail if isinstance(exc.detail, dict) else {"detail": exc.detail}
        return JSONResponse(
            status_code=exc.status_code,
            content=content,
            headers=exc.headers,
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        if not request.url.path.startswith("/api/auth/"):
            logger.debug("Validation error on %s", request.url.path)
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=_format_validation_errors(exc),
        )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=[
            "accept",
            "accept-encoding",
            "authorization",
            "content-type",
            "dnt",
            "origin",
            "user-agent",
            "x-csrftoken",
            "x-requested-with",
        ],
    )

    application.include_router(public_router.router)
    application.include_router(auth_router.router)
    application.include_router(sections_router.router)
    application.include_router(resources_router.router)
    application.include_router(contact_router.router)
    application.include_router(analytics_router.router)
    application.include_router(media_router.router)
    return application


app = create_app()
