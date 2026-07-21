"""Small application-side abuse guard; ingress limits remain a production control."""

import ipaddress
import threading
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse


class FixedWindowLimiter:
    def __init__(self, *, max_buckets: int = 10_000) -> None:
        self._buckets: dict[str, tuple[float, int, float]] = {}
        self._lock = threading.Lock()
        self.max_buckets = max_buckets

    def allow(self, key: str, *, limit: int, window_seconds: int, now: float | None = None) -> bool:
        current = time.monotonic() if now is None else now
        with self._lock:
            existing = self._buckets.get(key)
            if existing is None and len(self._buckets) >= self.max_buckets:
                expired = [bucket_key for bucket_key, (_, _, expires) in self._buckets.items() if expires <= current]
                for bucket_key in expired:
                    self._buckets.pop(bucket_key, None)
                if len(self._buckets) >= self.max_buckets:
                    return False
            started, count, _expires = self._buckets.get(key, (current, 0, current + window_seconds))
            if current - started >= window_seconds:
                started, count = current, 0
            if count >= limit:
                return False
            self._buckets[key] = (started, count + 1, started + window_seconds)
            return True


POLICIES: tuple[tuple[str, str, int], ...] = (
    ("/api/v1/auth/login", "auth-login", 10),
    ("/api/v1/auth/register", "auth-register", 5),
    ("/api/v1/auth/refresh", "auth-refresh", 30),
    ("/api/v1/api-tokens", "api-token", 20),
    ("/api/v1/webhooks", "webhook", 30),
    ("/api/v1/upload-requests/public/", "anonymous-upload", 10),
)


class AbuseLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        enabled: bool = True,
        trusted_proxy_cidrs: str = "",
    ) -> None:
        super().__init__(app)
        self.enabled = enabled
        self.limiter = FixedWindowLimiter()
        self.trusted_proxy_networks = tuple(
            ipaddress.ip_network(cidr.strip(), strict=False)
            for cidr in trusted_proxy_cidrs.split(",")
            if cidr.strip()
        )

    def _client_identity(self, request: Request) -> str:
        peer = request.client.host if request.client else "unknown"
        try:
            peer_address = ipaddress.ip_address(peer)
        except ValueError:
            return peer

        if not any(peer_address in network for network in self.trusted_proxy_networks):
            return peer

        forwarded_for = request.headers.get("x-forwarded-for")
        if not forwarded_for:
            return peer
        try:
            forwarded = [
                ipaddress.ip_address(value.strip())
                for value in forwarded_for.split(",")
            ]
        except ValueError:
            return peer

        for address in reversed(forwarded):
            if not any(address in network for network in self.trusted_proxy_networks):
                return str(address)
        return str(forwarded[0]) if forwarded else peer

    async def dispatch(self, request: Request, call_next):
        if self.enabled:
            for prefix, bucket, limit in POLICIES:
                if request.url.path.startswith(prefix):
                    client = self._client_identity(request)
                    key = f"{bucket}:{client}"
                    if not self.limiter.allow(key, limit=limit, window_seconds=60):
                        return JSONResponse(
                            {"detail": "Too many requests"},
                            status_code=429,
                            headers={"Retry-After": "60"},
                        )
                    break
        return await call_next(request)
