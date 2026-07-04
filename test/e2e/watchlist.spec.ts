/** Watchlist CRUD (Contract C).

Tests are order-resilient: each test that depends on the default 10-ticker
seed calls `restoreSeed` first so prior specs (notably chat.spec.ts, which
adds PYPL and removes NFLX via the LLM mock) cannot bleed state in.
PYPL is used for add/delete tests because it's not in the default seed.
*/

import { test, expect } from './fixtures';
import type { APIRequestContext } from '@playwright/test';

const SEED = ['AAPL', 'AMZN', 'GOOGL', 'JPM', 'META', 'MSFT', 'NFLX', 'NVDA', 'TSLA', 'V'];

async function restoreSeed(api: APIRequestContext) {
  // Get current tickers, then remove any extras and re-add any missing seed entries.
  const list = await api.get('/api/watchlist');
  const listBody = await list.json();
  const current: string[] = listBody.watchlist.map((r: { ticker: string }) => r.ticker);
  for (const t of current) {
    if (!SEED.includes(t)) {
      await api.delete(`/api/watchlist/${t}`);
    }
  }
  for (const t of SEED) {
    if (!current.includes(t)) {
      await api.post('/api/watchlist', { data: { ticker: t } });
    }
  }
}

test('GET /api/watchlist returns the 10 default tickers', async ({ api }) => {
  await restoreSeed(api);
  const res = await api.get('/api/watchlist');
  expect(res.status()).toBe(200);
  const body = await res.json();
  expect(Array.isArray(body.watchlist)).toBe(true);
  expect(body.watchlist.length).toBe(10);
  // restoreSeed guarantees only SEED tickers are present, but their
  // stored order is the seed order — sort both sides for a stable check.
  const tickers = body.watchlist.map((r: { ticker: string }) => r.ticker).sort();
  expect(tickers).toEqual([...SEED].sort());
});

test('POST /api/watchlist adds a ticker; second add returns 400', async ({ api }) => {
  // Idempotent precondition: ensure PYPL is absent (chat.spec.ts may have left it).
  const preDel = await api.delete('/api/watchlist/PYPL');
  expect([200, 404]).toContain(preDel.status());

  const add = await api.post('/api/watchlist', { data: { ticker: 'PYPL' } });
  expect(add.status()).toBe(200);
  const addBody = await add.json();
  expect(addBody).toEqual({ ticker: 'PYPL', added: true });

  const list = await api.get('/api/watchlist');
  const listBody = await list.json();
  expect(listBody.watchlist.find((r: { ticker: string }) => r.ticker === 'PYPL')).toBeTruthy();

  const dup = await api.post('/api/watchlist', { data: { ticker: 'PYPL' } });
  expect(dup.status()).toBe(400);
  const dupBody = await dup.json();
  expect(dupBody.error).toBeTruthy();
});

test('DELETE /api/watchlist/{ticker} removes a ticker; second delete returns 404', async ({ api }) => {
  // First make sure PYPL is present (idempotent — ignore 400 if a prior test left it).
  const preAdd = await api.post('/api/watchlist', { data: { ticker: 'PYPL' } });
  expect([200, 400]).toContain(preAdd.status());

  const del = await api.delete('/api/watchlist/PYPL');
  expect(del.status()).toBe(200);
  const delBody = await del.json();
  expect(delBody).toEqual({ ticker: 'PYPL', removed: true });

  const list = await api.get('/api/watchlist');
  const listBody = await list.json();
  expect(listBody.watchlist.find((r: { ticker: string }) => r.ticker === 'PYPL')).toBeFalsy();

  const dup = await api.delete('/api/watchlist/PYPL');
  expect(dup.status()).toBe(404);
  const dupBody = await dup.json();
  expect(dupBody.error).toBeTruthy();
});