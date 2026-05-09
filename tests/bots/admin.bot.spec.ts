import { test, expect } from '@playwright/test';

async function loginAsAdmin(page: any) {
  const response = await page.goto('/testing/login-as-admin', { waitUntil: 'domcontentloaded' });
  if (!response || response.status() === 404) {
    test.skip(true, 'Admin backdoor not available. Start server with APP_ENV=testing.');
  }
}

test.describe('Admin Bot', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsAdmin(page);
  });

  test('Health Check: Dashboard & Navigation', async ({ page }) => {
    await expect(page).toHaveURL(/admin\/dashboard/);

    const tabs = ['users', 'approvals', 'financials', 'support'];
    for (const tab of tabs) {
      const btn = page.locator(`#tab-${tab}-btn`);
      if (await btn.isVisible()) {
        await btn.click();
        await page.waitForTimeout(300);
        const content = page.locator(`#tab-${tab}`);
        await expect(content).toBeVisible();
        await expect(content).not.toHaveClass(/hidden/);
        
        const innerText = await content.innerText();
        if (innerText.trim().length < 5) {
           console.log(`Bot Warning: Tab ${tab} appears almost empty.`);
        }
      }
    }
  });

  test('Health Check: User List Visibility', async ({ page }) => {
    await page.locator('#tab-users-btn').click();
    // Admin dashboard uses .data-row for user items
    const rows = page.locator('.data-row');
    if (await rows.count() === 0) {
       console.log('Bot Note: No users found in the list.');
    } else {
       await expect(rows.first()).toBeVisible();
    }
  });
});
