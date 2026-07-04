# FinAlly — Team Contracts (frozen for this build)

This is the source of truth for all cross-slice contracts. The coordinator owns this file. Any agent may read it; only the coordinator may edit it.

## File Ownership

| Role | Files |
|---|---|
| Coordinator | `backend/app/main.py`, `backend/app/routers/__init__.py`, `backend/app/__init__.py`, `planning/TEAM_PLAN.md` |
| DB Engineer | `backend/db/schema.sql`, `backend/db/seed.py`, `backend/app/db.py`, `backend/tests/conftest.py`, `backend/tests/test_db*.py`, `backend/pyproject.toml` |
| Backend API Engineer | `backend/app/market/**`, `backend/app/portfolio/**`, `backend/app/watchlist/**`, `backend/app/snapshots.py`, `backend/app/routers/{market,portfolio,watchlist,health}.py`, `backend/tests/test_market*.py`, `backend/tests/test_portfolio*.py`, `backend/tests/test_watchlist*.py`, `backend/tests/test_api*.py` |
| LLM Engineer | `backend/app/llm/**`, `backend/app/routers/chat.py`, `backend/tests/test_llm*.py`, `backend/tests/test_chat.py` |
| Frontend Engineer | everything under `frontend/` |
| DevOps Engineer | `Dockerfile`, `docker-compose.yml`, `docker-compose.test.yml`, `.env.example`, `.dockerignore`, `scripts/*`, `test/Dockerfile.playwright` |
| Integration Tester | `test/package.json`, `test/playwright.config.ts`, `test/tsconfig.json`, `test/e2e/**` |

Conflict rule: an agent never edits a file outside its column without asking the coordinator.

## Contract A — Database schema

SQLite file at `db/finally.db`. Schema in `backend/db/schema.sql`:

```
users_profile(id TEXT PRIMARY KEY, cash_balance REAL NOT NULL DEFAULT 10000.0, created_at TEXT NOT NULL)
watchlist(id TEXT PRIMARY KEY, user_id TEXT NOT NULL DEFAULT 'default', ticker TEXT NOT NULL, added_at TEXT NOT NULL,
          UNIQUE(user_id, ticker))
positions(id TEXT PRIMARY KEY, user_id TEXT NOT NULL DEFAULT 'default', ticker TEXT NOT NULL,
          quantity REAL NOT NULL, avg_cost REAL NOT NULL, updated_at TEXT NOT NULL,
          UNIQUE(user_id, ticker))
trades(id TEXT PRIMARY KEY, user_id TEXT NOT NULL DEFAULT 'default', ticker TEXT NOT NULL,
       side TEXT NOT NULL CHECK (side IN ('buy','sell')), quantity REAL NOT NULL, price REAL NOT NULL,
       executed_at TEXT NOT NULL)
portfolio_snapshots(id TEXT PRIMARY KEY, user_id TEXT NOT NULL DEFAULT 'default',
                    total_value REAL NOT NULL, recorded_at TEXT NOT NULL)
chat_messages(id TEXT PRIMARY KEY, user_id TEXT NOT NULL DEFAULT 'default',
              role TEXT NOT NULL CHECK (role IN ('user','assistant')), content TEXT NOT NULL,
              actions TEXT, created_at TEXT NOT NULL)
```

Use UUIDs as text PKs (uuid4). Use ISO 8601 UTC timestamps. WAL mode, foreign_keys=ON.

Seed: one users_profile row `('default', 10000.0, <now>)`; ten watchlist rows for AAPL, GOOGL, MSFT, AMZN, TSLA, NVDA, META, JPM, V, NFLX. Seed is idempotent.

## Contract B — Market data wire format

`backend/app/market/models.py` exposes:

```python
@dataclass(frozen=True, slots=True)
class PriceUpdate:
    ticker: str
    price: float
    previous_price: float
    timestamp: float  # unix seconds

    @property
    def change(self) -> float: ...
    @property
    def change_percent(self) -> float: ...
    @property
    def direction(self) -> str:  # 'up' | 'down' | 'flat'
```

`PriceCache.update(ticker, price, timestamp=None)` computes `previous_price` from prior cached value (or `price` if none).

SSE event body (one event per `cache.version` advance):

```json
{
  "AAPL": {"ticker": "AAPL", "price": 195.12, "previous_price": 195.10, "timestamp": 1735689600.123,
           "change": 0.02, "change_percent": 0.0103, "direction": "up"},
  ...
}
```

Push cadence: when `cache.version` advances, push immediately; otherwise sleep 500ms.

## Contract C — REST API shapes

