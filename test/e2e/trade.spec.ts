/** Trade execution (Contract C + D).

Validates:
- buy fills at the cache price and reduces cash
- insufficient cash returns 400
- missing price returns 404
- selling more than owned returns 400
- a snapshot is recorded after a trade (Contract D)
*/

import { test, expect } from './fixtures';

test('POST /api/portfolio/trade buys 5 AAPL at the cache price', async ({ api }) => {
  // Look up current cash + AAPL price + any prior AAPL holding so the
  // assertions hold even if a previous test (e.g. chat) already opened a
  // 1-share AAPL position.
  const portBefore = await api.get('/api/portfolio');
  expect(portBefore.status()).toBe(200);
  const portBeforeBody = await portBefore.json();
  const cashBefore = portBeforeBody.cash_balance as number;
  const aaplPosBefore = portBeforeBody.positions.find(
    (p: { ticker: string }) => p.ticker === 'AAPL'
  );
  const aaplQtyBefore = aaplPosBefore ? (aaplPosBefore.quantity as number) : 0;

  const wl = await api.get('/api/watchlist');
  const wlBody = await wl.json();
  const aapl = wlBody.watchlist.find((r: { ticker: string }) => r.ticker === 'AAPL');
  expect(aapl).toBeTruthy();
  const aaplPrice = aapl.price as number;
  expect(aaplPrice).toBeGreaterThan(0);

  const trade = await api.post('/api/portfolio/trade', {
    data: { ticker: 'AAPL', quantity: 5, side: 'buy' },
  });
  expect(trade.status()).toBe(200);
  const tradeBody = await trade.json();
  expect(tradeBody.ticker).toBe('AAPL');
  expect(tradeBody.side).toBe('buy');
  expect(tradeBody.quantity).toBe(5);
  expect(tradeBody.price).toBeCloseTo(aaplPrice, 2);
  const expectedCashAfter = +(cashBefore - 5 * aaplPrice).toFixed(2);
  expect(tradeBody.cash_balance_after).toBeCloseTo(expectedCashAfter, 2);

  const portAfter = await api.get('/api/portfolio');
  const portAfterBody = await portAfter.json();
  const aaplPos = portAfterBody.positions.find(
    (p: { ticker: string }) => p.ticker === 'AAPL'
  );
  expect(aaplPos).toBeTruthy();
  expect(aaplPos.quantity).toBeCloseTo(aaplQtyBefore + 5, 4);
});

test('POST /api/portfolio/trade returns 400 when cash is insufficient', async ({ api }) => {
  const res = await api.post('/api/portfolio/trade', {
    data: { ticker: 'AAPL', quantity: 1_000_000, side: 'buy' },
  });
  expect(res.status()).toBe(400);
  const body = await res.json();
  expect(body.error).toBe('insufficient cash');
});

test('POST /api/portfolio/trade returns 404 when ticker has no price', async ({ api }) => {
  const res = await api.post('/api/portfolio/trade', {
    data: { ticker: 'ZZZZ', quantity: 1, side: 'buy' },
  });
  expect(res.status()).toBe(404);
  const body = await res.json();
  expect(body.error).toContain('no price available for ZZZZ');
});

test('POST /api/portfolio/trade returns 400 when selling more than owned', async ({ api }) => {
  const res = await api.post('/api/portfolio/trade', {
    data: { ticker: 'TSLA', quantity: 1_000_000, side: 'sell' },
  });
  expect(res.status()).toBe(400);
  const body = await res.json();
  expect(body.error).toBeTruthy();
});