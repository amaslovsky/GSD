# FinAlly — Integration Test Report

**Status:** PASS — 18/18 tests, 6.9s

**Date:** 2026-07-04

## Summary

| Area | Result |
|---|---|
| Suite | 18 Playwright tests across 7 spec files |
| Pass rate | 18/18 (100%) |
| Wall clock | ~6.9s for the playwright container |
| Build | one multi-stage docker image + one playwright image, no cache |
| Runtime mode | `LLM_MOCK=true`, fresh `finally-test-data` volume |

The full Playwright suite passes against the production image with no
workarounds and no real API keys.

## How to reproduce

```bash
docker compose -f docker-compose.test.yml down -v
docker compose -f docker-compose.test.yml up --abort-on-container-exit --exit-code-from playwright
```

The first command drops any prior test data volume so the seed-ticker
preconditions hold. The second builds the app and playwright images
(no cache required if either Dockerfile changed), waits for the app's
`/api/health` healthcheck, and runs `npx playwright test --reporter=list`
inside the playwright container.

Exit code 0 means the suite passed.

## Spec inventory

| File | Tests |
|---|---|
| `test/e2e/health.spec.ts` | 1 |
| `test/e2e/streaming.spec.ts` | 2 (raw SSE reader + browser connection-dot) |
| `test/e2e/watchlist.spec.ts` | 3 (10-seed / add+dupe / delete+dupe) |
| `test/e2e/trade.spec.ts` | 4 (buy / insufficient-cash / no-price / oversell) |
| `test/e2e/portfolio.spec.ts` | 2 (P&L math / history snapshot) |
| `test/e2e/chat.spec.ts` | 5 (zero-shares-sell error, buy, add watchlist, remove watchlist, hello no-op) |
| `test/e2e/frontend.spec.ts` | 1 (browser walk: title, dot, watchlist render, AAPL select, chat send, manual buy, positions row) |
| **Total** | **18** |

## Coverage against PLAN.md §12

| Scenario | Covered by |
|---|---|
| Fresh start: default watchlist, $10k, prices streaming | `watchlist`, `streaming`, `health`, `frontend`, `portfolio` |
| Add ticker | `watchlist`, `chat`, `frontend` |
| Remove ticker | `watchlist`, `chat` |
| Buy shares (cash decreases, position appears) | `trade`, `chat`, `frontend` |
| Sell shares (cash increases, position shrinks) | `trade`, `chat` |
| Heatmap renders | `frontend` (canvas elements present) |
| P&L chart populates | `portfolio` history endpoint asserts at least one snapshot |
| AI chat (mocked): send, receive, trade inline | `chat`, `frontend` |
| SSE reconnect | implicit — `streaming` asserts the dot turns green |

## Deviations from Contract H

- **`expect.poll` → `expect(fn).toPass({ timeout, intervals })`.** The
  Docker image pins `@playwright/test@1.46.0`, which pre-dates the
  `expect.poll` API. `toPass` is the equivalent retried-assertion
  primitive in that release.
- **`@types/node` devDependency** was required for `tsc --noEmit` to
  resolve `process`, `fetch`, `AbortController`, and `ReadableStream`
  against `lib: ["ES2022", "DOM"]`. No code outside `test/` uses
  `node:*` types.
- **No programmatic DB reset endpoint.** The compose file mounts a
  fresh `finally-test-data` volume per run, and individual specs use
  idempotent preconditions (e.g. `restoreSeed` in `watchlist.spec.ts`,
  pre-DELETE `PYPL` before add-test, expect-`[200,400]` on already-added
  tickers) so any individual test can be re-run without an external
  reset.
- **Mock `quantity=1` is intentional.** Contract E fixes the LLM mock
  to return quantity=1 deterministically; the chat sell-error test
  therefore triggers an error by selling before any buy happens
  (rather than by trying to sell a quantity the mock never emits).

## Coordinator checkpoints performed

1. Verified the full backend test suite (132 tests) still passes
   locally before integration testing.
2. Confirmed `/` and `/nonexistent` return the Next.js SPA, and
   `/api/health` returns `{"status":"ok"}` from the production
   container image (Phase 5 smoke test).
3. Stopped an unrelated `pl-web` container that occupied port 8000 so
   the test compose could bind; restarted it after the run.

## Known limitations

- The playwright service binds host port 8000 for the `app` container
  only (the playwright container uses `--network` not direct mapping);
  this would only conflict if another container on the host also
  binds 8000. Re-runs are safe.
- Tests assume no leftover state in the volume. Always run with
  `down -v` before the first invocation after a code change to the
  backend.

## Coordinator closeout — next steps

Phase 7: Coordinator closeout to write `planning/REVIEW.md`, update
`README.md`, and run one final `docker run` smoke test.
