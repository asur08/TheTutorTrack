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
    
    await page.waitForLoadState('networkidle');
    
    // 3. Verification: Assert "Stability Test Batch" exists and students are imported
    console.log('Step 3: Verifying class creation...');
    const classCard = page.locator('h4:has-text("Stability Test Batch")');
    await expect(classCard).toBeVisible();
    
    // 4. Action: Navigate to class and record attendance
    console.log('Step 4: Recording attendance...');
    await classCard.click();
    await page.waitForURL(/.*course.*/);
    
    // Create a class session for today
    const today = new Date().toISOString().split('T')[0];
    await page.fill('input[name="session_date"]', today);
    await page.fill('input[name="label"]', 'Stability Test Session');
    await page.click('button:has-text("Take")');
    
    await page.waitForURL(/.*attendance/);
    
    // Mark "Jane Smith" as Absent (John Doe remains Present by default)
    console.log('Marking Jane Smith as Absent...');
    const janeRow = page.locator('.student-row', { hasText: 'Jane Smith' });
    // The checkbox is sr-only, so we click the toggle div or the status label
    await janeRow.locator('.status-label').click(); 
    await expect(janeRow.locator('.status-label')).toHaveText('Absent');
    
    // Save Attendance
    await page.click('button:has-text("Save Attendance")');
    
    // 5. Verification: Assert that 'Absent' student triggers a simulated notification log
    console.log('Step 5: Verifying notification flash...');
    await page.waitForURL(/.*course.*/);
    
    const successFlash = page.locator('.bg-indigo-50', { hasText: 'Attendance saved.' });
    const notificationFlash = page.locator('.bg-blue-50', { hasText: 'Notification sent to Jane Smith' });
    
    await expect(successFlash).toBeVisible();
    await expect(notificationFlash).toBeVisible();
    
    // 6. Logout: Verify session termination
    console.log('Step 6: Verifying logout...');
    await page.goto('http://localhost:5005/logout');
    await expect(page).toHaveURL(/.*login/);
    
    console.log('Lifecycle test completed successfully!');
  });
});
