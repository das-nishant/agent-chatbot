import logging
import time
from collections import defaultdict, deque
from threading import Lock

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import settings

logger = logging.getLogger("agent_project.rate_limit")


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Per-IP rate limiter using optional Redis or an in-memory sliding window."""

    def __init__(self, app, window_seconds: int = 60) -> None:
        super().__init__(app)
        self._window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()
        self._redis_client = None
        self._redis_url_cached: str | None = None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def _get_redis(self):
        redis_url = (settings.redis_url or "").strip() or None
        if not redis_url:
            return None
        if self._redis_client is not None and self._redis_url_cached == redis_url:
            return self._redis_client
        try:
            import redis.asyncio as aioredis

            self._redis_client = aioredis.from_url(redis_url, decode_responses=True)
            self._redis_url_cached = redis_url
            return self._redis_client
        except Exception as exc:
            logger.debug("Redis rate limit init skipped: %s", exc)
            return None

    async def _check_redis(self, client_ip: str, limit: int) -> tuple[bool, int, int] | None:
        client = self._get_redis()
        if client is None:
            return None
        try:
            bucket_id = int(time.time() // self._window_seconds)
            key = f"ratelimit:{client_ip}:{bucket_id}"
            count = await client.incr(key)
            if count == 1:
                await client.expire(key, self._window_seconds)
            if count > limit:
                ttl = await client.ttl(key)
                retry_after = max(1, int(ttl if ttl and ttl > 0 else self._window_seconds))
                return False, 0, retry_after
            return True, max(0, limit - count), 0
        except Exception as exc:
            logger.debug("Redis rate limit unavailable, falling back to memory: %s", exc)
            return None

    def _check_memory(self, client_ip: str, limit: int) -> tuple[bool, int, int]:
        now = time.monotonic()
        cutoff = now - self._window_seconds
        with self._lock:
            bucket = self._hits[client_ip]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(self._window_seconds - (now - bucket[0])))
                return False, 0, retry_after
            bucket.append(now)
            return True, max(0, limit - len(bucket)), 0

    async def dispatch(self, request: Request, call_next) -> Response:
        limit = settings.rate_limit_per_minute
        path = request.url.path
        if limit <= 0 or not path.startswith(settings.api_prefix):
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        redis_result = await self._check_redis(client_ip, limit)
        allowed, remaining, retry_after = (
            redis_result if redis_result is not None else self._check_memory(client_ip, limit)
        )

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please try again shortly."},
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
