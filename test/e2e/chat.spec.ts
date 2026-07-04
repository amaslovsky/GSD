/** Chat round-trip with LLM_MOCK=true.

The mock is keyword-driven (Contract E):
- "buy"  in message → 1 AAPL buy, qty 1
- "sell" in message → 1 AAPL sell, qty 1
- "add"  in message → watchlist add PYPL
- "remove" in message → watchlist remove NFLX
- else → message only, no actions

These tests are SERIAL because later cases depend on state left by earlier
ones (e.g. the sell-error case must run BEFORE the buy so AAPL has 0 shares).
*/

import { test, expect } from './fixtures';

test.describe.serial('chat (LLM_MOCK)', () => {
  test('sell AAPL with zero shares produces a trade error', async ({ api }) => {
    // The mock emits a 1-share AAPL sell for any message containing
    // "sell" (Contract E). With no AAPL position yet, the trade
    // executor rejects it for insufficient shares.
    const res = await api.post('/api/chat', { data: { message: 'sell AAPL' } });
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body.trades_executed.length).toBe(0);
    expect(body.trade_errors.length).toBe(1);
    const err = body.trade_errors[0];
    expect(err.ticker).toBe('AAPL');
    expect(err.side).toBe('sell');
    expect(err.quantity).toBe(1);
    expect(err.error).toBeTruthy();
  });

  test('buy 1 AAPL executes a 1-share AAPL buy and updates portfolio', async ({ api }) => {
    const portBefore = await api.get('/api/portfolio');
    const aaplBefore = (await portBefore.json()).positions.find(
      (p: { ticker: string }) => p.ticker === 'AAPL'
    );
    const qtyBefore = aaplBefore ? (aaplBefore.quantity as number) : 0;

    const res = await api.post('/api/chat', { data: { message: 'buy 1 AAPL' } });
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body.user_message).toBe('buy 1 AAPL');
    expect(body.assistant_message).toContain('Mock response to: buy 1 AAPL');
    expect(body.trades_executed.length).toBe(1);
    const t = body.trades_executed[0];
    expect(t.ticker).toBe('AAPL');
    expect(t.side).toBe('buy');
    expect(t.quantity).toBe(1);
    expect(typeof t.price).toBe('number');
    expect(t.price).toBeGreaterThan(0);
    expect(body.trade_errors.length).toBe(0);

    // Portfolio position has grown by the executed quantity (1 share).
    const port = await api.get('/api/portfolio');
    const portBody = await port.json();
    const aapl = portBody.positions.find(
      (p: { ticker: string }) => p.ticker === 'AAPL'
    );
    expect(aapl).toBeTruthy();
    expect(aapl.quantity).toBeCloseTo(qtyBefore + 1, 4);
  });

  test('add PYPL executes a watchlist add', async ({ api }) => {
    // Make sure PYPL isn't already on the watchlist from a previous test.
    const before = await api.delete('/api/watchlist/PYPL');
    expect([200, 404]).toContain(before.status());

    const res = await api.post('/api/chat', { data: { message: 'add PYPL' } });
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body.watchlist_changes_executed.length).toBe(1);
    expect(body.watchlist_changes_executed[0]).toEqual({
      ticker: 'PYPL',
      action: 'add',
    });
    expect(body.trades_executed.length).toBe(0);

    const list = await api.get('/api/watchlist');
    const listBody = await list.json();
    expect(
      listBody.watchlist.find((r: { ticker: string }) => r.ticker === 'PYPL')
    ).toBeTruthy();
  });

  test('remove NFLX executes a watchlist remove', async ({ api }) => {
    // Ensure NFLX is on the watchlist (default seed includes it).
    const before = await api.post('/api/watchlist', { data: { ticker: 'NFLX' } });
    expect([200, 400]).toContain(before.status());

    const res = await api.post('/api/chat', { data: { message: 'remove NFLX' } });
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body.watchlist_changes_executed.length).toBe(1);
    expect(body.watchlist_changes_executed[0]).toEqual({
      ticker: 'NFLX',
      action: 'remove',
    });
    expect(body.trades_executed.length).toBe(0);

    const list = await api.get('/api/watchlist');
    const listBody = await list.json();
    expect(
      listBody.watchlist.find((r: { ticker: string }) => r.ticker === 'NFLX')
    ).toBeFalsy();
  });

  test('hello produces no trades and no watchlist changes', async ({ api }) => {
    const res = await api.post('/api/chat', { data: { message: 'hello' } });
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body.trades_executed.length).toBe(0);
    expect(body.watchlist_changes_executed.length).toBe(0);
    expect(body.trade_errors.length).toBe(0);
    expect(body.assistant_message).toBe('Mock response to: hello');
  });
});