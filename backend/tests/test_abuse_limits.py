import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.services.abuse_limits import AbuseLimitMiddleware, FixedWindowLimiter


def test_fixed_window_limit_rejects_request_over_budget():
    limiter = FixedWindowLimiter()
    assert limiter.allow("login:198.51.100.1", limit=2, window_seconds=60, now=100.0)
    assert limiter.allow("login:198.51.100.1", limit=2, window_seconds=60, now=101.0)
    assert not limiter.allow("login:198.51.100.1", limit=2, window_seconds=60, now=102.0)


def test_fixed_window_limit_resets_after_window():
    limiter = FixedWindowLimiter()
    assert limiter.allow("anonymous-upload:198.51.100.2", limit=1, window_seconds=60, now=100.0)
    assert not limiter.allow("anonymous-upload:198.51.100.2", limit=1, window_seconds=60, now=159.0)
    assert limiter.allow("anonymous-upload:198.51.100.2", limit=1, window_seconds=60, now=160.0)


def test_fixed_window_limit_evicts_expired_client_buckets():
    limiter = FixedWindowLimiter(max_buckets=100)
    for index in range(100):
        assert limiter.allow(f"login:198.51.100.{index}", limit=1, window_seconds=60, now=100.0)
    assert limiter.allow("login:overflow", limit=1, window_seconds=60, now=100.0) is False
    assert limiter.allow("login:198.51.100.0", limit=1, window_seconds=60, now=100.0) is False

    assert len(limiter._buckets) == 100


def _limited_app(*, trusted_proxy_cidrs: str = "") -> FastAPI:
    app = FastAPI()
    app.add_middleware(
        AbuseLimitMiddleware,
        enabled=True,
        trusted_proxy_cidrs=trusted_proxy_cidrs,
    )

    @app.post("/api/v1/auth/login")
    async def login():
        return {"status": "reached"}

    return app


@pytest.mark.asyncio
async def test_login_route_returns_429_after_client_budget_is_exhausted():
    transport = ASGITransport(app=_limited_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for _ in range(10):
            assert (await client.post("/api/v1/auth/login")).status_code == 200

        response = await client.post("/api/v1/auth/login")

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"


@pytest.mark.asyncio
async def test_trusted_proxy_forwarded_clients_have_independent_route_budgets():
    transport = ASGITransport(
        app=_limited_app(trusted_proxy_cidrs="10.0.0.0/24"),
        client=("10.0.0.8", 123),
    )
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for _ in range(10):
            first = await client.post(
                "/api/v1/auth/login",
                headers={"X-Forwarded-For": "192.0.2.20, 198.51.100.10, 10.0.0.7"},
            )
            second = await client.post(
                "/api/v1/auth/login",
                headers={"X-Forwarded-For": "192.0.2.20, 198.51.100.11, 10.0.0.7"},
            )
            assert first.status_code == 200
            assert second.status_code == 200

        assert (
            await client.post(
                "/api/v1/auth/login",
                headers={"X-Forwarded-For": "192.0.2.20, 198.51.100.10, 10.0.0.7"},
            )
        ).status_code == 429


@pytest.mark.asyncio
async def test_untrusted_peer_cannot_evade_route_budget_with_forwarded_for():
    transport = ASGITransport(
        app=_limited_app(trusted_proxy_cidrs="10.0.0.0/24"),
        client=("203.0.113.9", 123),
    )
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for index in range(10):
            response = await client.post(
                "/api/v1/auth/login",
                headers={"X-Forwarded-For": f"198.51.100.{index}"},
            )
            assert response.status_code == 200

        response = await client.post(
            "/api/v1/auth/login",
            headers={"X-Forwarded-For": "198.51.100.250"},
        )

    assert response.status_code == 429
