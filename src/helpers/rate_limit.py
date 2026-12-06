import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


class InMemoryRateLimitMiddleware(BaseHTTPMiddleware):
    """Simple sliding-window rate limiter keyed by API key or client IP."""

    def __init__(self, app, max_requests: int = 120, window_seconds: int = 60, enabled: bool = True):
        super().__init__(app)
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1, window_seconds)
        self.enabled = enabled
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        if not self.enabled or request.url.path in ("/api/v1/health", "/api/v1/ready", "/docs", "/openapi.json"):
            return await call_next(request)

        api_key = request.headers.get("x-api-key") or request.headers.get("authorization")
        client_ip = request.client.host if request.client else "unknown"
        bucket_key = api_key if api_key else f"ip:{client_ip}"

        now = time.monotonic()
        cutoff = now - self.window_seconds
        timestamps = self._buckets[bucket_key]

        while timestamps and timestamps[0] < cutoff:
            timestamps.popleft()

        if len(timestamps) >= self.max_requests:
            retry_after = max(1, int(self.window_seconds - (now - timestamps[0])))
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(retry_after)},
                content={
                    "signal": "rate_limit_exceeded",
                    "message": f"Rate limit exceeded. Try again in {retry_after} seconds.",
                },
            )

        timestamps.append(now)
        return await call_next(request)
