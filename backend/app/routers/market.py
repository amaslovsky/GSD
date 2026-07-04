"""SSE market data stream. GET /api/stream/prices pushes one event per cache version advance."""

import asyncio
import json

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.market.cache import PriceCache

router = APIRouter(prefix="/api/stream", tags=["market"])


@router.get("/prices")
async def stream_prices(request: Request) -> StreamingResponse:
    cache: PriceCache = request.app.state.price_cache
    last_version = -1

    async def event_gen():
        nonlocal last_version
        while True:
            if await request.is_disconnected():
                break
            if cache.version != last_version:
                last_version = cache.version
                snapshot = cache.get_all()
                body = {t: u.to_dict() for t, u in snapshot.items()}
                yield f"data: {json.dumps(body)}\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(event_gen(), media_type="text/event-stream")