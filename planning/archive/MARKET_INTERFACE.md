# Market Data Interface Design

The Python interface that lets FinAlly's backend talk to stock prices without caring whether the data is real (Massive API) or simulated (GBM). This is the abstraction every other layer — SSE streaming, portfolio valuation, trade execution — codes against.

## 1. Goals

1. **Source-agnostic downstream code.** SSE endpoint, portfolio engine, and trade executor know nothing about Massive or simulation. They read from a shared price cache and write to it only indirectly through a source.
2. **Env-driven selection.** `MASSIVE_API_KEY` set → use Massive. Not set → use the simulator. The user runs the same Docker image either way.
3. **Dynamic watchlist.** The user adds and removes tickers from the watchlist at runtime; the source must follow.
4. **Bounded latency.** Every consumer reads from an in-memory cache. No consumer ever blocks on a network call.
5. **Resilient.** A bad API response, a network blip, or a single malformed ticker must not crash the price pipeline. Stale data is better than no data.

## 2. The Three Pieces

```
MarketDataSource (ABC)        — what a data source does
        │                       (lifecycle: start, stop, add_ticker, remove_ticker)
        │
        ├── SimulatorDataSource  — GBM-generated prices (default)
        └── MassiveDataSource    — REST polling against Massive (when key set)
                │
                ▼ writes
        PriceCache              — in-memory, thread-safe, current price per ticker
                │
                ├── read by   SSE stream       (push every ~500ms)
                ├── read by   Portfolio engine (value a position)
                └── read by   Trade executor   (fill at current price)
```

A single `PriceUpdate` dataclass is the universal currency between these layers. Nothing else crosses the boundary.

## 3. Data Model — `PriceUpdate`

**File: `backend/app/market/models.py`**

```python
from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class PriceUpdate:
    """Immutable snapshot of one ticker's price at one instant."""

    ticker: str
    price: float
    previous_price: float
    timestamp: float = field(default_factory=time.time)  # Unix seconds

    @property
    def change(self) -> float:
        """Absolute price change vs the previous tick."""
        return round(self.price - self.previous_price, 4)

    @property
    def change_percent(self) -> float:
        """Percentage change vs the previous tick. Skips divide-by-zero."""
        if self.previous_price == 0:
            return 0.0
        return round((self.price - self.previous_price) / self.previous_price * 100, 4)

    @property
    def direction(self) -> str:
        """'up', 'down', or 'flat' — drives the price-flash animation."""
        if self.price > self.previous_price:
            return "up"
        if self.price < self.previous_price:
            return "down"
        return "flat"
```

**Design notes**

- `frozen=True` + `slots=True` → immutable, hashable, ~40% smaller than a regular dataclass. The hot path (one new `PriceUpdate` per ticker per tick) benefits.
- `previous_price` is the last price this *source* saw for this ticker, **not** the previous day's close. The frontend uses this to compute the flash color and sparkline.
- `direction` is precomputed so the SSE layer doesn't re-derive it on every send.
- No `ticker_obj`, no enums, no nested types. The dataclass must be trivially serializable to JSON for the SSE wire format.

## 4. Price Cache — `PriceCache`

**File: `backend/app/market/cache.py`**

A shared in-memory store. One cache per FastAPI app, held in app state. Producers (data sources) write to it; consumers (SSE, portfolio) read from it.

```python
from __future__ import annotations

import threading
from .models import PriceUpdate


class PriceCache:
    """Thread-safe in-memory store of the latest price per ticker."""

    def __init__(self) -> None:
        self._prices: dict[str, PriceUpdate] = {}
        self._lock = threading.Lock()
        self._version: int = 0  # monotonic counter, bumped on every write

    def update(self, ticker: str, price: float, timestamp: float | None = None) -> None:
        """Record a new price for `ticker`. Computes previous_price internally."""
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
        """Snapshot of every tracked ticker. Used by SSE and the watchlist endpoint."""
        with self._lock:
            return dict(self._prices)

    def remove(self, ticker: str) -> None:
        with self._lock:
            self._prices.pop(ticker, None)
            self._version += 1

    @property
    def version(self) -> int:
        """Bumped on every write. SSE consumers can poll this to detect changes."""
        with self._lock:
            return self._version
```

