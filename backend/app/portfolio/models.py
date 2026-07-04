"""Pydantic request/response models for the portfolio API. Contract C shapes."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TradeRequest(BaseModel):
    """Body for POST /api/portfolio/trade."""

    model_config = ConfigDict(extra="forbid")

    ticker: str = Field(min_length=1, max_length=10)
    quantity: float = Field(gt=0)
    side: Literal["buy", "sell"]


class TradeResponse(BaseModel):
    """200 response for POST /api/portfolio/trade."""

    trade_id: str
    ticker: str
    side: Literal["buy", "sell"]
    quantity: float
    price: float
    cash_balance_after: float
    executed_at: str


class PositionOut(BaseModel):
    """One row in the positions list of GET /api/portfolio."""

    ticker: str
    quantity: float
    avg_cost: float
    current_price: float
    market_value: float
    unrealized_pnl: float
    change_percent: float


class PortfolioOut(BaseModel):
    """200 response for GET /api/portfolio."""

    cash_balance: float
    total_value: float
    unrealized_pnl: float
    positions: list[PositionOut]


class HistoryOut(BaseModel):
    """200 response for GET /api/portfolio/history."""

    snapshots: list[dict]