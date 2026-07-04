/** Portfolio valuation shape (Contract C) + snapshot history (Contract D). */

import { test, expect } from './fixtures';

test('GET /api/portfolio returns positions with correct P&L math', async ({ api }) => {
  // Try to seed at least one NVDA share. Either outcome is fine — the math
  // assertion below is invariant to whether the seed succeeded.
  const seed = await api.post('/api/portfolio/trade', {
    data: { ticker: 'NVDA', quantity: 1, side: 'buy' },
  });
  expect([200, 400]).toContain(seed.status());

  const res = await api.get('/api/portfolio');
  expect(res.status()).toBe(200);
  const body = await res.json();

  expect(typeof body.cash_balance).toBe('number');
  expect(typeof body.total_value).toBe('number');
  expect(typeof body.unrealized_pnl).toBe('number');
  expect(Array.isArray(body.positions)).toBe(true);

  for (const p of body.positions) {
    const expectedMarketValue = p.quantity * p.current_price;
    const expectedCostBasis = p.quantity * p.avg_cost;
    const expectedUnrealized = expectedMarketValue - expectedCostBasis;
    expect(p.market_value).toBeCloseTo(expectedMarketValue, 6);
    expect(p.unrealized_pnl).toBeCloseTo(expectedUnrealized, 6);
    if (p.avg_cost > 0) {
      const expectedChangePct =
        ((p.current_price - p.avg_cost) / p.avg_cost) * 100;
      expect(p.change_percent).toBeCloseTo(expectedChangePct, 6);
    }
  }
});

test('GET /api/portfolio/history returns at least one snapshot', async ({ api }) => {
  const res = await api.get('/api/portfolio/history');
  expect(res.status()).toBe(200);
  const body = await res.json();
  expect(Array.isArray(body.snapshots)).toBe(true);
  expect(body.snapshots.length).toBeGreaterThan(0);
  const first = body.snapshots[0];
  expect(typeof first.total_value).toBe('number');
  expect(typeof first.recorded_at).toBe('string');
});