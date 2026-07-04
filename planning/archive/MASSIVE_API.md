# Massive API Reference (formerly Polygon.io)

Reference for the Massive REST API as used in FinAlly. Covers authentication, the endpoints we care about for live and end-of-day pricing, response shapes, rate limits, and Python code examples using both the official `massive` package and raw `httpx`.

## 1. Overview

- **Provider**: Massive (rebranded from Polygon.io in late 2024).
- **Base URL**: `https://api.massive.com` (legacy `https://api.polygon.io` is still aliased and works identically).
- **WebSocket URL**: `wss://socket.massive.com` (real-time) or `wss://delayed.massive.com` (15-min delayed, free).
- **Auth**: API key passed as the `apiKey` query parameter on every REST call, or as the `Authorization: Bearer <key>` header.
- **Official Python client**: `massive` package on PyPI (currently 2.x). Replaces the old `polygon-api-client`.
- **Python**: requires 3.9+.

```bash
# Install the official client
uv add massive

# Or talk to REST directly with httpx (no SDK dependency)
uv add httpx
```

## 2. Plans & Rate Limits

Massive tiers differ in endpoint access, rate limits, and how recent the data is. The two tiers FinAlly users will realistically hit:

| Plan | Price | Rate limit | Real-time data | Notes |
|------|-------|------------|----------------|-------|
| **Stocks Basic** (free) | $0 | **5 calls/min** | Delayed (15 min) on most endpoints; snapshots delayed | Good for trying the API out; not great for a live ticker demo |
| **Stocks Starter** | ~$29/mo | Unlimited on snapshot/agg endpoints, throttled per-IP | Real-time on most US stocks | Recommended for FinAlly |

Other plans (Developer, Advanced) add options/forex/crypto, more history, and websocket concurrency — overkill for our use case.

**Key constraint for FinAlly**: the free tier's 5 calls/min cap means we must poll the watchlist as a single batched request, not as N independent calls. We design around this from day one.

## 3. Endpoints We Use

FinAlly needs four things from Massive:

1. **Latest price for many tickers at once** → `GET /v2/snapshot/locale/us/markets/stocks/tickers`
2. **Previous trading day's close** → `GET /v2/aggs/ticker/{ticker}/prev` (used for seeding; also falls back when snapshots are empty pre-market)
3. **Aggregates (bars) for charting** → `GET /v2/aggs/ticker/{ticker}/range/{multiplier}/{timespan}/{from}/{to}`
4. **Single ticker deep-dive** (optional, not in v1) → `GET /v2/snapshot/locale/us/markets/stocks/tickers/{ticker}`

