"""Watchlist REST routes with market-source sync."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.market.cache import PriceCache
from app.watchlist.service import (
    add_ticker,
    list_watchlist_with_prices,
    remove_ticker,
)

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


class AddTickerBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str = Field(min_length=1, max_length=10)


@router.get("")
def read_watchlist(request: Request) -> dict:
    cache: PriceCache = getattr(request.app.state, "price_cache", None)
    return {"watchlist": list_watchlist_with_prices(cache=cache)}


@router.post("")
async def create_watchlist(body: AddTickerBody, request: Request) -> dict:
    market_source = getattr(request.app.state, "market_source", None)
    try:
        return await add_ticker(body.ticker, market_source=market_source)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/{ticker}")
async def delete_watchlist(ticker: str, request: Request) -> dict:
    market_source = getattr(request.app.state, "market_source", None)
    try:
        return await remove_ticker(ticker, market_source=market_source)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"{ticker.upper()} not on watchlist")