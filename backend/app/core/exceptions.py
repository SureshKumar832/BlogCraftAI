"""Typed application exceptions and FastAPI exception handlers."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base application error carrying HTTP status code and machine-readable code."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        code: str = "app_error",
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found.", code: str = "not_found") -> None:
        super().__init__(message, status.HTTP_404_NOT_FOUND, code)


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Authentication required.", code: str = "unauthorized") -> None:
        super().__init__(message, status.HTTP_401_UNAUTHORIZED, code)


class ForbiddenError(AppError):
    def __init__(self, message: str = "You do not have permission to access this resource.", code: str = "forbidden") -> None:
        super().__init__(message, status.HTTP_403_FORBIDDEN, code)


class ConflictError(AppError):
    def __init__(self, message: str = "Resource conflict.", code: str = "conflict") -> None:
        super().__init__(message, status.HTTP_409_CONFLICT, code)


class RateLimitError(AppError):
    def __init__(self, message: str = "Rate limit exceeded. Please try again shortly.", code: str = "rate_limited") -> None:
        super().__init__(message, status.HTTP_429_TOO_MANY_REQUESTS, code)


class LLMServiceError(AppError):
    def __init__(self, message: str, status_code: int = status.HTTP_502_BAD_GATEWAY, code: str = "llm_error") -> None:
        super().__init__(message, status_code, code)


class ContextOverflowError(LLMServiceError):
    def __init__(self, message: str = "Prompt exceeded model context window.") -> None:
        super().__init__(message, status.HTTP_422_UNPROCESSABLE_ENTITY, "context_overflow")


class LLMConfigurationError(LLMServiceError):
    def __init__(self, message: str = "Groq API is not configured on the server.") -> None:
        super().__init__(message, status.HTTP_503_SERVICE_UNAVAILABLE, "llm_not_configured")


def register_exception_handlers(app: FastAPI) -> None:
    """Attach consistent JSON exception handlers to the FastAPI app."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        body: dict[str, Any] = {
            "success": False,
            "error": {
                "code": exc.code,
                "message": exc.message,
            },
        }
        if exc.details is not None:
            body["error"]["details"] = exc.details
        return JSONResponse(status_code=exc.status_code, content=body)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = []
        for err in exc.errors():
            loc = ".".join(str(x) for x in err.get("loc", []) if x != "body")
            errors.append({"field": loc or "request", "message": err.get("msg", "Invalid value")})
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "success": False,
                "error": {
                    "code": "validation_error",
                    "message": "Request validation failed.",
                    "details": errors,
                },
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "error": {
                    "code": "internal_server_error",
                    "message": "An unexpected error occurred. Please try again.",
                },
            },
        )
