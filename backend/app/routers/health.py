"""Health endpoint. Reads cache_version from app.state so callers see live data."""

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health(request: Request) -> dict:
    cache = getattr(request.app.state, "price_cache", None)
    return {
        "status": "ok",
        "cache_version": cache.version if cache else 0,
    }