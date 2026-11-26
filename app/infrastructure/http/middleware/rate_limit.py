"""Edge rate limiting; Redis-backed when configured, fail-open otherwise."""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.application.ports.rate_limiter import RateLimiter
from app.domain.shared.errors import Error
from app.infrastructure.http.exception_handlers.mapping import error_body
from app.infrastructure.observability.metrics import Metrics

AUTH_PREFIX = "/auth/"
SKIPPED_PATHS = {"/health", "/ready", "/metrics", "/docs", "/redoc", "/openapi.json"}
PREFIX = "rl:v1:"


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app: object,
        general_limiter: RateLimiter,
        auth_limiter: RateLimiter,
        metrics: Metrics,
    ) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._general = general_limiter
        self._auth = auth_limiter
        self._metrics = metrics

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint):
        path = request.url.path

        if path in SKIPPED_PATHS or not path.startswith("/"):
            return await call_next(request)

        client = request.client.host if request.client else "unknown"
        is_auth = path.startswith(AUTH_PREFIX)
        limiter = self._auth if is_auth else self._general
        decision = await limiter.hit(f"{'auth' if is_auth else 'api'}:{client}")

        if not decision.allowed:
            self._metrics.rate_limited()
            return JSONResponse(
                status_code=429,
                content=error_body(
                    Error(
                        type="rate_limited",
                        message="Too many requests; slow down",
                    )
                ),
                headers={
                    "Retry-After": str(decision.retry_after_seconds),
                    "X-RateLimit-Limit": str(decision.limit),
                    "X-RateLimit-Remaining": "0",
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(decision.limit)
        response.headers["X-RateLimit-Remaining"] = str(decision.remaining)
        return response
