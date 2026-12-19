"""Thread-safe sliding-window API rate limiter."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.config import get_settings
from app.core.exceptions import RateLimitError


class InMemoryRateLimiter:
    """Sliding-window rate limiter keyed by client IP or user ID.

    For multi-replica production deployments, configure Redis-backed limiting
    at the reverse proxy / API gateway layer or swap this dependency.
    """

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise RateLimitError(
                    f"Rate limit exceeded ({limit} requests per {window_seconds}s). Please wait and retry."
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = InMemoryRateLimiter()


def enforce_rate_limit(request: Request, limit: int | None = None, scope: str = "global") -> None:
    """Enforce per-client sliding-window rate limit."""
    settings = get_settings()
    if settings.environment == "test":
        return
    effective_limit = limit or settings.rate_limit_requests_per_minute
    client_host = request.client.host if request.client else "unknown"
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        client_host = forwarded.split(",")[0].strip()
    rate_limiter.check(f"{scope}:{client_host}", limit=effective_limit, window_seconds=60)