**Why a lock and not an `asyncio.Lock`?** Two reasons. First, the data source runs in a thread (`asyncio.to_thread` wraps the blocking Massive SDK), so writes can come from any thread. Second, `threading.Lock` is fine for short critical sections; an `asyncio.Lock` would force every reader to be async. Reading from a synchronous FastAPI handler stays simple.

**Why a version counter?** The SSE endpoint wants to push updates only when something changed. Polling `cache.version` in a loop and pushing when it advances is cheaper than diffing the entire price dict.

**Why one cache, not one-per-source?** In v1 there's only one source per process anyway. Keeping a single cache means we can swap the source (e.g., during testing) without re-wiring consumers.

## 5. Abstract Interface — `MarketDataSource`

**File: `backend/app/market/interface.py`**

```python
from __future__ import annotations

from abc import ABC, abstractmethod
from .cache import PriceCache


class MarketDataSource(ABC):
    """Contract for any market data provider.

    Implementations push price updates into a shared PriceCache on their own
    schedule. Downstream code never calls the data source directly for prices —
    it reads from the cache.

    Lifecycle:
        source = create_market_data_source(cache)
        await source.start(["AAPL", "GOOGL", ...])
        # ... app runs ...
        await source.add_ticker("TSLA")
        await source.remove_ticker("GOOGL")
        # ... app shutting down ...
        await source.stop()
    """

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
```

**Why push-only?** Consumers never call `source.get_price("AAPL")`. They call `cache.get_price("AAPL")`. This decoupling means we can hot-swap sources, add a second source, or insert an aggregator in the future without changing any consumer code.

**Why async lifecycle?** The Massive client uses `asyncio.to_thread` for its blocking SDK calls. The simulator runs an `asyncio.sleep` loop. A single async signature keeps the FastAPI startup/shutdown hooks trivial.

**Why abstract `get_tickers`?** The SSE endpoint needs to know which tickers to subscribe to on the front end (so it can label them), and the watchlist API needs to know what's "tracked" vs just requested.

## 6. Two Implementations

### 6.1 `SimulatorDataSource`

Runs the GBM simulator in an `asyncio` loop. Default when no `MASSIVE_API_KEY` is set. See `MARKET_SIMULATOR.md` for full design and math.

```python
class SimulatorDataSource(MarketDataSource):
    def __init__(self, cache: PriceCache, update_interval: float = 0.5) -> None:
        self._cache = cache
        self._interval = update_interval
        self._sim = GBMSimulator([])
        self._task: asyncio.Task | None = None
        self._stopped = False

    async def start(self, tickers: list[str]) -> None:
        self._sim = GBMSimulator(tickers)
        self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        while not self._stopped:
            prices = self._sim.step()
            for ticker, price in prices.items():
                self._cache.update(ticker, price)
            await asyncio.sleep(self._interval)

    async def stop(self) -> None:
        self._stopped = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def add_ticker(self, ticker: str) -> None:
        self._sim.add_ticker(ticker)

    async def remove_ticker(self, ticker: str) -> None:
        self._sim.remove_ticker(ticker)
        self._cache.remove(ticker)

    def get_tickers(self) -> list[str]:
        return self._sim.get_tickers()
```

### 6.2 `MassiveDataSource`

Polls the Massive REST snapshot endpoint on an interval (default 15s, conservative for free tier). See `MASSIVE_API.md` for the API details.

