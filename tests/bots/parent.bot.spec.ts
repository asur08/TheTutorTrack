import { test, expect } from '@playwright/test';

async function loginAsParent(page: any) {
  const response = await page.goto('/testing/login-as-parent', { waitUntil: 'domcontentloaded' });
  if (!response || response.status() === 404) {
    test.skip(true, 'Parent backdoor not available. Start server with APP_ENV=testing.');
  }
}

test.describe('Parent Bot', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsParent(page);
  });

  test('Health Check: Parent Dashboard', async ({ page }) => {
    await expect(page).toHaveURL(/\/parent\/dashboard/);
    
    // Check for child selector or performance view
    const childInfo = page.locator('.child-card, .student-info');
    if (await childInfo.count() === 0) {
       console.log('Bot Note: No child profile linked to this parent yet.');
    }

    // Check for Fee Ledger or Onboarding Wizard
    const feeLedger = page.locator('text=/Fee Ledger/i');
    const wizard = page.locator('text=/Link a Child Now/i');
    if (await feeLedger.count() === 0 && await wizard.count() === 0) {
       console.log('Bot Warning: Fee Ledger or Onboarding Wizard not found.');
    }
  });

  test('Health Check: Performance Reports', async ({ page }) => {
    const reportBtn = page.getByRole('button', { name: /view report/i }).first();
    if (await reportBtn.count() > 0) {
       await reportBtn.click();
       await page.waitForTimeout(1000);
       // Should show some modal or new page
    }
  });
});