```
GET  /api/health
  200 → {"status": "ok", "cache_version": int}

GET  /api/portfolio
  200 → {
    "cash_balance": float,
    "total_value": float,
    "unrealized_pnl": float,
    "positions": [
      {"ticker": str, "quantity": float, "avg_cost": float,
       "current_price": float, "market_value": float,
       "unrealized_pnl": float, "change_percent": float}
    ]
  }

POST /api/portfolio/trade
  body: {"ticker": str, "quantity": float, "side": "buy"|"sell"}
  200 → {"trade_id": str, "ticker", "side", "quantity", "price",
         "cash_balance_after": float, "executed_at": str}
  400 → {"error": str}
  404 → {"error": str}

GET  /api/portfolio/history
  200 → {"snapshots": [{"recorded_at": str, "total_value": float}]}

GET  /api/watchlist
  200 → {"watchlist": [
    {"ticker": str, "price": float|null, "change_percent": float|null,
     "direction": "up"|"down"|"flat"|null}
  ]}

POST /api/watchlist
  body: {"ticker": str}
  200 → {"ticker": str, "added": true}
  400 → {"error": str}

DELETE /api/watchlist/{ticker}
  200 → {"ticker": str, "removed": true}
  404 → {"error": str}

POST /api/chat
  body: {"message": str}
  200 → {
    "user_message": str,
    "assistant_message": str,
    "trades_executed": [{"trade_id", "ticker", "side", "quantity", "price"}],
    "watchlist_changes_executed": [{"ticker", "action"}],
    "trade_errors": [{"ticker", "side", "quantity", "error"}]
  }
```

## Contract D — Trade executor

- Buy: needs `cash >= quantity * price`. Fill at `cache.get_price(ticker)`; 404 if absent. Deducts cash, upserts position (avg_cost = weighted average), inserts trade row, records a portfolio snapshot.
- Sell: needs `position.quantity >= quantity`. Fill at cache price; 404 if absent. Adds cash, reduces quantity (deletes row at 0), inserts trade row, records a snapshot.
- Fractional shares allowed. Snapshot also taken every 30s by background task.

## Contract E — LLM

- Provider: LiteLLM → OpenRouter → Cerebras. Model `openrouter/openai/gpt-oss-120b`. Auth: `OPENROUTER_API_KEY` env var.
- `LLM_MOCK=true` short-circuits to a deterministic mock (no API call). Required for tests.
- System prompt is "You are FinAlly, an AI trading assistant." plus injected portfolio context (cash, total value, positions with P&L, watchlist with prices).
- Last 20 chat_messages loaded as conversation history.
- Structured output schema (must parse to this shape):

```json
{
  "message": "string (required)",
  "trades": [{"ticker": "string", "side": "buy|sell", "quantity": "number"}],
  "watchlist_changes": [{"ticker": "string", "action": "add|remove"}]
}
```

- Trades and watchlist_changes auto-execute through the same service-layer code paths as manual calls. Failures collected into `trade_errors` and appended to the assistant message.

## Contract F — Frontend

- Next.js 14+ App Router, TypeScript, Tailwind. `next.config.mjs` sets `output: 'export'`.
- Dark theme tokens: `bg-[#0d1117]`, `text-[#ecad0a]`, `text-[#209dd7]`, `bg-[#753991]`, `border-gray-800`.
- Layout (CSS grid, single screen):
  - Header: total portfolio value (live), cash, connection dot (green/yellow/red).
  - Left ~25%: Watchlist panel (rows: ticker + price + change% + sparkline canvas, last 60 ticks from SSE).
  - Center ~50%: Main chart (selected ticker from watchlist, accumulated prices) + portfolio heatmap (treemap, sized by weight, green/red by P&L) + P&L line chart (from /api/portfolio/history).
  - Right ~25%: Chat panel (scrollable messages, input box, loading indicator, inline trade-execution chips).
  - Bottom full-width: Trade bar (ticker + quantity inputs + Buy/Sell).
  - Positions table below heatmap, full-width.
- Price flash: on SSE event, add `bg-green-900/40` or `bg-red-900/40` for 500ms.
- All API calls: `fetch('/api/...')`. SSE: native `EventSource('/api/stream/prices')`.

## Contract G — DevOps

- Multi-stage Dockerfile. Stage 1: `node:20-slim`, build Next.js static export. Stage 2: `python:3.12-slim` + uv, copy backend, copy frontend/out into /app/static, copy db/.gitkeep into /app/db, CMD uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1.
- docker-compose.yml: single `finally` service, port 8000:8000, volume `finally-data:/app/db`, env from `.env`.
- docker-compose.test.yml: app service (with `LLM_MOCK=true`) + playwright service (builds test/Dockerfile.playwright, runs `npx playwright test --reporter=list`).
- scripts/{start,stop}_mac.sh and {start,stop}_windows.ps1: idempotent, open browser on start.
- .env.example with OPENROUTER_API_KEY=, MASSIVE_API_KEY=, LLM_MOCK=false (commented).

## Contract H — Integration tests

- Playwright in test/. Fresh volume per run. All scenarios with LLM_MOCK=true.
- Scenarios: health, streaming (SSE emits within 2s), watchlist add/remove, buy/sell (cash delta, position appears), portfolio response shape, chat (mocked) round-trip, SSE reconnect.