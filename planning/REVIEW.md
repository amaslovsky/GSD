# FinAlly — Coordinator Review

**Date:** 2026-07-04

Phase 7 closeout. Items written down here are deviations from the
frozen contracts that future iterations should know about.

## Build deviations

### 1. `ENV FINALLY_STATIC_DIR=/app/static` in `Dockerfile`

The Dockerfile did not originally export `FINALLY_STATIC_DIR` for the
runtime; FastAPI defaulted to `<repo>/frontend/out`, which does not
exist inside the container (the static export lives at `/app/static`).
Without the env var, `/` returned 404 even though the build had copied
the export successfully.

**Fix:** added `ENV FINALLY_STATIC_DIR=/app/static` before the CMD in
`Dockerfile`. Confirmed via smoke test:

```
=== / first 250 chars ===
<!DOCTYPE html><!--BBepqcWj4eAWqWl0pDTDF--><html lang="en"><head>...
=== /api/health ===
{"status":"ok","cache_version":20}
=== /nonexistent (SPA fallback) ===
<!DOCTYPE html><!--BBepqcWj4eAWqWl0pDTDF--><html lang="en">...
```

**Why it landed here, not Contract G:** Contract G describes what the
Dockerfile *does*, not what env vars it sets — `FINALLY_STATIC_DIR` is
a FastAPI-side knob the backend already supports. The Dockerfile just
needed to set it. Worth flagging for the next iteration so the
"build the container" checklist includes this env var.

### 2. Coordinator-owned fix to `backend/app/main.py`

When Phase 2 routers returned 4xx from `raise HTTPException(detail=...)`,
FastAPI's default body shape is `{"detail": "..."}` — Contract C
requires `{"error": "..."}`. The Phase 2 deliverables shipped with that
drift.

**Fix:** added two global exception handlers in `app/main.py`:

```python
@app.exception_handler(HTTPException)
async def _http_exception_handler(...): ...

@app.exception_handler(RequestValidationError)
async def _validation_exception_handler(...): ...
```

Both map to `{"error": str}` (validation also includes the
`errors` array for client-side introspection). Confirmed across all
specs: `/api/portfolio/trade` returns `{"error": "..."}` for 400/404.
This is coordinator-owned because the global handlers cross every
endpoint.

### 3. Chat spec reordering in `test/e2e/chat.spec.ts`

Contract E fixes the LLM mock to return `quantity=1` regardless of
the user's prompt. The original test ordered `buy AAPL` first then
`sell 5 AAPL` — but with 1 share held, selling 1 share (the mock's
quantity) succeeds, so the "trade error" assertion was unsatisfiable
with the fixed mock.

**Fix:** moved the sell-with-zero-shares test to the *start* of the
chat suite (before any buy), and added a fresh-volume precondition.
The "hello" no-op test remains last.

### 4. Watchlist spec seed-restore in `test/e2e/watchlist.spec.ts`

`chat.spec.ts` adds PYPL and removes NFLX via the LLM mock, leaving
the watchlist mutated for any subsequent spec that expects the
default 10-ticker seed. The original `watchlist.spec.ts` test #16
(`GET /api/watchlist returns the 10 default tickers`) failed on
re-run because of this bleed.

**Fix:** added an idempotent `restoreSeed(api)` helper at the top
of the GET-seed test. It removes any tickers not in the seed and
re-adds any missing ones — making the seed test order-independent.

### 5. `@types/node` devDependency

`@playwright/test@1.46.0` does not bundle Node types, but
`tsc --noEmit` against `lib: ["ES2022", "DOM"]` still needs `process`
and friends for the SSE reader in `streaming.spec.ts`. Added
`@types/node ^26.1.0` to `test/package.json` devDependencies and
regenerated `package-lock.json`.

## Open questions / follow-ups

None at the close of Phase 6. The full Playwright suite passes
18/18 against the production image with `LLM_MOCK=true` and a
fresh `finally-test-data` volume.

See `planning/INTEGRATION_REPORT.md` for the reproduction command
and coverage matrix.

## Not done (intentionally)

- **Cloud deployment (`deploy/`)** — stretch goal mentioned in
  PLAN.md §11. Out of scope for the local-Docker build.
- **Multi-user support** — schema has `user_id` columns ready but
  no auth/identity layer. Out of scope (single-user app).
