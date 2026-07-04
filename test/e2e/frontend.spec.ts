/** Browser-driven frontend integration test.

Walks the full UI:
- page loads with the FinAlly title and connection dot
- watchlist populates from the API
- clicking a watchlist row selects it for the main chart
- chat panel accepts a message and shows the (mocked) assistant reply
- trade bar accepts ticker+qty and updates the positions table

Uses `expect.toPass({ timeout, intervals })` (Playwright 1.46 API) for
retrying assertions that depend on SSE-driven UI state. `expect.poll`
arrived in a later release and is not available in the bundled image.
*/

import { test, expect } from './fixtures';

test.describe.serial('frontend', () => {
  test('loads FinAlly and exercises watchlist, chat, and trade bar', async ({ page }) => {
    await page.goto('/');

    await expect(page).toHaveTitle('FinAlly');

    await expect(page.locator('[aria-label="SSE status: connected"]')).toBeVisible({
      timeout: 10_000,
    });

    const watchlistPrices = page.locator(
      'section:has(h2:text("Watchlist")) span.tabular-nums.text-gray-200'
    );
    await expect(watchlistPrices.first()).toBeVisible({ timeout: 10_000 });

    await expect(async () => {
      const count = await watchlistPrices.count();
      expect(count).toBeGreaterThanOrEqual(5);
    }).toPass({ timeout: 10_000 });

    await expect(async () => {
      const texts = await watchlistPrices.allTextContents();
      const numeric = texts
        .map((t) => Number(t.replace(/[^0-9.]/g, '')))
        .filter((n) => Number.isFinite(n) && n > 0);
      expect(numeric.length).toBeGreaterThanOrEqual(5);
    }).toPass({ timeout: 10_000 });

    await page
      .locator('section:has(h2:text("Watchlist")) >> text=AAPL')
      .first()
      .click();

    await expect(
      page.locator('section:has(h2:text("Main Chart")) canvas').first()
    ).toBeVisible({ timeout: 5_000 });

    const chatInput = page.locator('input[placeholder="Ask FinAlly..."]');
    await chatInput.fill('buy 1 AAPL');
    await page.locator('aside button:has-text("Send")').click();

    await expect(page.locator('text=Mock response to: buy 1 AAPL')).toBeVisible({
      timeout: 15_000,
    });

    const tickerInput = page.locator('footer input[placeholder="TICKER"]');
    const qtyInput = page.locator('footer input[placeholder="Qty"]');
    await tickerInput.fill('AAPL');
    await qtyInput.fill('1');
    await page.locator('footer button:has-text("Buy")').click();

    await expect(
      page.locator('section:has(h2:text("Positions")) tbody tr:has-text("AAPL")')
    ).toBeVisible({ timeout: 10_000 });
  });
});