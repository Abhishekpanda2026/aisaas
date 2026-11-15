"""
FastAPI application entry point.

Configures:
- Application lifecycle
- Centralized exception handlers
- CORS middleware
- API v1 routes (/api/v1/)
- Health check endpoint (GET /health) with DB ping
"""

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.router import api_v1_router
from app.core.config import settings
from app.core.database import get_db
from app.integrations.llm.exceptions import redact_secrets
from app.utils.exceptions import AppException

logger = logging.getLogger("app.health")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup and shutdown events."""
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    debug=bool(settings.DEBUG and settings.ENVIRONMENT != "production"),
    docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
    lifespan=lifespan,
)

# ── CORS ─────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Exception handlers ────────────────────────────────────────────────


@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    """Handle custom application exceptions with structured error responses."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": exc.code},
    )


# ── Health check ──────────────────────────────────────────────────────


@app.get("/health", tags=["Health"], response_model=None)
async def health_check(
    db: AsyncSession = Depends(get_db),
) -> JSONResponse | dict[str, str]:
    """Health check endpoint that verifies server and database connectivity."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        try:
            await db.rollback()
        except Exception:
            pass
        logger.error(
            "Database health check failed: %s",
            redact_secrets(f"{type(exc).__name__}: {exc}"),
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "degraded",
                "app": settings.APP_NAME,
                "database": "unavailable",
            },
        )

    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "database": "connected",
    }


# ── Mount API v1 ──────────────────────────────────────────────────────

app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)
