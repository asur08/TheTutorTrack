import { test, expect } from '@playwright/test';

async function loginAsStudent(page: any) {
  const response = await page.goto('/testing/login-as-student', { waitUntil: 'domcontentloaded' });
  if (!response || response.status() === 404) {
    test.skip(true, 'Student backdoor not available. Start server with APP_ENV=testing.');
  }
}

test.describe('Student Bot', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsStudent(page);
  });

  test('Health Check: Student Dashboard', async ({ page }) => {
    await expect(page).toHaveURL(/\/student-dashboard/);
    
    // Check for Quest Map or Quest Preview
    const questMap = page.locator('#quest-map, .quest-map, text=/Your Quest Awaits/i');
    if (await questMap.count() === 0) {
       console.log('Bot Warning: Quest Map or Preview not found on Student Dashboard.');
    }

    // Check for Course list
    const courses = page.locator('.course-card, .course-item');
    if (await courses.count() === 0) {
       console.log('Bot Note: No courses visible for student.');
    }
  });

  test('Health Check: Quizzes', async ({ page }) => {
    const quizLink = page.getByRole('link', { name: /quiz/i }).first();
    if (await quizLink.count() > 0) {
       await quizLink.click();
       await page.waitForTimeout(1000);
       await expect(page).toHaveURL(/quiz/);
    }
  });
});
