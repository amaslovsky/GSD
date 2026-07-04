/** Streaming tests: SSE market data endpoint + frontend connection dot.

The SSE stream emits `data: <json>\n\n` whenever the price cache version
advances (Contract B). We read raw bytes for the first event so we don't
need to model the EventSource parser in a node-side request fixture.
*/

import { test, expect } from './fixtures';

test('SSE /api/stream/prices emits a price update within 5 seconds', async () => {
  const baseURL = process.env.BASE_URL || 'http://localhost:8000';
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), 5000);
  try {
    const res = await fetch(`${baseURL}/api/stream/prices`, {
      headers: { Accept: 'text/event-stream' },
      signal: ac.signal,
    });
    expect(res.status).toBe(200);
    expect(res.headers.get('content-type')).toContain('text/event-stream');
    const reader = res.body!.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      // Drain complete SSE frames (\n\n terminator) one at a time, skipping
      // any empty snapshots that arrive before the simulator's first tick.
      while (true) {
        const idx = buffer.indexOf('\n\n');
        if (idx < 0) break;
        const frame = buffer.slice(0, idx);
        buffer = buffer.slice(idx + 2);
        const line = frame.split('\n').find((l) => l.startsWith('data: '));
        if (!line) continue;
        const payload = JSON.parse(line.slice('data: '.length));
        const tickers = Object.keys(payload);
        if (tickers.length === 0) continue;
        const somePositive = tickers.some((t) => payload[t].price > 0);
        expect(somePositive).toBe(true);
        await reader.cancel();
        return;
      }
    }
    throw new Error('SSE stream ended before a price update was observed');
  } finally {
    clearTimeout(timer);
  }
});

test('frontend connection dot becomes "connected" within 10 seconds', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('[aria-label="SSE status: connected"]')).toBeVisible({
    timeout: 10_000,
  });
});