"""SSE router tests using a minimal FastAPI app (no lifespan, no DB).

The SSE endpoint is an infinite async generator; we exercise it by invoking the
underlying handler directly and pulling a single chunk from it.
"""

import asyncio
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.market import PriceCache
from app.routers.health import router as health_router
from app.routers.market import router as market_router


@pytest.fixture
def mini_app():
    """Minimal app with the market + health routers and a cache on app.state."""
    app = FastAPI()
    cache = PriceCache()
    app.state.price_cache = cache
    app.include_router(market_router)
    app.include_router(health_router)
    return app, cache


def test_stream_prices_emits_event_matching_contract_b(mini_app):
    """Pull the first event directly from the StreamingResponse generator."""
    app, cache = mini_app
    cache.update("AAPL", 195.10)
    cache.update("AAPL", 195.12)  # version=2; second write sets previous=195.10

    # Invoke the route function directly without going through the network.
    scope = {"type": "http", "app": app}
    request = _build_request(scope, app)
    response = asyncio.run(stream_prices(request))
    # The route returns a StreamingResponse whose body is an async generator.
    body_iter = response.body_iterator
    chunk = asyncio.run(_pull_one_chunk(body_iter))
    text = chunk.decode("utf-8") if isinstance(chunk, bytes) else chunk
    assert text.startswith("data: ")
    body = json.loads(text[len("data: "):].rstrip())
    assert "AAPL" in body
    snap = body["AAPL"]
    assert snap["ticker"] == "AAPL"
    assert snap["price"] == 195.12
    assert snap["previous_price"] == 195.10
    assert "timestamp" in snap
    assert "change" in snap
    assert "change_percent" in snap
    assert snap["direction"] == "up"
    # Close the generator to prevent the test process from leaking a pending task.
    if hasattr(body_iter, "aclose"):
        asyncio.run(body_iter.aclose())


async def _pull_one_chunk(body_iter):
    """Pull exactly one chunk from the async body iterator with a timeout."""
    return await asyncio.wait_for(body_iter.__anext__(), timeout=2.0)


def _build_request(scope, app):
    """Build a Starlette Request whose app.state has the price_cache from `app`."""
    from starlette.requests import Request

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    return Request(scope, receive)


# Import the route function so we can call it without TestClient.stream.
from app.routers.market import stream_prices  # noqa: E402


def test_health_returns_cache_version_after_updates(mini_app):
    app, cache = mini_app
    cache.update("AAPL", 195.0)
    cache.update("MSFT", 420.0)
    cache.update("AAPL", 196.0)
    with TestClient(app) as client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["cache_version"] == cache.version
    assert body["cache_version"] >= 3


def test_health_returns_zero_version_when_cache_absent():
    """Mini-app without a price_cache on state still responds 200."""
    app = FastAPI()
    app.include_router(health_router)
    with TestClient(app) as client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "cache_version": 0}