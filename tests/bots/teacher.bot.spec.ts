import { test, expect } from '@playwright/test';
import { readSharedState, updateSharedState } from './utils';

test.describe('Teacher Bot', () => {
  test('Link Student and Capture Family Code', async ({ page }) => {
    await page.goto('/testing/login-as-teacher');
    await page.waitForURL(url => url.pathname === '/' || url.pathname.includes('dashboard'), { timeout: 15000 });
    
    const studentCode = readSharedState('last_student_code');
    console.log(`Bot Info: Linking Student with Code: ${studentCode}`);
    
    // Find course link - use a more specific selector
    const courseLink = page.locator('a.group[href*="/course/"]').first();
    await courseLink.waitFor({ state: 'attached' });
    const href = await courseLink.getAttribute('href');
    console.log(`Bot Info: Navigating to course link: ${href}`);
    
    await page.goto(href!);
    
    // Wait for course page
    await page.waitForURL('**/course/**', { timeout: 15000 });
    console.log(`Bot Info: Arrived at course page: ${page.url()}`);
    
    // Switch to Student Roster tab to reveal the link form
    const rosterTabBtn = page.locator('#tab-roster-btn');
    await rosterTabBtn.waitFor({ state: 'visible' });
    await rosterTabBtn.click();

    // Check if the link form is present
    const codeInput = page.locator('input[name="student_code"]').first();
    await codeInput.waitFor({ state: 'visible' });
    await codeInput.fill(studentCode!);
    
    // Click Link button - make sure it's the right one
    const linkButton = page.locator('button[type="submit"]:has-text("Link")').first();
    await linkButton.click();
    
    // Wait for success
    await page.waitForSelector('text=/successfully|linked/i', { timeout: 15000 });
    console.log('Bot Info: Student linked successfully.');
    
    // Switch back to Student Roster tab to reveal the linked student and their family code
    const rosterTabBtn2 = page.locator('#tab-roster-btn');
    await rosterTabBtn2.waitFor({ state: 'visible' });
    await rosterTabBtn2.click();

    // Find family code (renders as student.roll_number next to student name in the roster list)
    const familyCodeElement = page.locator('#tab-roster-content span.text-label-sm.text-secondary.font-normal.ml-1').first();
    await familyCodeElement.waitFor({ state: 'attached' });
    const familyCode = await familyCodeElement.textContent();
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
    // Support modern headers ("Active Learning Streams" or "Active Batches") or fallback
    await expect(page.locator('h2:has-text("Active Learning Streams"), h2:has-text("Active Classes"), p:has-text("Active Batches")').first()).toBeAttached();
    updateSharedState('last_url', page.url());
  });
});
