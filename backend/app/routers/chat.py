"""POST /api/chat — AI assistant with auto-execution of trades and watchlist changes.

Per Contract C, the response carries:
- user_message, assistant_message
- trades_executed (with trade_id, ticker, side, quantity, price)
- watchlist_changes_executed (ticker, action)
- trade_errors (ticker, side, quantity, error)

Trade errors and watchlist errors share `trade_errors` with a synthetic side
("buy"/"sell"/"<add>"/"<remove>") so the client has a single error channel.
Failures never cause a 5xx; the chat turn always returns 200 with details.
"""

from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from app import db
from app.llm import build_context, chat_completion
from app.market.cache import PriceCache
from app.market.interface import MarketDataSource
from app.portfolio.service import PriceUnavailable, TradeError, execute_trade
from app.watchlist.service import add_ticker, remove_ticker

router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    """Body for POST /api/chat."""

    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=2000)


def _cache(request: Request) -> PriceCache:
    return request.app.state.price_cache


def _market_source(request: Request) -> MarketDataSource | None:
    return getattr(request.app.state, "market_source", None)


def _format_trade_errors(errors: list[dict]) -> str:
    """Render trade/watchlist errors as a short summary appended to the assistant message."""
    if not errors:
        return ""
    parts = []
    for e in errors:
        side = e.get("side", "?")
        tk = e.get("ticker", "?")
        parts.append(f"{side} {tk}: {e.get('error', 'unknown error')}")
    return "Note: " + "; ".join(parts) + "."


@router.post("/chat")
async def chat(request: Request, body: ChatRequest) -> dict:
    """Run an LLM turn and auto-execute any returned trades and watchlist changes.

    Flow:
      1. Build context (cash, positions, watchlist, recent messages).
      2. Persist the user message.
      3. Call the LLM (or LLM_MOCK).
      4. Auto-execute trades via the trade executor; collect failures.
      5. Auto-execute watchlist changes via the watchlist service; collect failures.
      6. Persist the final assistant message with an actions JSON blob.
      7. Return Contract C response.
    """
    user_id = "default"
    cache = _cache(request)
    market_source = _market_source(request)

    context = build_context(user_id=user_id, cache=cache)
    history = [
        {"role": m["role"], "content": m["content"]}
        for m in db.list_chat_messages(user_id, limit=20)
    ]

    db.add_chat_message(user_id, "user", body.message, None)
    history.append({"role": "user", "content": body.message})

    result = chat_completion(user_message=body.message, context=context, history=history)

    trades_executed: list[dict] = []
    trade_errors: list[dict] = []

    for trade in result.trades:
        try:
            executed = execute_trade(
                ticker=trade["ticker"],
                quantity=float(trade["quantity"]),
                side=trade["side"],
                user_id=user_id,
                cache=cache,
            )
        except TradeError as exc:
            trade_errors.append(
                {
                    "ticker": str(trade.get("ticker", "")),
                    "side": str(trade.get("side", "")),
                    "quantity": float(trade.get("quantity", 0) or 0),
                    "error": exc.message,
                }
            )
        except PriceUnavailable as exc:
            trade_errors.append(
                {
                    "ticker": str(trade.get("ticker", "")),
                    "side": str(trade.get("side", "")),
                    "quantity": float(trade.get("quantity", 0) or 0),
                    "error": str(exc),
                }
            )
        except (KeyError, TypeError, ValueError) as exc:
            trade_errors.append(
                {
                    "ticker": str(trade.get("ticker", "")),
                    "side": str(trade.get("side", "")),
                    "quantity": float(trade.get("quantity", 0) or 0),
                    "error": f"invalid trade spec: {exc}",
                }
            )
        else:
            trades_executed.append(
                {
                    "trade_id": executed.trade_id,
                    "ticker": executed.ticker,
                    "side": executed.side,
                    "quantity": executed.quantity,
                    "price": executed.price,
                }
            )

    watchlist_changes_executed: list[dict] = []
    for change in result.watchlist_changes:
        try:
            action = change["action"]
            ticker = change["ticker"]
        except (KeyError, TypeError):
            trade_errors.append(
                {
                    "ticker": "",
                    "side": "<add|remove>",
                    "quantity": 0.0,
                    "error": "invalid watchlist change spec",
                }
            )
            continue
        if action == "add":
            try:
                await add_ticker(ticker, user_id=user_id, market_source=market_source)
            except ValueError as exc:
                trade_errors.append(
                    {
                        "ticker": str(ticker),
                        "side": "<add>",
                        "quantity": 0.0,
                        "error": str(exc),
                    }
                )
            else:
                watchlist_changes_executed.append({"ticker": str(ticker).upper(), "action": "add"})
        elif action == "remove":
            try:
                await remove_ticker(ticker, user_id=user_id, market_source=market_source)
            except KeyError as exc:
                trade_errors.append(
                    {
                        "ticker": str(ticker),
                        "side": "<remove>",
                        "quantity": 0.0,
                        "error": f"{exc.args[0] if exc.args else 'not on watchlist'}",
                    }
                )
            else:
                watchlist_changes_executed.append({"ticker": str(ticker).upper(), "action": "remove"})

    error_summary = _format_trade_errors(trade_errors)
    final_assistant_message = (
        f"{result.message} {error_summary}".strip() if error_summary else result.message
    )

    actions_blob = json.dumps(
        {
            "trades_executed": trades_executed,
            "watchlist_changes_executed": watchlist_changes_executed,
            "trade_errors": trade_errors,
        }
    )
    db.add_chat_message(user_id, "assistant", final_assistant_message, actions_blob)

    return {
        "user_message": body.message,
        "assistant_message": final_assistant_message,
        "trades_executed": trades_executed,
        "watchlist_changes_executed": watchlist_changes_executed,
        "trade_errors": trade_errors,
    }
