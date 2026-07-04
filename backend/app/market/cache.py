"""Thread-safe in-memory price cache shared by data sources and consumers."""

from __future__ import annotations

import threading
import time

from .models import PriceUpdate


class PriceCache:
    """Latest price per ticker. Writers come from any thread (simulator task or Massive to_thread)."""

    def __init__(self) -> None:
        self._prices: dict[str, PriceUpdate] = {}
        self._lock = threading.Lock()
        self._version: int = 0

    def update(self, ticker: str, price: float, timestamp: float | None = None) -> None:
        """Record a new price for `ticker`. Computes previous_price from prior cached value."""
        with self._lock:
            prev = self._prices.get(ticker)
            previous_price = prev.price if prev else price
            self._prices[ticker] = PriceUpdate(
                ticker=ticker,
                price=price,
                previous_price=previous_price,
                timestamp=timestamp if timestamp is not None else time.time(),
            )
            self._version += 1

    def get(self, ticker: str) -> PriceUpdate | None:
        with self._lock:
            return self._prices.get(ticker)

    def get_price(self, ticker: str) -> float | None:
        update = self.get(ticker)
        return update.price if update else None

    def get_all(self) -> dict[str, PriceUpdate]:
        """Snapshot copy. Mutating the returned dict does not affect internal state."""
        with self._lock:
            return dict(self._prices)

    def remove(self, ticker: str) -> None:
        with self._lock:
            self._prices.pop(ticker, None)
            self._version += 1

    @property
    def version(self) -> int:
        """Bumped on every write. SSE consumers poll this to detect changes."""
        with self._lock:
            return self._version