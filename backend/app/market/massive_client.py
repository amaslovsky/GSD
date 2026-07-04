"""Massive REST polling source. SDK is lazy-imported so the simulator path doesn't require it."""

from __future__ import annotations

import asyncio
import logging

from .cache import PriceCache
from .interface import MarketDataSource

logger = logging.getLogger(__name__)


class MassiveDataSource(MarketDataSource):
    """Polls Massive REST snapshot endpoint on an interval. SDK wrapped via asyncio.to_thread."""

    def __init__(
        self,
        api_key: str,
        cache: PriceCache,
        poll_interval: float = 15.0,
    ) -> None:
        super().__init__(cache)
        self._api_key = api_key
        self._interval = poll_interval
        self._tickers: list[str] = []
        self._client = None
        self._task: asyncio.Task | None = None
        self._stopped = False

    async def start(self, tickers: list[str]) -> None:
        self._tickers = list(tickers)
        self._client = _build_client(self._api_key)
        self._stopped = False
        await self._poll_once()
        self._task = asyncio.create_task(self._poll_loop())

    async def _poll_loop(self) -> None:
        while not self._stopped:
            await asyncio.sleep(self._interval)
            await self._poll_once()

    async def _poll_once(self) -> None:
        if not self._tickers or self._client is None:
            return
        try:
            snapshots = await asyncio.to_thread(self._fetch_blocking)
        except Exception as e:
            logger.error("Massive poll failed: %s", e)
            return
        for snap in snapshots:
            price = _extract_price(snap)
            if price is None:
                continue
            timestamp_ms = _extract_timestamp_ms(snap)
            ticker = getattr(snap, "ticker", None)
            if not ticker:
                continue
            self._cache.update(
                ticker,
                price,
                timestamp_ms / 1000.0 if timestamp_ms else None,
            )

    def _fetch_blocking(self) -> list:
        from massive.rest.models import SnapshotMarketType
        return self._client.get_snapshot_all(
            market_type=SnapshotMarketType.STOCKS,
            tickers=self._tickers,
        )

    async def stop(self) -> None:
        self._stopped = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        self._client = None

    async def add_ticker(self, ticker: str) -> None:
        ticker = ticker.upper().strip()
        if ticker and ticker not in self._tickers:
            self._tickers.append(ticker)

    async def remove_ticker(self, ticker: str) -> None:
        self._tickers = [t for t in self._tickers if t != ticker]
        self._cache.remove(ticker)

    def get_tickers(self) -> list[str]:
        return list(self._tickers)


def _build_client(api_key: str):
    from massive import RESTClient
    return RESTClient(api_key=api_key)


def _extract_price(snap) -> float | None:
    """Prefer the running day close; fall back to last trade price."""
    day = getattr(snap, "day", None)
    if day is not None:
        close = getattr(day, "close", None)
        if close is not None:
            return float(close)
    last_trade = getattr(snap, "last_trade", None)
    if last_trade is not None:
        price = getattr(last_trade, "price", None)
        if price is not None:
            return float(price)
    return None


def _extract_timestamp_ms(snap) -> int | None:
    last_trade = getattr(snap, "last_trade", None)
    if last_trade is not None:
        ts = getattr(last_trade, "timestamp", None)
        if ts is not None:
            return int(ts)
    return None