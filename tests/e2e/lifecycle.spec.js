import { test, expect } from '@playwright/test';

/**
 * Operation Bulletproof: Lifecycle Regression Suite
 * This test validates the core "Happy Path" for TutorTrack AI.
 * Steps: Login -> Create Class (Manual) -> Create Batch (Manual) -> Enroll Students (Manual) -> Record Attendance -> Verify Notifications -> Logout.
 */
test.describe('Operation Bulletproof: Lifecycle Regression', () => {
  test('Full Cycle: Login -> Create Class -> Student Import -> Attendance -> Logout', async ({ page }) => {
    // 1. Login: Use the backdoor testing endpoint for speed and reliability in E2E
    console.log('Step 1: Logging in...');
    await page.goto('http://localhost:5005/testing/login-as-teacher');
    await expect(page).toHaveURL(/.*dashboard/);
    
    // 2. Student Import: Manual setup of Class 10, Batch "Morning Batch", and 2 students
    console.log('Step 2: Performing manual class, batch creation and student enrollment...');
    
    // Register dialog listener to intercept and accept native prompts and alerts
    page.on('dialog', async dialog => {
      console.log(`[Dialog Intercepted] Type: ${dialog.type()}, Message: ${dialog.message()}`);
      await dialog.accept();
    });

    // Go to My Classes first to clean up any pre-existing Grade 10 class for idempotency
    await page.goto('http://localhost:5005/classes');
    await page.waitForLoadState('domcontentloaded');
    
    const classCard10 = page.locator('#class-card-10');
    if (await classCard10.count() > 0 && await classCard10.isVisible()) {
      console.log('Pre-existing Class 10 found, deleting it for a clean slate...');
      // Click delete button inside class-card-10
      await classCard10.locator('form.js-delete-class-form button[type="submit"]').click();
      await page.locator('#tt-confirm-ok').click();
      await page.waitForLoadState('networkidle');
    }
    
    // Now go to Dashboard and create class
    await page.goto('http://localhost:5005/teacher/dashboard');
    await page.waitForLoadState('domcontentloaded');
    
    // Click New Class button (could be in header or empty state)
    const btnNewClass = page.locator('#btn-new-class');
    if (await btnNewClass.isVisible()) {
      await btnNewClass.click();
    } else {
      const btnNewClassEmpty = page.locator('#btn-new-class-empty');
      await btnNewClassEmpty.click();
    }
    
    // Wait for the modal
    const createClassModal = page.locator('#createClassModal');
    await expect(createClassModal).toBeVisible();
    
    // Fill the class creation form
    await page.selectOption('#global_mc_grade_level', '10');
    await page.selectOption('#global_mc_subject', 'Mathematics');
    await page.click('#createClassSubmitBtn');
    
    // Wait for redirect back to dashboard
    await page.waitForURL(/.*dashboard/);
    
    // Go to Classes page to create the batch "Morning Batch"
    await page.goto('http://localhost:5005/classes');
    await page.waitForLoadState('domcontentloaded');
    
    // Click Create New Batch
    await page.locator('#batches-drawer-10 .js-toggle-create-batch').click();
    
    // Fill Batch Name
    await page.locator('#create-batch-form-10 input[name="batch_name"]').fill('Morning Batch');
    await page.locator('#create-batch-form-10 button[type="submit"]').click();
    await page.waitForLoadState('networkidle');
    
    // Navigate back to Classes page to find the batch link
    await page.goto('http://localhost:5005/classes');
    await page.waitForLoadState('domcontentloaded');
    
    // Click batch link to navigate to course page scoped to the batch
    const batchLink = page.locator('#batches-drawer-10 a:has-text("Morning Batch")');
    await batchLink.click();
    await page.waitForLoadState('networkidle');
    
    // Verify scoped course page is loaded
    await expect(page).toHaveURL(/.*course.*batch_id.*/);
    
    // Enroll John Doe
    console.log('Enrolling John Doe...');
    await page.click('#tab-roster-btn');
    // The form is already open while the class has no students
    if (!(await page.locator('#enroll-student-form').isVisible())) await page.click('#btn-toggle-enroll');
    await page.fill('#enroll-student-form input[name="student_name"]', 'John Doe');
    await page.click('#enroll-student-form button[type="submit"]');
    await page.waitForLoadState('networkidle');
    
    // Enroll Jane Smith
    console.log('Enrolling Jane Smith...');
    await page.click('#tab-roster-btn');
    // The form is already open while the class has no students
    if (!(await page.locator('#enroll-student-form').isVisible())) await page.click('#btn-toggle-enroll');
    await page.fill('#enroll-student-form input[name="student_name"]', 'Jane Smith');
    await page.click('#enroll-student-form button[type="submit"]');
    await page.waitForLoadState('networkidle');

    // 3. Verification: Assert students are enrolled
    console.log('Step 3: Verifying student enrollment...');
    await page.click('#tab-roster-btn');
    const johnRow = page.locator('button.js-student-toggle', { hasText: 'John Doe' }).first();
    const janeRow = page.locator('button.js-student-toggle', { hasText: 'Jane Smith' }).first();
    await expect(johnRow).toBeVisible();
    await expect(janeRow).toBeVisible();
    
    // 4. Action: Record attendance
    console.log('Step 4: Recording attendance...');
    const attendanceBtn = page.locator('#tab-attendance-btn');
    await attendanceBtn.waitFor({ state: 'visible' });
    await attendanceBtn.evaluate(el => el.click());
    
    // The page shows one batch at a time
    const batchContainer = page.locator('#tab-attendance-content');
    
    // Create a class session for today
    const today = new Date().toISOString().split('T')[0];
    await batchContainer.locator('input[name="session_date"]').fill(today);
    await batchContainer.locator('input[name="label"]').fill('Stability Test Session');
    await batchContainer.locator('button:has-text("Take attendance")').click();
    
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
    await expect(page).toHaveURL(/course|attendance/);
    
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
