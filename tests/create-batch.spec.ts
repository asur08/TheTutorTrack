import { test, expect } from '@playwright/test';

// Reset storage state for this manual login test to avoid the redirect loop
test.use({ storageState: { cookies: [], origins: [] } });

/**
 * QA Automation Test Script: Login and Create Batch
 * 
 * This test simulates a teacher logging in and creating a new batch.
 * It includes a network monitor that fails the test if any request 
 * (except expected redirects) returns a non-OK status.
 */

test.describe('Teacher Dashboard - Batch Management', () => {
  
  // Base URL should be configured in playwright.config.ts or passed as an environment variable
  const BASE_URL = process.env.BASE_URL || 'http://127.0.0.1:5005';

  test.beforeEach(async ({ page }) => {
    // Third-party domains that may return non-2xx during tests (analytics, fonts, CDNs)
    // These are never under our control and should not fail the test.
    const EXTERNAL_ALLOWLIST = [
      'posthog.com',
      'i.posthog.com',
      'sentry.io',
      'sentry-cdn.com',
      'fonts.googleapis.com',
      'fonts.gstatic.com',
      'argos-ci.com',
      'cdn.argos-ci.com',
    ];

    // Global Network Guard: Fail and log on non-200 OK responses FROM OUR SERVER
    page.on('response', async (response) => {
      const status = response.status();
      const url = response.url();
      
      // Skip third-party domains
      if (EXTERNAL_ALLOWLIST.some(domain => url.includes(domain))) return;

      // We allow 200 (OK), 204 (No Content), and 302 (Redirect) as standard successful codes
      if (status >= 400) {
        console.error(`[FATAL NETWORK ERROR] URL: ${url} | STATUS: ${status}`);
        
        // Try to log the error body if it's JSON
        try {
          const body = await response.json();
          console.error('[RESPONSE BODY]:', JSON.stringify(body, null, 2));
        } catch {
          // Body is not JSON or empty
        }

        // Fail the test
        throw new Error(`End-to-End test failed due to network error: ${status} on ${url}`);
      }
    });
  });

  test('User should login and successfully create a new batch', async ({ page }) => {
    // 1. Use the test-only seeded login endpoint — auto-creates teacher + class + batch fixture data
    await page.goto(`${BASE_URL}/testing/login-as-teacher`);
    await page.waitForLoadState('networkidle');

    // 2. Verify successful redirect to Dashboard
    await page.waitForURL(/\/(dashboard|teacher\/dashboard|index)/);
    
    // 4. Navigate to the Classes page dynamically
    await page.goto(`${BASE_URL}/classes`);
    await page.waitForLoadState('networkidle');

    // Toggle the first unique class drawer
    const openClassBtn = page.locator('.js-open-class-btn').first();
    await openClassBtn.waitFor({ state: 'visible' });
    await openClassBtn.click();

    // Toggle the Create Batch form
    const toggleCreateBatchBtn = page.locator('.js-toggle-create-batch').first();
    await toggleCreateBatchBtn.waitFor({ state: 'visible' });
    await toggleCreateBatchBtn.click();

    // 5. Fill the Create Batch form
    const batchName = `Batch ${Math.floor(Math.random() * 10000)}`;
    const batchNameInput = page.locator('input[name="batch_name"]').first();
    await batchNameInput.waitFor({ state: 'visible' });
    await batchNameInput.fill(batchName);

    // 6. Submit the form and wait for the action to complete
    const createForm = page.locator('form[id^="create-batch-form-"]:visible');
    const submitBtn = createForm.locator('button[type="submit"]');

    await Promise.all([
      page.waitForResponse(resp => resp.url().includes('create_batch') && resp.status() === 302),
      submitBtn.click()
    ]);

    // 7. Verification: Check if the new batch appears in the list on the course page
    await page.waitForLoadState('networkidle');

    // Switch to Homework tab to make the batch header visible
    const homeworkTabBtn = page.locator('#tab-homework-btn');
    await homeworkTabBtn.waitFor({ state: 'visible' });
    await homeworkTabBtn.click();

    const batchTitle = page.locator('h2, h3', { hasText: batchName }).first();
    await expect(batchTitle).toBeVisible();

    console.log(`Successfully verified creation of batch: ${batchName}`);
  });
});
