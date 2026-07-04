# Market Simulator Design

The built-in market simulator that produces realistic-feeling stock prices when no `MASSIVE_API_KEY` is configured. Uses Geometric Brownian Motion with sector-based correlation and occasional random "events" for visual drama.

## 1. Goals

1. **Feel alive.** Prices change every ~500ms with small, realistic-looking moves. The UI must look like a live market, not a stepped function.
2. **Look right.** Tech stocks move together; finance stocks move together; TSLA does its own thing. The sparklines should look like real prices, not random noise.
3. **Have personality.** Occasional sharp moves (2-5%) on individual tickers make the demo interesting without being unrealistic.
4. **Be reproducible from scratch.** Fresh `SEED_PRICES` mean a brand-new process gives the same starting point. From there it diverges because of random walks.
5. **Zero external dependencies.** Only `numpy` and the standard library. No Massive SDK, no HTTP client.

## 2. Why Geometric Brownian Motion

GBM is the standard model behind Black-Scholes option pricing. The formula is:

```
S(t + dt) = S(t) * exp((μ - σ²/2) * dt + σ * sqrt(dt) * Z)
```

Where:
- `S(t)` = current price
- `μ` = annualized drift (expected return, e.g. 0.08 = 8%/year)
- `σ` = annualized volatility (e.g. 0.25 = 25%/year)
- `dt` = time step as a fraction of a trading year
- `Z` = standard normal random variable (with our correlation structure)

Why GBM is the right choice here:

| Property | Why we want it |
|----------|----------------|
| **Continuous paths** | No sudden jumps on the tick — small moves every step |
| **Can't go negative** | `exp(...)` is always positive; stocks can't go to zero |
| **Lognormal distribution** | Real stock returns have fat right tails; GBM matches this |
| **Well-understood math** | Drift and volatility map cleanly to per-ticker parameters |
| **Cheap to compute** | One `exp` call per ticker per tick; trivially vectorizable with NumPy |

We do not consider more exotic models (jump-diffusion, Heston stochastic vol, GARCH) because the goal is a *demo* that *feels* realistic, not a trading-strategy backtester. GBM is the right altitude.

## 3. Time Scale

We update prices every 500ms. We need to express that as a fraction of a trading year so the math works out:

```
TRADING_SECONDS_PER_YEAR = 252 days * 6.5 hours/day * 3600 seconds/hour = 5,896,800
dt = 0.5 / 5,896,800 ≈ 8.48e-8
```

A `dt` of `8.48e-8` is deliberately tiny. It means each individual tick moves a price by roughly `σ * sqrt(dt)` ≈ `0.25 * 2.92e-4` ≈ `0.0073%` — sub-cent moves on a $200 stock. Over the course of a demo session (a few minutes), the cumulative drift is invisible; only the random walk is perceptible. That is exactly what real tick data looks like: a thousand tiny jostles with no clear direction over short horizons.

We use `252 * 6.5 * 3600` rather than `365 * 24 * 3600` because that's the conventional definition of a "trading year" for finance math, even though we're simulating around the clock for the demo.

## 4. Per-Ticker Parameters

**File: `backend/app/market/seed_prices.py`**

Each ticker gets a starting price, an annualized drift, and an annualized volatility. These are tuned by hand to roughly match each stock's recent behavior — enough that the sparklines feel familiar to anyone who has glanced at a stock screener.

```python
# Seed prices, anchored to roughly late-2024 / early-2025 levels.
SEED_PRICES: dict[str, float] = {
    "AAPL":  195.00,
    "GOOGL": 175.00,
    "MSFT":  420.00,
    "AMZN":  185.00,
    "TSLA":  250.00,
    "NVDA":  135.00,
    "META":  590.00,
    "JPM":   220.00,
    "V":     290.00,
    "NFLX":  720.00,
}

# Annualized drift (mu) and volatility (sigma) per ticker.
TICKER_PARAMS: dict[str, dict[str, float]] = {
    "AAPL":  {"mu": 0.10, "sigma": 0.22},  # mature tech, moderate vol
    "GOOGL": {"mu": 0.09, "sigma": 0.25},
    "MSFT":  {"mu": 0.11, "sigma": 0.20},  # lower vol megacap
    "AMZN":  {"mu": 0.10, "sigma": 0.28},
    "TSLA":  {"mu": 0.05, "sigma": 0.55},  # high vol
    "NVDA":  {"mu": 0.25, "sigma": 0.45},  # high growth, high vol
    "META":  {"mu": 0.12, "sigma": 0.30},
    "JPM":   {"mu": 0.08, "sigma": 0.20},  # financials lower vol
    "V":     {"mu": 0.09, "sigma": 0.18},  # very stable
    "NFLX":  {"mu": 0.10, "sigma": 0.32},
}

DEFAULT_PARAMS: dict[str, float] = {"mu": 0.08, "sigma": 0.30}

# Sector groupings for correlation.
CORRELATION_GROUPS: dict[str, set[str]] = {
    "tech":    {"AAPL", "GOOGL", "MSFT", "AMZN", "NVDA", "META", "NFLX"},
    "finance": {"JPM", "V"},
}
```

