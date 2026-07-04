/** Shared Playwright fixtures for FinAlly integration tests.

The compose test stack provides a fresh `finally-test-data` volume per run.
Tests are written to be order-independent and use unique tickers (PYPL,
NFLX, ZZZZ) when mutating state so leftover rows from prior tests do not
conflict with the default seed.
*/

import { test as base, expect, type APIRequestContext } from '@playwright/test';

export type Fixtures = {
  api: APIRequestContext;
};

export const test = base.extend<Fixtures>({
  api: async ({ request }, use) => {
    await use(request);
  },
});

export { expect };