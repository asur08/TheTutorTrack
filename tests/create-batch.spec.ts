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
    // Global Network Guard: Fail and log on non-200 OK responses
    page.on('response', async (response) => {
      const status = response.status();
      const url = response.url();
      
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
    // 1. Navigate to the login page
    await page.goto(`${BASE_URL}/login`);
    
    // 2. Perform Login (Update with valid test credentials)
    await page.fill('input[name="username"]', 'teacher_demo@example.com'); 
    await page.fill('input[name="password"]', 'password123');
    await page.click('button[type="submit"]');
    await page.waitForLoadState('networkidle');

    // 3. Verify successful redirect to Dashboard
    // We check for 'dashboard' or 'index' depending on the app's routing
    await page.waitForURL(/\/(dashboard|index|)/);
    
    // 4. Navigate to a Course Detail page dynamically
    // Find the first course link on the dashboard
    const firstCourseLink = page.locator('a[href^="/course/"]').first();
    await firstCourseLink.click();
    await page.waitForLoadState('networkidle');

    // 5. Fill the Create Batch form
    const batchName = `Batch ${Math.floor(Math.random() * 10000)}`;
    await page.fill('input[name="batch_name"]', batchName);
    
    // Selecting Grade and Subject
    await page.selectOption('select[name="grade"]', '12');
    await page.selectOption('select[name="subject"]', 'Mathematics');

    // 6. Submit the form and wait for the action to complete
    // We listen for the POST request or the subsequent navigation
    await Promise.all([
      page.waitForResponse(resp => resp.url().includes('create_batch') && resp.status() === 302),
      page.click('button:has-text("Create Batch")')
    ]);

    // 7. Verification: Check if the new batch appears in the list
    await page.waitForLoadState('networkidle');
    const batchTitle = page.locator('h3', { hasText: batchName });
    await expect(batchTitle).toBeVisible();

    console.log(`Successfully verified creation of batch: ${batchName}`);
  });
});
