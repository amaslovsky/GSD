"""Abstract interface every market data source implements."""

from __future__ import annotations

from abc import ABC, abstractmethod

from .cache import PriceCache


class MarketDataSource(ABC):
    """Lifecycle contract: start, stop, add_ticker, remove_ticker. Writes to a shared cache."""

    def __init__(self, cache: PriceCache) -> None:
        self._cache = cache

    @abstractmethod
    async def start(self, tickers: list[str]) -> None:
        """Begin producing price updates for the given tickers."""

    @abstractmethod
    async def stop(self) -> None:
        """Stop the background task and release resources. Idempotent."""

    @abstractmethod
    async def add_ticker(self, ticker: str) -> None:
        """Add a ticker to the active set. No-op if already present."""

    @abstractmethod
    async def remove_ticker(self, ticker: str) -> None:
        """Remove a ticker from the active set. No-op if not present."""

    @abstractmethod
    def get_tickers(self) -> list[str]:
        """Return the current list of actively tracked tickers."""