```python
import asyncio
from massive import RESTClient
from massive.rest.models import SnapshotMarketType


class MassiveDataSource(MarketDataSource):
    def __init__(
        self,
        api_key: str,
        cache: PriceCache,
        poll_interval: float = 15.0,
    ) -> None:
        self._api_key = api_key
        self._cache = cache
        self._interval = poll_interval
        self._tickers: list[str] = []
        self._client: RESTClient | None = None
        self._task: asyncio.Task | None = None
        self._stopped = False

    async def start(self, tickers: list[str]) -> None:
        self._tickers = list(tickers)
        # Lazy-imported in the factory; here we assume it's already imported.
        self._client = RESTClient(api_key=self._api_key)
        # Seed prices immediately so the UI has data before the first poll.
        await self._poll_once()
        self._task = asyncio.create_task(self._poll_loop())

    async def _poll_loop(self) -> None:
        while not self._stopped:
            await asyncio.sleep(self._interval)
            await self._poll_once()

    async def _poll_once(self) -> None:
        if not self._tickers or not self._client:
            return
        try:
            snapshots = await asyncio.to_thread(self._fetch_blocking)
            for snap in snapshots:
                price = _extract_price(snap)
                if price is None:
                    continue
                timestamp_ms = _extract_timestamp_ms(snap)
                self._cache.update(
                    snap.ticker,
                    price,
                    timestamp_ms / 1000.0 if timestamp_ms else None,
                )
        except Exception as e:
            logger.error("Massive poll failed: %s", e)
            # Don't re-raise. Cache retains last-known prices.

    def _fetch_blocking(self) -> list:
        return self._client.get_snapshot_all(
            market_type=SnapshotMarketType.STOCKS,
            tickers=self._tickers,
        )

    async def stop(self) -> None:
        self._stopped = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._client = None

    async def add_ticker(self, ticker: str) -> None:
        ticker = ticker.upper().strip()
        if ticker not in self._tickers:
            self._tickers.append(ticker)

    async def remove_ticker(self, ticker: str) -> None:
        self._tickers = [t for t in self._tickers if t != ticker]
        self._cache.remove(ticker)

    def get_tickers(self) -> list[str]:
        return list(self._tickers)


def _extract_price(snap) -> float | None:
    """Pick the freshest usable price. Market hours: day.c. Closed: lastTrade.p."""
    if snap.day and snap.day.close is not None:
        return float(snap.day.close)
    if snap.last_trade and snap.last_trade.price is not None:
        return float(snap.last_trade.price)
    return None


def _extract_timestamp_ms(snap) -> int | None:
    if snap.last_trade and snap.last_trade.timestamp is not None:
        return int(snap.last_trade.timestamp)
    return None
```

**Why poll at all instead of websockets?** REST polling keeps the data source async, simple to test (mock the SDK call), and works on the free tier. See `MASSIVE_API.md §6` for the longer reasoning.

**Why the immediate poll in `start()`?** Without it the user opens the app and sees a blank watchlist for 15 seconds. The startup poll gives them real prices within ~200ms.

## 7. Factory — `create_market_data_source`

**File: `backend/app/market/factory.py`**

```python
import os
from .cache import PriceCache
from .interface import MarketDataSource


def create_market_data_source(cache: PriceCache) -> MarketDataSource:
    """Pick the right data source based on MASSIVE_API_KEY.

    - Key set and non-empty → MassiveDataSource (real data)
    - Otherwise              → SimulatorDataSource (GBM simulation)

    The returned source is unstarted. The caller must `await source.start(tickers)`.
    """
    api_key = os.environ.get("MASSIVE_API_KEY", "").strip()
    if api_key:
        from .massive_client import MassiveDataSource
        return MassiveDataSource(api_key=api_key, price_cache=cache)
    from .simulator import SimulatorDataSource
    return SimulatorDataSource(price_cache=cache)
```

**Why not import both unconditionally?** `massive` is an optional dependency. If the user doesn't have it installed (because they're running the simulator path), the import at the top of `factory.py` would crash the whole backend. Lazy imports keep the simulator path dependency-free beyond `numpy`.

## 8. SSE Streaming Integration

The SSE endpoint reads from `PriceCache` and pushes JSON events. It does **not** know which source is filling the cache.

```python
# Pseudocode for the /api/stream/prices endpoint
async def stream_prices(cache: PriceCache):
    last_version = -1
    while True:
        if cache.version != last_version:
            last_version = cache.version
            snapshot = cache.get_all()
            yield f"data: {json.dumps({t: asdict(u) for t, u in snapshot.items()})}\n\n"
        await asyncio.sleep(0.5)
```

A 500ms tick is independent of the source's update cadence. Whether the source updates every 500ms (simulator) or every 15s (Massive), the SSE stream pushes whenever there's new data, and holds steady otherwise. The frontend's price-flash animation triggers on receipt of an event, so slower updates just mean the price "settles" longer between flashes.

## 9. Portfolio & Trade Executor Integration

The portfolio engine and trade executor also read exclusively from `PriceCache`:

