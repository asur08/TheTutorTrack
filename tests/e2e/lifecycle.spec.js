import { test, expect } from '@playwright/test';

/**
 * Operation Bulletproof: Lifecycle Regression Suite
 * This test validates the core "Happy Path" for TutorTrack AI.
 * Steps: Login -> Create Class (via WhatsApp Import Simulation) -> Record Attendance -> Verify Notifications -> Logout.
 */
test.describe('Operation Bulletproof: Lifecycle Regression', () => {
  test('Full Cycle: Login -> Create Class -> Student Import -> Attendance -> Logout', async ({ page }) => {
    // 1. Login: Use the backdoor testing endpoint for speed and reliability in E2E
    console.log('Step 1: Logging in...');
    await page.goto('http://localhost:5005/testing/login-as-teacher');
    await expect(page).toHaveURL(/.*dashboard/);
    
    // 2. Student Import: Simulate WhatsApp import of 2 students
    // This custom-built simulation also creates the "Stability Test Batch" course if it doesn't exist.
    console.log('Step 2: Simulating WhatsApp student import...');
    
    // Register dialog listener to intercept and accept native prompts and alerts
    page.on('dialog', async dialog => {
      console.log(`[Dialog Intercepted] Type: ${dialog.type()}, Message: ${dialog.message()}`);
      if (dialog.type() === 'prompt') {
        await dialog.accept('STABILITY_TEST');
      } else {
        await dialog.accept();
      }
    });

    const whatsappBtn = page.locator('#whatsappImportBtn');
    
    // If we're not on the empty state (e.g. previous runs left data), we might need to find another way,
    // but for "Bulletproof" we assume a clean slate or we just use the button if it's there.
    if (await whatsappBtn.isVisible()) {
      await whatsappBtn.click();
    } else {
      // If button is not visible, it means classes already exist. 
      // We can still proceed if "Stability Test Batch" exists.
      console.log('Dashboard already has classes, checking for Stability Test Batch...');
    }
    
    // Wait for the UI to update
    await page.waitForTimeout(500);
    
    // 3. Verification: Assert "Stability Test Batch" exists and students are imported
    console.log('Step 3: Verifying class creation...');
    const classCard = page.locator('h4:has-text("Stability Test Batch")');
    await expect(classCard).toBeVisible();
    
    // 4. Action: Navigate to class and record attendance
    console.log('Step 4: Recording attendance...');
    await classCard.click();
    await page.waitForLoadState('domcontentloaded');
    const attendanceBtn = page.locator('#tab-attendance-btn');
    await attendanceBtn.waitFor({ state: 'visible' });
    await attendanceBtn.evaluate(el => el.click());
    
    // Scope selectors to the Morning Batch attendance card container
    const batchContainer = page.locator('div.bg-white', { has: page.locator('h2:has-text("Morning Batch")') });
    
    // Create a class session for today
    const today = new Date().toISOString().split('T')[0];
    await batchContainer.locator('input[name="session_date"]').fill(today);
    await batchContainer.locator('input[name="label"]').fill('Stability Test Session');
    await batchContainer.locator('button:has-text("Take")').click();
    
    await expect(page).toHaveURL(/.*attendance.*/);
    
    // Mark "Jane Smith" as Absent (John Doe remains Present by default)
    console.log('Marking Jane Smith as Absent...');
    const janeLabel = page.locator('div.student-row:has-text("Jane Smith") label').first();
    await janeLabel.click();
    await expect(page.locator('div.student-row:has-text("Jane Smith") .status-label').first()).toHaveText('Absent');
    
    // Save Attendance
    await page.locator('button:has-text("Save Attendance")').evaluate(el => el.click());
    
    // 5. Verification: Assert that 'Absent' student triggers a simulated notification log
    console.log('Step 5: Verifying notification flash...');
    await expect(page).toHaveURL(/.*course.*/);
    
    const successFlash = page.getByText('Attendance saved.').first();
    const notificationFlash = page.getByText('Notification sent to Jane Smith').first();
    
    await expect(successFlash).toBeVisible();
    await expect(notificationFlash).toBeVisible();
    
    // 6. Logout: Verify session termination
    console.log('Step 6: Verifying logout...');
    await page.goto('http://localhost:5005/logout');
    await expect(page).toHaveURL(/.*login/);
    
    console.log('Lifecycle test completed successfully!');
  });
});
