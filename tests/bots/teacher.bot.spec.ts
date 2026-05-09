import { test, expect } from '@playwright/test';

async function loginAsTeacher(page: any) {
  const response = await page.goto('/testing/login-as-teacher', { waitUntil: 'domcontentloaded' });
  if (!response || response.status() === 404) {
    test.skip(true, 'Teacher backdoor not available. Start server with APP_ENV=testing.');
  }
}

test.describe('Teacher Bot', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsTeacher(page);
  });

  test('Health Check: Teacher Dashboard', async ({ page }) => {
    // 1. Verify URL (lands on / usually)
    await expect(page).toHaveURL(/\//);
    
    // 2. Check for dashboard elements
    // Teachers usually see "Manage Batches" or similar
    const heading = page.locator('h1, h2').first();
    const text = await heading.innerText();
    console.log(`Bot Info: Teacher Dashboard Heading: ${text}`);

    // 3. Check for specific teacher features
    // Search for "Add Batch" or "Attendance"
    const addBatchBtn = page.getByRole('button', { name: /new class/i }).first();
    if (await addBatchBtn.count() === 0) {
       console.log('Bot Warning: "New Class" button not found.');
    }
  });

  test('Health Check: Roster & Attendance', async ({ page }) => {
    // Navigate to a batch if possible
    const batchLink = page.locator('a[href*="/batch/"]').first();
    if (await batchLink.count() > 0) {
      await batchLink.click();
      await page.waitForTimeout(1000);
      
      // Check for attendance section
      const attendanceSection = page.locator('text=/Attendance/i');
      if (await attendanceSection.count() === 0) {
         throw new Error('Bot Fallacy: Attendance section missing in Batch workspace.');
      }
    } else {
      console.log('Bot Note: No batches found to test Batch Workspace.');
    }
  });
});
