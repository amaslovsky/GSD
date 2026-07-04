# FinAlly — AI Trading Workstation

A Bloomberg-terminal-inspired trading simulator with an AI copilot. Live-streaming
prices, a simulated portfolio, and an LLM chat assistant that can analyze positions
and execute trades on your behalf.

Built as the capstone project for an agentic AI coding course.

## Features

- Live price streaming (SSE) for a watchlist of 10 default tickers
- Simulated portfolio with $10,000 virtual cash, fractional shares, instant fills
- Portfolio heatmap and P&L chart backed by historical snapshots
- AI chat assistant (LiteLLM -> OpenRouter -> Cerebras) with structured output
  and auto-execution of LLM-requested trades and watchlist changes
- Dark, data-dense UI with green/red price-flash animations
- Built-in market-data simulator; optional Massive (Polygon.io) REST client

## Stack

- **Frontend** — Next.js (TypeScript), static export, Tailwind CSS
- **Backend** — FastAPI (Python 3.12, `uv`)
- **Database** — SQLite (single file, volume-mounted)
- **Realtime** — Server-Sent Events
- **LLM** — LiteLLM via OpenRouter on Cerebras inference, structured outputs
- **Deployment** — Single multi-stage Docker container on port 8000

## Quick Start

```bash
# 1. Add your OpenRouter key (required) and optional Massive key to .env
cp .env.example .env  # then edit

# 2. Build and run
docker build -t finally .
docker run -v finally-data:/app/db -p 8000:8000 --env-file .env finally
```

Open <http://localhost:8000>.

Platform-specific start/stop wrappers live in `scripts/`:

- `scripts/start_mac.sh` / `scripts/stop_mac.sh`
- `scripts/start_windows.ps1` / `scripts/stop_windows.ps1`

## Environment

| Variable | Required | Description |
|---|---|---|
| `OPENROUTER_API_KEY` | yes | Used for the AI chat assistant |
| `MASSIVE_API_KEY` | no | If set, real market data via Massive REST; otherwise the built-in simulator runs |
| `LLM_MOCK` | no | Set to `true` for deterministic mock LLM responses (testing, no key needed) |

## Layout

```
frontend/   Next.js static-export app
backend/    FastAPI + uv Python project
planning/   Project specification and agent reference docs (PLAN.md)
scripts/    Docker start/stop wrappers
test/       Playwright E2E suite + docker-compose.test.yml
db/         SQLite volume-mount target (gitignored except .gitkeep)
```

See `planning/PLAN.md` for the full specification.

## Testing

```bash
# Backend unit tests
cd backend && uv run pytest

# E2E (mocked LLM, separate compose file)
cd test && docker compose -f docker-compose.test.yml up
```

## License

MIT — see `LICENSE`.
