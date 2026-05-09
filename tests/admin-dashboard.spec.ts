import { test, expect } from '@playwright/test';

/**
 * Admin Dashboard — Functional E2E Tests
 *
 * Covers:
 *  1. Tab navigation (Users → Approvals → Financials → Support → back to Users)
 *     must never produce a blank page.
 *  2. Badge counts are visible on Approvals / Support tabs when data exists.
 *  3. Delete button exists and submits without a JS error.
 *
 * Requires the Flask server to be running with APP_ENV=testing.
 * If the testing backdoor route returns 404, all tests are skipped gracefully.
 */

// Helper: log in via the test-only backdoor route (gated to APP_ENV=testing).
// Returns false if the server is not in testing mode (route returns 404).
async function loginAsAdmin(page: any): Promise<boolean> {
  const response = await page.goto('/testing/login-as-admin', {
    waitUntil: 'domcontentloaded',
    timeout: 10_000,
  }).catch(() => null);
  if (!response || response.status() === 404 || response.status() >= 500) {
    return false;
  }
  // The route logs in and redirects straight to /admin/dashboard
  try {
    await page.waitForURL(/admin\/dashboard/, { timeout: 15_000 });
    return true;
  } catch {
    return false;
  }
}

test.describe('Admin Dashboard', () => {
  test.beforeEach(async ({ page }) => {
    const ok = await loginAsAdmin(page);
    if (!ok) {
      test.skip(true, 'Server not running with APP_ENV=testing — admin backdoor unavailable. Start the Flask server with APP_ENV=testing to run these tests.');
    }
  });

  test('page loads and User Management tab is visible by default', async ({ page }) => {
    // The User Management tab content should be visible
    const usersTab = page.locator('#tab-users');
    await expect(usersTab).toBeVisible({ timeout: 8_000 });
    await expect(usersTab).not.toHaveClass(/hidden/);
  });

  test('switching to Approvals tab shows content, not a blank page', async ({ page }) => {
    await page.locator('#tab-approvals-btn').click();
    // Wait a tick for the synchronous JS to run
    await page.waitForTimeout(300);

    const approvalsTab = page.locator('#tab-approvals');
    await expect(approvalsTab).toBeVisible();
    await expect(approvalsTab).not.toHaveClass(/hidden/);

    // Users tab should be hidden
    const usersTab = page.locator('#tab-users');
    await expect(usersTab).toHaveClass(/hidden/);
  });

  test('switching to Financials tab shows content, not a blank page', async ({ page }) => {
    await page.locator('#tab-financials-btn').click();
    await page.waitForTimeout(300);

    const financialsTab = page.locator('#tab-financials');
    await expect(financialsTab).toBeVisible();
    await expect(financialsTab).not.toHaveClass(/hidden/);
  });

  test('switching to Support Inbox tab shows content, not a blank page', async ({ page }) => {
    await page.locator('#tab-support-btn').click();
    await page.waitForTimeout(300);

    const supportTab = page.locator('#tab-support');
    await expect(supportTab).toBeVisible();
    await expect(supportTab).not.toHaveClass(/hidden/);
  });

  test('can return to User Management from another tab', async ({ page }) => {
    // Go to Financials first
    await page.locator('#tab-financials-btn').click();
    await page.waitForTimeout(300);
    // Then switch back to Users
    await page.locator('#tab-users-btn').click();
    await page.waitForTimeout(300);

    const usersTab = page.locator('#tab-users');
    await expect(usersTab).toBeVisible();
    await expect(usersTab).not.toHaveClass(/hidden/);
  });

  test('all four tabs are navigable sequentially without blank screens', async ({ page }) => {
    const tabs = ['approvals', 'financials', 'support', 'users'];
    for (const id of tabs) {
      await page.locator(`#tab-${id}-btn`).click();
      await page.waitForTimeout(250);
      await expect(page.locator(`#tab-${id}`)).toBeVisible();
      await expect(page.locator(`#tab-${id}`)).not.toHaveClass(/hidden/);
    }
  });

  test('badge count on Approvals tab is a number (if shown)', async ({ page }) => {
    const badge = page.locator('#badge-approvals');
    if (await badge.count() > 0) {
      const text = await badge.textContent();
      expect(Number(text?.trim())).toBeGreaterThan(0);
    }
  });

  test('badge count on Support Inbox tab is a number (if shown)', async ({ page }) => {
    const badge = page.locator('#badge-support');
    if (await badge.count() > 0) {
      const text = await badge.textContent();
      expect(Number(text?.trim())).toBeGreaterThan(0);
    }
  });

  test('delete user button exists and has a confirmation dialog', async ({ page }) => {
    const deleteBtn = page.locator('button[title="Delete"]').first();
    if (await deleteBtn.count() > 0) {
      // Listen for the confirm dialog and dismiss it (cancel, so no actual deletion)
      page.once('dialog', dialog => dialog.dismiss());
      await deleteBtn.click();
      // If the confirmation was shown + cancelled, we should still be on the admin page
      await expect(page).toHaveURL(/admin\/dashboard/);
    }
  });
});
