import { test, expect } from '@playwright/test';
import { updateSharedState } from './utils';

test.describe('Admin Bot', () => {
  test('Health Check: Admin Dashboard', async ({ page }) => {
    await page.goto('/testing/login-as-admin');
    await page.waitForURL('**/admin/dashboard');
    await expect(page.locator('h1:has-text("Admin")')).toBeAttached();
    updateSharedState('last_url', page.url());
  });

  test('User Management: List Users', async ({ page }) => {
    await page.goto('/testing/login-as-admin');
    await page.waitForURL('**/admin/dashboard');
    
    const rows = page.locator('p:has-text("@")');
    const count = await rows.count();
    console.log(`Bot Info: Found ${count} user records.`);
    expect(count).toBeGreaterThan(0);
    updateSharedState('last_url', page.url());
  });
});
