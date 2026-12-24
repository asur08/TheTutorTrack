import { test, expect } from '@playwright/test';
import { readSharedState, updateSharedState } from './utils';

test.describe('Teacher Bot', () => {
  test('Link Student and Capture Family Code', async ({ page }) => {
    await page.goto('/testing/login-as-teacher');
    await page.waitForURL(url => url.pathname === '/' || url.pathname.includes('dashboard'), { timeout: 15000 });
    
    const studentCode = readSharedState('last_student_code');
    console.log(`Bot Info: Linking Student with Code: ${studentCode}`);
    
    // Find course link - use a more specific selector
    const courseLink = page.locator('a[href*="/course/"]').first();
    await courseLink.waitFor({ state: 'attached' });
    const href = await courseLink.getAttribute('href');
    console.log(`Bot Info: Navigating to course link: ${href}`);
    
    await page.goto(href!);
    
    // Wait for course page
    await page.waitForURL('**/course/**', { timeout: 15000 });
    console.log(`Bot Info: Arrived at course page: ${page.url()}`);
    
    // Switch to Students tab to reveal the link form
    const rosterTabBtn = page.locator('#tab-roster-btn');
    await rosterTabBtn.waitFor({ state: 'visible' });
    await rosterTabBtn.click();
    // Check if the link form is present
    await page.locator('#tab-roster-content summary').first().click();
    const codeInput = page.locator('input[name="student_code"]').first();
    await codeInput.waitFor({ state: 'visible' });
    await codeInput.fill(studentCode!);
    
    // Click Link button - make sure it's the right one
    const linkButton = page.locator('#link-student-form button[type="submit"]');
    await linkButton.click();
    
    // Wait for success
    await page.waitForSelector('text=/successfully|linked/i', { timeout: 15000 });
    console.log('Bot Info: Student linked successfully.');
    
    // Switch back to Students tab to reveal the linked student and their family code
    const rosterTabBtn2 = page.locator('#tab-roster-btn');
    await rosterTabBtn2.waitFor({ state: 'visible' });
    await rosterTabBtn2.click();

    // Find family code (shown as "Parent's login code" inside each student's row)
    const familyCodeElement = page.locator('#tab-roster-content .student-detail [data-copy]').first();
    await familyCodeElement.waitFor({ state: 'attached' });
    const familyCode = await familyCodeElement.getAttribute('data-copy');
    console.log(`Bot Info: Captured Family Access Code: ${familyCode}`);
    
    if (familyCode) {
      updateSharedState('last_family_code', familyCode.trim());
    }
    updateSharedState('last_url', page.url());
    expect(familyCode).toBeTruthy();
  });

  test('Health Check: Teacher Dashboard', async ({ page }) => {
    await page.goto('/testing/login-as-teacher');
    await page.waitForURL(url => url.pathname === '/' || url.pathname.includes('dashboard'));
    await expect(page.locator('h1:has-text("Hello")').first()).toBeAttached();
    updateSharedState('last_url', page.url());
  });
});
