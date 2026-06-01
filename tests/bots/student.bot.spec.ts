import { test, expect } from '@playwright/test';
import { updateSharedState } from './utils';

test.describe('Student Bot', () => {
  test('Capture Student Code', async ({ page }) => {
    // Navigate directly to backdoor
    await page.goto('/testing/login-as-student?unlinked=true');
    await page.waitForURL('**/student-dashboard');
    
    // Use a very simple selector
    const code = await page.innerText('#studentCodeDisplay');
    console.log(`Bot Info: Captured Student Code: ${code}`);
    
    if (code) {
      updateSharedState('last_student_code', code.trim());
    }
    updateSharedState('last_url', page.url());
    expect(code).toBeTruthy();
  });

  test('Health Check: Student Dashboard', async ({ page }) => {
    await page.goto('/testing/login-as-student?unlinked=true');
    await page.waitForURL('**/student-dashboard');
    await expect(page.locator('h1:has-text("Welcome")')).toBeAttached();
    updateSharedState('last_url', page.url());
  });
});
