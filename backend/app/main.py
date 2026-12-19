"""FastAPI application entrypoint for BlogCraft AI."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import auth, blogs, editing, export, generation, settings as settings_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.db.session import engine, init_db
from app.services.model_registry import model_registry

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cfg = get_settings()
    configure_logging(cfg.log_level, json_logs=cfg.is_production)
    logger.info(
        "Starting %s v%s (env=%s, executor=%s, model=%s)",
        cfg.app_name,
        cfg.app_version,
        cfg.environment,
        cfg.generation_executor,
        cfg.groq_model,
    )
    # In local SQLite development, ensure tables exist automatically if migrations weren't run yet.
    if cfg.database_url.startswith("sqlite") and cfg.environment != "production":
        init_db()
    yield
    logger.info("Shutting down %s.", cfg.app_name)


def create_app() -> FastAPI:
    cfg = get_settings()
    app = FastAPI(
        title=f"{cfg.app_name} API",
        description="Multi-agent AI Blog Writing platform powered by FastAPI, PostgreSQL, and Groq.",
        version=cfg.app_version,
        lifespan=lifespan,
        docs_url="/docs" if cfg.environment != "production" else "/api/docs",
        redoc_url="/redoc" if cfg.environment != "production" else None,
    )

    # Strict CORS configuration
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )

    # Baseline security headers
    @app.middleware("http")
    async def add_security_headers(request: Request, call_next) -> Response:
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if cfg.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    register_exception_handlers(app)

    # Health check endpoint (non-sensitive status only)
    @app.get("/health", tags=["Health"])
    async def health_check() -> dict:
        db_ok = True
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            db_ok = False

        active_model = model_registry.get()
        return {
            "status": "ok" if db_ok else "degraded",
            "service": cfg.app_name,
            "version": cfg.app_version,
            "environment": cfg.environment,
            "database": "connected" if db_ok else "unreachable",
            "groq_configured": cfg.groq_configured,
            "default_model": active_model.id,
            "generation_executor": cfg.generation_executor,
            "web_search_enabled": cfg.search_provider != "none" and bool(cfg.search_api_key),
        }

    @app.get("/", tags=["Health"])
    async def root() -> dict:
        return {"service": cfg.app_name, "version": cfg.app_version, "docs": "/docs"}

    # Mount API routers
    app.include_router(auth.router)
    app.include_router(blogs.router)
    app.include_router(generation.router)
    app.include_router(editing.router)
    app.include_router(export.router)
    app.include_router(settings_router.router)

    return app


app = create_app()