If a ticker is added at runtime that isn't in `TICKER_PARAMS`, it gets `DEFAULT_PARAMS` and a random seed price between $50 and $300.

## 5. Correlated Moves — Cholesky Decomposition

Real markets are correlated: when the S&P sells off, tech sells off harder. Independent random walks for each ticker would feel fake — you'd see AAPL up while GOOGL drops 5% in the same second.

We model this with a correlation matrix and Cholesky decomposition.

**Correlation rules** (rough, sector-based):

| Pair | ρ |
|------|---|
| Both in tech | 0.60 |
| Both in finance | 0.50 |
| Either is TSLA | 0.30 (TSLA does its own thing) |
| Cross-sector | 0.30 |
| Same ticker | 1.00 (trivially) |

The simulator builds the full correlation matrix Σ for the active ticker set, then computes its Cholesky decomposition `L` such that `L @ L.T = Σ`. To generate correlated normals, we draw independent normals `Z_ind` and return `L @ Z_ind`.

```python
import numpy as np

def _rebuild_cholesky(self) -> None:
    n = len(self._tickers)
    if n <= 1:
        self._cholesky = None
        return
    corr = np.eye(n)
    for i in range(n):
        for j in range(i + 1, n):
            rho = self._pairwise_correlation(self._tickers[i], self._tickers[j])
            corr[i, j] = rho
            corr[j, i] = rho
    self._cholesky = np.linalg.cholesky(corr)

def step(self) -> dict[str, float]:
    z_independent = np.random.standard_normal(len(self._tickers))
    z_correlated = self._cholesky @ z_independent if self._cholesky is not None else z_independent
    # ... apply GBM formula per ticker ...
```

**Why Cholesky and not, say, a rolling-window correlation estimate?** Because we want *deterministic correlations from the ticker set*. With n ≤ 50 tickers in practice, the matrix is small and the decomposition is cheap (O(n²) memory, O(n³) compute but with tiny constants). Rebuilding it whenever tickers are added or removed is fine.

**Numerical stability.** `np.linalg.cholesky` raises `LinAlgError` if the matrix isn't positive-definite. Our hand-tuned correlations are, but defensive code should catch this and fall back to identity (independent walks). In practice this never fires.

## 6. Random Shock Events

Pure GBM is boring in the short term. Real markets have sudden jumps — earnings surprises, news headlines, fat-finger trades. We sprinkle these in:

```python
EVENT_PROBABILITY = 0.001  # ~0.1% per ticker per tick
# With 10 tickers at 2 ticks/sec: ~1 event every 50 seconds

if random.random() < self._event_prob:
    shock_magnitude = random.uniform(0.02, 0.05)  # 2-5%
    shock_sign = random.choice([-1, 1])
    self._prices[ticker] *= 1 + shock_magnitude * shock_sign
```

These events are independent per ticker (so two tickers can shock in the same tick). They are applied multiplicatively on top of the GBM step, so they layer cleanly with the correlated walk.

**Why 0.1%?** Empirically this gives about one visible flash per minute across the watchlist. Enough to keep the eye engaged, not so much that the demo looks manic.

**Why not model events as a jump-diffusion process with a proper Poisson rate?** Same reason we picked GBM over Heston: this is a demo, not a research model. A flat probability is the right altitude.

## 7. Code Structure

Everything lives in two files inside `backend/app/market/`:

- `seed_prices.py` — pure data: `SEED_PRICES`, `TICKER_PARAMS`, `DEFAULT_PARAMS`, `CORRELATION_GROUPS`. No logic.
- `simulator.py` — `GBMSimulator` (pure math, no I/O) and `SimulatorDataSource` (asyncio glue, writes to cache).