```python
# Portfolio valuation
total = cash
for pos in positions:
    price = cache.get_price(pos.ticker) or pos.avg_cost  # fallback for missing tickers
    total += pos.quantity * price

# Trade fill
fill_price = cache.get_price(ticker)
if fill_price is None:
    raise TradeError(f"No price available for {ticker}")
execute_trade(ticker, quantity, side, fill_price)
```

If the cache is missing a ticker (e.g., it was just added but hasn't been polled yet), the portfolio engine falls back to the position's average cost to avoid a spurious zero. The trade executor refuses to fill — better to tell the user "price unavailable" than to fill at zero.

## 10. Lifecycle Wiring in FastAPI

```python
# backend/app/main.py (sketch)
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.market import PriceCache, create_market_data_source

DEFAULT_TICKERS = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA",
                   "NVDA", "META", "JPM", "V", "NFLX"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    cache = PriceCache()
    source = create_market_data_source(cache)
    await source.start(DEFAULT_TICKERS)

    app.state.price_cache = cache
    app.state.market_source = source
    try:
        yield
    finally:
        await source.stop()


app = FastAPI(lifespan=lifespan)
```

`app.state.price_cache` is how route handlers reach the cache without globals.

## 11. Watchlist Coordination

The user's watchlist lives in SQLite (the `watchlist` table). The market data source holds a separate in-memory list of currently-tracked tickers. They are kept in sync by a thin coordinator on the `/api/watchlist` routes:

```python
@router.post("/watchlist")
async def add_to_watchlist(ticker: str, request: Request):
    db.add_to_watchlist(ticker)
    await request.app.state.market_source.add_ticker(ticker)
    return {"ok": True}


@router.delete("/watchlist/{ticker}")
async def remove_from_watchlist(ticker: str, request: Request):
    db.remove_from_watchlist(ticker)
    await request.app.state.market_source.remove_ticker(ticker)
    return {"ok": True}
```

For the simulator this triggers a Cholesky rebuild (O(n²)). For Massive it just appends to the next poll's `tickers` parameter. Either way: cheap.

## 12. Configuration Summary

| Variable | Effect |
|----------|--------|
| `MASSIVE_API_KEY` unset / empty | `SimulatorDataSource` selected |
| `MASSIVE_API_KEY=...` | `MassiveDataSource` selected with that key |
| (no other knobs in v1) | Poll interval and simulator update cadence are code constants, not env vars. Easy to lift to env later if needed. |

## 13. Testing Strategy

- **`PriceCache`** — pure unit tests. Insert, read, update, remove, version counter advances.
- **`MarketDataSource` interface** — never test directly; test the concrete subclasses.
- **`SimulatorDataSource`** — wrap `GBMSimulator` and assert that `start()` populates the cache with all initial tickers within a few iterations.
- **`MassiveDataSource`** — mock `RESTClient.get_snapshot_all` to return canned `TickerSnapshot` objects. Cover: happy path, partial failure (some snapshots malformed), total API failure (SDK raises).
- **`factory.py`** — set/unset `MASSIVE_API_KEY` and assert the right class is returned. Note: requires patching `os.environ`, which means the test must not import the source modules at the top of the factory.

## 14. What This Design Deliberately Does Not Do

- **No multi-source aggregation.** One source per process. If we ever want a failover (try Massive, fall back to simulator on auth failure), it belongs in the factory, not in the interface.
- **No price history in the cache.** The cache holds only the latest tick per ticker. Historical charts come from the SSE stream accumulated on the frontend, or from `portfolio_snapshots` for portfolio value over time. Adding a history ring buffer to the cache would be straightforward but is not needed for v1.
- **No push from cache to consumers.** Consumers poll the cache (or its `version`). A callback-based push model would couple the cache to consumer lifetimes and is harder to test.
- **No persistence of in-flight data.** Restarting the backend re-seeds from `prevDay.close` (Massive) or `SEED_PRICES` (simulator). The user sees a brief gap or jumps to current real prices on restart; that's acceptable for a simulated environment.

## 15. Cross-References

- `planning/MASSIVE_API.md` — Massive REST API reference, the basis for `MassiveDataSource`.
- `planning/MARKET_SIMULATOR.md` — GBM math and simulator internals, the basis for `SimulatorDataSource`.
- `planning/PLAN.md §6` — high-level market data architecture and SSE endpoint contract.