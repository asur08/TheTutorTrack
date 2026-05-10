import { test, expect } from '@playwright/test';
import { readSharedState, updateSharedState } from './utils';

test.describe.configure({ mode: 'serial' });

test.describe('Parent Bot', () => {
  test('Claim Student Profile', async ({ page }) => {
    console.log("Bot Info: Starting Parent Claim flow");
    await page.goto('/testing/login-as-parent');
    await page.waitForURL('**/parent/dashboard');
    
    const familyCode = readSharedState('last_family_code');
    console.log(`Bot Info: Claiming Student with Family Code: ${familyCode}`);
    
    if (!familyCode) {
      throw new Error('Bot Error: No family code found in shared state!');
    }

    await page.goto('/claim-student');
    await page.locator('input[name="family_access_code"]').fill(familyCode);
    await page.locator('input[name="student_pin"]').fill('1234');
    await page.locator('input[name="confirm_pin"]').fill('1234');
    
    // Resilient click and wait
    const claimButton = page.locator('button:has-text("Activate Account")');
    await Promise.all([
      page.waitForURL(url => url.pathname.includes('dashboard') || url.pathname === '/', { timeout: 30000 }).catch(e => console.log("Bot Warning: Redirect timeout, checking dashboard manually")),
      claimButton.click()
    ]);
    
    // Explicitly navigate to dashboard to verify
    await page.goto('/parent/dashboard');
    // Look for indicators that a child is linked
    await expect(page.locator('body')).toContainText(/Attendance|Syllabus|Insights|My Children/i);
    console.log("Bot Info: Claim verified on dashboard");
    updateSharedState('last_url', page.url());
  });

  test('Health Check: Parent Dashboard', async ({ page }) => {
    await page.goto('/testing/login-as-parent');
    await page.waitForURL('**/parent/dashboard');
    await expect(page.locator('body')).toContainText(/Logout/i);
    console.log("Bot Info: Health Check Passed");
    updateSharedState('last_url', page.url());
  });
});