### 7.1 `GBMSimulator` — the pure math engine

```python
class GBMSimulator:
    """Geometric Brownian Motion simulator for correlated stock prices."""

    TRADING_SECONDS_PER_YEAR = 252 * 6.5 * 3600
    DEFAULT_DT = 0.5 / TRADING_SECONDS_PER_YEAR

    def __init__(self, tickers: list[str], dt: float = DEFAULT_DT,
                 event_probability: float = 0.001) -> None:
        self._dt = dt
        self._event_prob = event_probability
        self._tickers: list[str] = []
        self._prices: dict[str, float] = {}
        self._params: dict[str, dict[str, float]] = {}
        self._cholesky: np.ndarray | None = None
        for ticker in tickers:
            self._add_ticker_internal(ticker)
        self._rebuild_cholesky()

    def step(self) -> dict[str, float]:
        """Advance all tickers by one time step. Returns {ticker: new_price}."""
        n = len(self._tickers)
        if n == 0:
            return {}

        z_independent = np.random.standard_normal(n)
        z_correlated = self._cholesky @ z_independent if self._cholesky is not None else z_independent

        result: dict[str, float] = {}
        for i, ticker in enumerate(self._tickers):
            params = self._params[ticker]
            drift = (params["mu"] - 0.5 * params["sigma"]**2) * self._dt
            diffusion = params["sigma"] * math.sqrt(self._dt) * z_correlated[i]
            self._prices[ticker] *= math.exp(drift + diffusion)

            if random.random() < self._event_prob:
                shock = random.uniform(0.02, 0.05) * random.choice([-1, 1])
                self._prices[ticker] *= 1 + shock

            result[ticker] = round(self._prices[ticker], 2)

        return result

    def add_ticker(self, ticker: str) -> None:
        if ticker in self._prices:
            return
        self._add_ticker_internal(ticker)
        self._rebuild_cholesky()

    def remove_ticker(self, ticker: str) -> None:
        if ticker not in self._prices:
            return
        self._tickers.remove(ticker)
        del self._prices[ticker]
        del self._params[ticker]
        self._rebuild_cholesky()

    def get_price(self, ticker: str) -> float | None:
        return self._prices.get(ticker)

    def get_tickers(self) -> list[str]:
        return list(self._tickers)

    def _add_ticker_internal(self, ticker: str) -> None:
        self._tickers.append(ticker)
        self._prices[ticker] = SEED_PRICES.get(ticker, random.uniform(50.0, 300.0))
        self._params[ticker] = TICKER_PARAMS.get(ticker, dict(DEFAULT_PARAMS))

    def _rebuild_cholesky(self) -> None:
        n = len(self._tickers)
        if n <= 1:
            self._cholesky = None
            return
        corr = np.eye(n)
        for i in range(n):
            for j in range(i + 1, n):
                rho = self._pairwise_correlation(self._tickers[i], self._tickers[j])
                corr[i, j] = corr[j, i] = rho
        self._cholesky = np.linalg.cholesky(corr)

    @staticmethod
    def _pairwise_correlation(t1: str, t2: str) -> float:
        if t1 == "TSLA" or t2 == "TSLA":
            return 0.30
        if t1 in CORRELATION_GROUPS["tech"] and t2 in CORRELATION_GROUPS["tech"]:
            return 0.60
        if t1 in CORRELATION_GROUPS["finance"] and t2 in CORRELATION_GROUPS["finance"]:
            return 0.50
        return 0.30
```

### 7.2 `SimulatorDataSource` — the asyncio glue

See `MARKET_INTERFACE.md §6.1` for the full code. Responsibilities:

1. Own a `GBMSimulator` instance.
2. Run a background `asyncio` task that calls `step()` every `update_interval` seconds.
3. Push results into a `PriceCache`.
4. Forward `add_ticker` / `remove_ticker` calls to the simulator.

The split between `GBMSimulator` (pure) and `SimulatorDataSource` (I/O) is deliberate: it makes the math engine trivially unit-testable without any asyncio plumbing.

## 8. Update Cadence

