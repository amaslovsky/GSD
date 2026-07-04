/** Health endpoint smoke test (Contract C). */

import { test, expect } from './fixtures';

test('GET /api/health returns ok', async ({ api }) => {
  const res = await api.get('/api/health');
  expect(res.status()).toBe(200);
  const body = await res.json();
  expect(body.status).toBe('ok');
});