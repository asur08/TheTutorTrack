import { test, expect } from '@playwright/test';

test.describe('Student Core Journey', () => {
    test.beforeEach(async ({ page }) => {
        // Use the backdoor to login as a student
        // This relies on seed_lesson.py being run first
        await page.goto('/testing/login-as-student');
        
        // Wait for redirect to student dashboard/home
        // The backdoor redirects to student.student_dashboard which then redirects to student.student_home if linked
        await page.waitForURL(/\/student-home/);
        await expect(page).toHaveURL(/\/student-home/);
    });

    test('Happy Path: Complete a Lesson', async ({ page }) => {
        // 1. Navigate to 'Lessons' dashboard
        await page.goto('/student/lessons');
        await expect(page.locator('h1')).toContainText('Your Lessons');

        // 2. Select a specific lesson (lesson-card-1 seeded by seed_lesson.py)
        const lessonCard = page.getByTestId('lesson-card-1');
        await expect(lessonCard).toBeVisible();
        
        // Click the 'Start Lesson' button inside the card
        await lessonCard.locator('a.btn-primary').click();
        
        // 3. Complete the lesson by clicking through the steps
        await page.waitForURL(/\/student\/lesson\/1/);
        
        // Step 1: Introduction
        await expect(page.locator('#step-1 h2')).toContainText('Introduction');
        await page.click('#step-1 button.next-step');

        // Step 2: Core Content
        await expect(page.locator('#step-2 h2')).toContainText('Core Content');
        await page.click('#step-2 button.next-step');

        // Step 3: Summary (Final Step)
        await expect(page.locator('#step-3 h2')).toContainText('Summary');
        
        // 4. Hit 'Finish' button
        await page.click('#step-3 #finish-lesson');

        // 5. Verify the user is redirected to a 'Success' page
        await page.waitForURL(/\/student\/lesson\/success/);
        await expect(page.locator('h2, h1')).toContainText(/Success|Well Done|Congratulations/i);
    });
});