| Constant | Value | Why |
|----------|-------|-----|
| `update_interval` | 0.5 s | Matches the SSE push cadence. Sub-second feels live; faster wastes CPU. |
| `dt` | 8.48e-8 | Already computed from a 500ms tick over a trading year. |
| `event_probability` | 0.001 | ~one shock per minute across a 10-ticker watchlist. |

These are code constants, not env vars. Easy to lift later if needed.

## 9. Edge Cases

| Case | Behavior |
|------|----------|
| **Empty ticker list** | `step()` returns `{}` immediately. No allocation, no work. |
| **Single ticker** | `_rebuild_cholesky` skips Cholesky (1×1 identity is trivial). `step()` still applies GBM with `z_correlated = z_independent`. |
| **Adding an unknown ticker** | Falls back to `DEFAULT_PARAMS` and a random `$50–$300` seed price. |
| **Cholesky failure** | `np.linalg.cholesky` raises `LinAlgError` on a non-PD matrix. Wrap in try/except and fall back to identity. Our correlations never trip this, but the guard is cheap. |
| **Rounding** | All returned prices rounded to 2 decimal places (cents). Internal state keeps full float precision to avoid rounding drift. |
| **Negative or zero prices** | Mathematically impossible (exp is positive). Not defended against; if it ever happens something has gone very wrong upstream. |
| **Massive simulator step at startup** | On `start()`, the very first `step()` happens immediately (no `await sleep` first). The user sees prices within ~50ms of connecting. |

## 10. Testing Strategy

The split between `GBMSimulator` and `SimulatorDataSource` keeps tests clean.

### `GBMSimulator` (pure)
- **Determinism** — seed `numpy.random` with a fixed seed, step N times, assert the resulting prices match a hand-computed value.
- **Statistical sanity** — step 100k times for a single ticker with `mu=0`, `sigma=0.25`, `dt=1/252`. The final price distribution should be lognormal with parameters `(0, sigma)`. Assert mean and variance within tolerance.
- **Correlation** — seed and run with two correlated tech tickers. Estimate the realized correlation from a long run (e.g., 100k steps). Assert it is within `±0.05` of the input `0.6`.
- **Events** — set `event_probability=1.0`, run a step, assert every ticker took a 2-5% move.
- **Round-trip** — `add_ticker` then `remove_ticker` returns the simulator to its prior state (modulo RNG state).
- **Cholesky** — for the default 10-ticker set, assert `_cholesky` is a valid lower-triangular matrix.

### `SimulatorDataSource` (async)
- **`start()` populates the cache** — start with 3 tickers, wait for one tick, assert all three appear in the cache.
- **`add_ticker` works after start** — start with 2 tickers, call `add_ticker("AAPL")`, wait two ticks, assert AAPL appears in the cache.
- **`remove_ticker` clears from cache** — start with 3 tickers, call `remove_ticker("AAPL")`, assert cache no longer has AAPL.
- **`stop()` is idempotent** — call `stop()` twice, assert no exceptions.
- **`stop()` cancels the background task** — assert the underlying `asyncio.Task` is done within a small timeout after `stop()`.

## 11. Performance Budget

Per 500ms tick, for the default 10-ticker watchlist:
- 10 random normals via NumPy vector call: ~5μs
- 1 Cholesky multiply: ~10μs
- 10 GBM steps in Python loop: ~50μs
- 10 random event checks: ~10μs
- 10 cache writes: ~20μs
- **Total**: well under 1ms per tick on a modern laptop

Adding/removing a ticker rebuilds Cholesky: O(n³). For n=50 that's ~125k float ops — still microseconds. Negligible.

## 12. What the Simulator Deliberately Is Not

- **Not a backtester.** No historical replay, no look-ahead bias controls, no P&L attribution.
- **Not a market microstructure model.** No order book, no bid/ask spread, no volume impact.
- **Not validated against real prices.** The seed prices and volatilities are eyeballed, not calibrated. Good enough to *feel* real, not good enough to *predict* real.
- **Not deterministic across processes.** Different processes get different RNG streams and diverge immediately. This is fine — a static demo would be boring.

If we ever need any of those things, they're separate modules. The simulator's job is to produce a believable live-data experience for a demo of a portfolio UI.

## 13. Cross-References

- `planning/MASSIVE_API.md` — what real data looks like, so we know what we're imitating.
- `planning/MARKET_INTERFACE.md §6.1` — `SimulatorDataSource` and how it fits into the unified interface.
- `planning/PLAN.md §6` — high-level market data architecture.