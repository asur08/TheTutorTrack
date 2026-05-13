
import { test, expect } from '@playwright/test';

test.describe('Student: Core Journey', () => {
  // We use a blank state to avoid inheriting the teacher session from auth.setup.ts
  test.use({ storageState: { cookies: [], origins: [] } });

  test('Happy Path: Complete a Lesson', async ({ page }) => {
    // 1. Log in with seeded test student
    // We use the backdoor for reliability in testing
    await page.goto('/testing/login-as-student');
    await expect(page).toHaveURL(/.*student-home/);

    // 2. Navigate to the 'Lessons' dashboard
    // Assuming there's a link in the sidebar or we go directly
    await page.goto('/student/lessons');
    await expect(page.locator('h1')).toContainText('Your Lessons');

    // 3. Select a specific lesson
    // We expect lesson-card-1 to exist because of our seeding script
    const lessonCard = page.locator('[data-testid="lesson-card-1"]');
    await expect(lessonCard).toBeVisible();
    await lessonCard.getByRole('link', { name: 'Start Lesson' }).click();

    // 4. Complete the lesson by clicking through the steps
    await expect(page.locator('#step-1')).toBeVisible();
    await page.getByRole('button', { name: 'Next' }).click();

    await expect(page.locator('#step-2')).toBeVisible();
    await page.getByRole('button', { name: 'Next' }).click();

    await expect(page.locator('#step-3')).toBeVisible();
    
    // Hit the 'Finish' button
    await page.locator('#finish-lesson').click();

    // 5. Verify redirect to Success page
    await expect(page).toHaveURL(/.*lesson\/success/);
    await expect(page.locator('h1')).toContainText('Congratulations!');
  });
});
