"""FastAPI application entry point.

Coordinator owns this file. Lifespan wires:
- Phase 1: PriceCache + factory-selected MarketDataSource
- Phase 2: snapshot_loop background task (30s cadence)
Phase 3 may add LLM-side startup if needed (currently nothing to do at startup).

Also installs a global error-shaping handler so all 4xx/5xx responses carry
{"error": str} per Contract C instead of FastAPI's default {"detail": ...},
and mounts the Next.js static export at /.
"""

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.market import PriceCache, create_market_data_source
from app.market.seed_prices import DEFAULT_TICKERS
from app.routers import register_routers
from app.snapshots import snapshot_loop


_STATIC_DIR = Path(os.environ.get(
    "FINALLY_STATIC_DIR",
    str(Path(__file__).resolve().parent.parent.parent / "frontend" / "out"),
))


@asynccontextmanager
async def lifespan(app: FastAPI):
    cache = PriceCache()
    source = create_market_data_source(cache)
    await source.start(DEFAULT_TICKERS)
    app.state.price_cache = cache
    app.state.market_source = source

    snap_task = asyncio.create_task(snapshot_loop(cache, interval=30.0))
    app.state.snapshot_task = snap_task

    try:
        yield
    finally:
        snap_task.cancel()
        try:
            await snap_task
        except asyncio.CancelledError:
            pass
        await source.stop()


app = FastAPI(title="FinAlly", lifespan=lifespan)


@app.exception_handler(HTTPException)
async def _http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Map FastAPI's default {"detail": ...} to Contract C's {"error": ...}."""
    message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    return JSONResponse(status_code=exc.status_code, content={"error": message})


@app.exception_handler(RequestValidationError)
async def _validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Validation errors → 422 with {"error": <first message>, "errors": [...]}."""
    errors = exc.errors()
    message = errors[0]["msg"] if errors else "validation error"
    return JSONResponse(status_code=422, content={"error": message, "errors": errors})


register_routers(app)


# Static frontend (Next.js export).
# Dockerfile sets FINALLY_STATIC_DIR=/app/static; local dev defaults to
# <repo>/frontend/out. If the directory doesn't exist (e.g., backend tests
# in CI), skip the mount silently — the API still works.
if _STATIC_DIR.is_dir():
    _next_dir = _STATIC_DIR / "_next"
    if _next_dir.is_dir():
        app.mount("/_next", StaticFiles(directory=str(_next_dir)), name="next-static")

    @app.get("/", include_in_schema=False)
    async def root_index() -> FileResponse:
        return FileResponse(str(_STATIC_DIR / "index.html"), media_type="text/html")

    @app.get("/404.html", include_in_schema=False)
    async def not_found_page() -> FileResponse:
        return FileResponse(str(_STATIC_DIR / "404.html"), media_type="text/html")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa_fallback(path: str) -> FileResponse:
        """Serve requested static file if it exists; fall back to index.html otherwise.

        Next.js static export only has index.html, 404.html, and _next/*. For
        anything else (favicon, asset paths, etc.) we let the static handler
        answer; for client-side navigation fall back to index.html.
        """
        candidate = _STATIC_DIR / path
        if candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(_STATIC_DIR / "index.html"), media_type="text/html")