We do **not** use websockets. REST polling keeps the architecture simple (one HTTP client, one background task, retries that compose with FastAPI's lifecycle), and works identically on free and paid tiers. WebSockets are explored briefly in §6 but explicitly out of scope for v1.

### 3.1 Full-Market Snapshot with Ticker Filter

The workhorse endpoint. Returns today's OHLC, previous close, latest trade/quote, and computed `todaysChange` / `todaysChangePerc` for one or many tickers in a single call.

```
GET https://api.massive.com/v2/snapshot/locale/us/markets/stocks/tickers?tickers=AAPL,MSFT,GOOGL&apiKey=YOUR_KEY
```

- **Query params**:
  - `tickers` (optional, comma-separated) — when supplied, returns only those tickers. Omit to get all ~10k US tickers (huge payload, do not use).
  - `include_otc` (optional, bool, default `false`) — include OTC stocks.
- **Rate**: 1 API call per request regardless of how many tickers you ask for. This is the entire reason we use this endpoint instead of per-ticker calls.
- **Update cadence**: Massive recomputes the snapshot roughly every 1s during market hours. Polling faster than that wastes calls and returns identical data.

**Response (abridged to two tickers)**:

```json
{
  "count": 2,
  "status": "OK",
  "tickers": [
    {
      "ticker": "AAPL",
      "todaysChange": 1.24,
      "todaysChangePerc": 0.65,
      "updated": 1735689600000,
      "day": {
        "o": 189.50, "h": 191.20, "l": 188.90, "c": 190.74,
        "v": 52340000, "vw": 190.12
      },
      "lastTrade": {
        "p": 190.74, "s": 100, "t": 1735689598000, "x": 4
      },
      "prevDay": {
        "o": 188.10, "h": 189.80, "l": 187.50, "c": 189.50,
        "v": 48120000, "vw": 188.74
      }
    },
    {
      "ticker": "MSFT",
      "todaysChange": -0.42,
      "todaysChangePerc": -0.11,
      "updated": 1735689600000,
      "day": {"o": 415.00, "h": 416.80, "l": 413.90, "c": 415.42, "v": 18200000, "vw": 415.34},
      "lastTrade": {"p": 415.42, "s": 50, "t": 1735689599000, "x": 4},
      "prevDay": {"o": 416.00, "h": 417.20, "l": 414.50, "c": 415.84, "v": 17900000, "vw": 415.71}
    }
  ]
}
```

Field reference for each ticker entry:

| Field | Meaning |
|-------|---------|
| `ticker` | Symbol, uppercase (e.g. `"AAPL"`) |
| `day` | Today's running bar: `o` open, `h` high, `l` low, `c` latest, `v` volume, `vw` vwap |
| `prevDay` | Previous completed session |
| `lastTrade` | Most recent NBBO print: `p` price, `s` size, `t` unix-ms, `x` exchange ID |
| `lastQuote` | Optional, only on plans with quote access. `p` bid, `P` ask, etc. |
| `min` | Current minute bar (mostly redundant with `day`) |
| `todaysChange` | `day.c - prevDay.c` |
| `todaysChangePerc` | `(day.c - prevDay.c) / prevDay.c * 100` |
| `updated` | Unix ms of the underlying trade that produced this snapshot |

**Pre-market / closed-market behavior**: when the market is closed, `day.c` equals `prevDay.c` (or yesterday's last trade), `todaysChange` is 0, and the `lastTrade` is stale. We use `prevDay.c` as the seed price in that case (see §3.2).

**Missing tickers**: if you ask for a ticker Massive doesn't cover, it is silently omitted from the `tickers` array — there is no error. We log a warning and skip it.

### 3.2 Previous Close

Useful as a fallback for prices outside market hours and as a seed when no `day.c` is available.

```
GET https://api.massive.com/v2/aggs/ticker/AAPL/prev?adjusted=true&apiKey=YOUR_KEY
```

**Response**:

```json
{
  "ticker": "AAPL",
  "status": "OK",
  "adjusted": true,
  "queryCount": 1,
  "resultsCount": 1,
  "results": [
    {
      "c": 189.50, "h": 192.10, "l": 187.20, "o": 190.00,
      "v": 52340000, "vw": 189.85,
      "t": 1735603200000
    }
  ]
}
```

- `adjusted=true` returns split/dividend-adjusted prices; for FinAlly we want **unadjusted** raw prints, so set `adjusted=false` in production.
- Returns a single-element `results` array.

### 3.3 Aggregates (Historical Bars)

For chart history, though for v1 we mostly use the SSE stream as the chart source (prices accumulate since page load). Worth knowing about.

```
GET https://api.massive.com/v2/aggs/ticker/AAPL/range/1/day/2025-01-01/2025-12-31?adjusted=false&apiKey=YOUR_KEY
```

- `multiplier` + `timespan` (`minute`, `hour`, `day`, `week`, `month`, `quarter`, `year`) define bar size.
- `limit` caps results at 5000; pagination via `next_url` cursor.
- Returns the standard agg shape (`o`, `h`, `l`, `c`, `v`, `vw`, `t`).

### 3.4 Single Ticker Snapshot (Optional)

If we ever want a per-ticker detail view without batching:

```
GET https://api.massive.com/v2/snapshot/locale/us/markets/stocks/tickers/AAPL?apiKey=YOUR_KEY
```

Returns the same shape as a single-element `tickers[]` entry wrapped in `{status, request_id, ticker: {...}}`.

## 4. Python Examples

### 4.1 Official `massive` client (recommended)

```python
from massive import RESTClient
from massive.rest.models import SnapshotMarketType

client = RESTClient(api_key="YOUR_API_KEY")  # or set MASSIVE_API_KEY env var

# Latest snapshot for our watchlist — one API call returns all of them.
snapshots = client.get_snapshot_all(
    market_type=SnapshotMarketType.STOCKS,
    tickers=["AAPL", "MSFT", "GOOGL"],
    include_otc=False,
)

for snap in snapshots:
    # The exact price field to use depends on whether the market is open.
    if snap.day and snap.day.close is not None:
        price = snap.day.close
    elif snap.last_trade and snap.last_trade.price is not None:
        price = snap.last_trade.price
    else:
        continue  # no usable price
    print(f"{snap.ticker}: ${price:.2f}  ({snap.todays_change_perc:+.2f}%)")

# Previous close, useful as a seed for newly-added tickers before the market opens.
prev = client.get_previous_close_agg(ticker="AAPL", adjusted=False)
print(f"AAPL prev close: ${prev.close:.2f}")

# Historical bars for a chart.
aggs = list(client.list_aggs(
    ticker="AAPL", multiplier=1, timespan="day",
    from_="2025-01-01", to="2025-12-31",
    limit=250,
))
```

The `massive` client is synchronous and uses `requests` under the hood. We wrap it in `asyncio.to_thread()` when calling from async code (see §4.3).

### 4.2 Raw `httpx` (no SDK dependency)

Use this if we want zero SDK coupling, or if a future Massive version breaks the SDK.

```python
import httpx

BASE = "https://api.massive.com"
API_KEY = "YOUR_API_KEY"


def fetch_snapshots(tickers: list[str]) -> list[dict]:
    """One batched call returns latest snapshot for every ticker."""
    resp = httpx.get(
        f"{BASE}/v2/snapshot/locale/us/markets/stocks/tickers",
        params={"tickers": ",".join(tickers), "apiKey": API_KEY},
        timeout=10.0,
    )
    resp.raise_for_status()
    body = resp.json()
    return body.get("tickers", [])


def fetch_prev_close(ticker: str) -> float | None:
    resp = httpx.get(
        f"{BASE}/v2/aggs/ticker/{ticker}/prev",
        params={"adjusted": "false", "apiKey": API_KEY},
        timeout=10.0,
    )
    resp.raise_for_status()
    results = resp.json().get("results") or []
    return results[0]["c"] if results else None


# Usage
tickers = ["AAPL", "MSFT", "GOOGL"]
for entry in fetch_snapshots(tickers):
    print(f"{entry['ticker']}: ${entry['day']['c']:.2f}")
```

### 4.3 Async-friendly pattern (what FinAlly actually does)

The Massive SDK is blocking. From FastAPI we offload with `asyncio.to_thread`:

```python
import asyncio
from massive import RESTClient

client = RESTClient(api_key=API_KEY)


async def poll_watchlist(tickers: list[str]) -> list[dict]:
    """Non-blocking wrapper around the blocking SDK call."""
    return await asyncio.to_thread(_fetch_blocking, tickers)


def _fetch_blocking(tickers: list[str]) -> list[dict]:
    snapshots = client.get_snapshot_all(
        market_type=SnapshotMarketType.STOCKS,
        tickers=tickers,
    )
    return [
        {
            "ticker": s.ticker,
            "price": s.day.close if s.day else None,
            "previous_price": s.prev_day.close if s.prev_day else None,
            "timestamp_ms": s.last_trade.timestamp if s.last_trade else None,
        }
        for s in snapshots
    ]
```

## 5. Error Handling

Real API calls fail. Plan for it:

| HTTP status | Meaning | FinAlly behavior |
|-------------|---------|------------------|
| 200 OK | Success | Process snapshot |
| 401 Unauthorized | Bad/missing API key | Log error; if persistent, treat as a config bug — the user needs to fix `.env` and restart |
| 403 Forbidden | Plan doesn't cover endpoint | Log error; some endpoints (e.g. `lastQuote`) need higher tiers |
| 429 Too Many Requests | Rate limited | Log warning, back off, retry next interval |
| 5xx | Massive outage | Log error, retry next interval; keep streaming stale cache |
| Network timeout | DNS, connection drop, etc. | Log error, retry next interval |

**Retry philosophy**: never crash the polling loop on a single bad call. Log the error, keep the previous prices in the cache, and try again on the next interval. The frontend's SSE keeps pushing the most recent known prices; a brief gap during a Massive hiccup is invisible to the user.

**Idempotency**: every poll is independent — there is no "I've seen this update before" tracking. We just take the latest snapshot as ground truth each time. (This is fine because Massive's `todaysChange` is recomputed server-side against `prevDay.c`.)

## 6. WebSockets (Out of Scope for v1)

Massive offers WebSocket streams for trades (`T.*`), quotes (`Q.*`), and per-second aggregates (`A.*`) at `wss://socket.massive.com`. They would give sub-second updates instead of our 15s polling cadence.

We deliberately **do not** use WebSockets in v1 because:

1. **Complexity** — connection lifecycle, auth handshake, reconnection with resync, per-connection concurrency limits per plan, separate thread for the WS client.
2. **Tier dependence** — real-time WS is restricted to paid plans; free tier only gets the delayed WS at 15-min lag.
3. **Diminishing return** — a trading simulator with $10k fake cash does not need millisecond-fresh prices. 15s polling makes the UI feel live.
4. **Architecture fit** — REST polling fits cleanly into our existing `MarketDataSource` ABC (a single background `asyncio` task). WebSockets need a separate long-lived connection model.

If a future version needs real-time ticks, the right place to add it is a new `MarketDataSource` implementation alongside `MassiveDataSource`, not a refactor of the interface.

## 7. Authentication: Where the Key Comes From

FinAlly reads the API key from the `MASSIVE_API_KEY` environment variable. The `.env` file at the repo root (gitignored) holds the actual value in development; Docker `--env-file .env` carries it into the container.

The `massive` client also honors a `MASSIVE_API_KEY` env var automatically, so passing `api_key=` explicitly is optional. We pass it explicitly anyway in the factory because it makes the data flow obvious and removes a class of "why is my key not picked up" bugs.

```python
# factory.py pattern
import os

api_key = os.environ.get("MASSIVE_API_KEY", "").strip()
if api_key:
    from massive import RESTClient
    client = RESTClient(api_key=api_key)
else:
    # fall through to the simulator path
    ...
```

## 8. What This Document Does Not Cover

- Options chains, forex, crypto — out of scope; FinAlly only models US equities.
- Historical flat-file dumps (`/flatfiles/`) — overkill for a 10-ticker demo.
- WebSocket sub-protocols beyond what `§6` mentions.
- Authentication via OAuth / signed requests — Massive REST uses a single static key, no signing.

## 9. Sources

- [Massive REST API docs](https://massive.com/docs/rest/stocks/overview)
- [Full Market Snapshot endpoint](https://massive.com/docs/rest/stocks/snapshots/full-market-snapshot)
- [Single Ticker Snapshot endpoint](https://massive.com/docs/rest/stocks/snapshots/single-ticker-snapshot)
- [Previous Close (Aggregates)](https://massive.com/docs/rest/stocks/aggregates/previous-close)
- [Official `massive` Python client (GitHub)](https://github.com/massive-com/client-python)
- [`massive` on PyPI](https://pypi.org/project/massive/)