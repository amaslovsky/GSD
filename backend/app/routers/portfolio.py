"""Portfolio REST routes. Contract C shapes; Contract D trade executor rules."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.market.cache import PriceCache
from app.portfolio.models import (
    HistoryOut,
    PortfolioOut,
    TradeRequest,
    TradeResponse,
)
from app.portfolio.service import (
    PriceUnavailable,
    TradeError,
    execute_trade,
    get_history,
    get_portfolio,
)

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


def _cache(request: Request) -> PriceCache:
    return request.app.state.price_cache


@router.get("", response_model=PortfolioOut)
def read_portfolio(request: Request) -> PortfolioOut:
    return get_portfolio(cache=_cache(request))


@router.post("/trade", response_model=TradeResponse)
def post_trade(body: TradeRequest, request: Request) -> TradeResponse:
    try:
        return execute_trade(
            ticker=body.ticker,
            quantity=body.quantity,
            side=body.side,
            cache=_cache(request),
        )
    except TradeError as exc:
        raise HTTPException(status_code=400, detail=exc.message)
    except PriceUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/history", response_model=HistoryOut)
def read_history() -> HistoryOut:
    return get_history()