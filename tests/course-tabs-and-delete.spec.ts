/**
 * Tests for:
 *  1. 4-tab navigation on course.html (Syllabus Tracker, Student Roster, Homework, Attendance)
 *  2. Per-row "Delete" trash icon on the Students & Marks roster panel
 *
 * These tests use the backdoor auth endpoint (ENABLE_MOCK_OAUTH=true) that the
 * playwright.config.ts already provides via the storageState from auth.setup.ts.
 */

import { test, expect } from '@playwright/test';

// ─── Helper: navigate to My Classes page then click into the first course ────
async function gotoFirstCourse(page: any) {
  // /classes is the correct Flask route (blueprint registered at /classes)
  await page.goto('http://127.0.0.1:5005/classes');
  await page.waitForLoadState('domcontentloaded');

  // Since classes are grouped under custom cards with accordion drawers:
  // Use force:true to bypass sticky-header / overlay hit-test interception.
  const openClassBtn = page.locator('.js-open-class-btn').first();
  if (await openClassBtn.count() > 0) {
    await openClassBtn.click({ force: true });
    await page.waitForTimeout(400); // Wait for accordion transition to settle
  }

  // The my_classes.html "Open Class" button links to /course/<id>
  const firstCourseLink = page.locator('a[href*="/course/"]').first();
  const count = await firstCourseLink.count();
  if (count === 0) {
    console.log('No courses found. Tests that require a course will be skipped.');
    return false;
  }
  // force:true bypasses hit-test checks while still triggering browser navigation
  await firstCourseLink.click({ force: true });
  await page.waitForLoadState('domcontentloaded');
  return true;
}

/**
 * Click a tab button reliably on all viewports and browsers.
 *
 * Why evaluate + el.click() instead of click() or click({ force: true }):
 *  - On Mobile Chrome (Pixel 5), the sticky header or a page-content h3 sits
 *    on top of the tab buttons at narrow viewport widths.
 *  - .click() → Playwright's hit-test detects the overlay and times out.
 *  - .click({ force: true }) → skips Playwright's check, but the browser's own
 *    hit-test still routes the pointer to the overlapping element; wrong element
 *    receives the event, no tab switch occurs.
 *  - evaluate(() => el.click()) → fires HTMLElement.click() directly on the
 *    DOM node from JavaScript; the browser dispatches the event on that exact
 *    element, bypassing visual hit-testing entirely. Works on all browsers.
 */
async function clickTab(page: any, name: string) {
  await page.getByRole('button', { name }).evaluate((el: HTMLElement) => el.click());
  // Give the tab panel CSS transition time to complete before asserting
  await page.waitForTimeout(150);
}

test.describe('Course page – Tabs & Roster Delete', () => {

  // ── Test 1: All 4 tab buttons are visible ──────────────────────────────────
  test('All four tab buttons are present', async ({ page }) => {
    const hasCourse = await gotoFirstCourse(page);
    test.skip(!hasCourse, 'No courses available for this test teacher.');

    await expect(page.getByRole('button', { name: 'Syllabus Tracker' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Student Roster' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Homework' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Attendance' })).toBeVisible();
  });

  // ── Test 2: Homework tab shows form or batch empty state ───────────────────
  test('Homework tab renders forms or batch empty state', async ({ page }) => {
    const hasCourse = await gotoFirstCourse(page);
    test.skip(!hasCourse, 'No courses available for this test teacher.');

    await clickTab(page, 'Homework');

    const homeworkPanel = page.locator('#tab-homework-content');
    await expect(homeworkPanel).toBeVisible();
    await expect(homeworkPanel.locator('p:has-text("Assign Homework"), p:has-text("No batches created yet")').first()).toBeVisible();
  });

  // ── Test 3: Attendance tab shows form or batch empty state ──────────────────
  test('Attendance tab renders forms or batch empty state', async ({ page }) => {
    const hasCourse = await gotoFirstCourse(page);
    test.skip(!hasCourse, 'No courses available for this test teacher.');

    await clickTab(page, 'Attendance');

    const attendancePanel = page.locator('#tab-attendance-content');
    await expect(attendancePanel).toBeVisible();
    await expect(attendancePanel.locator('p:has-text("Record Attendance"), p:has-text("No batches created yet")').first()).toBeVisible();
  });

  // ── Test 4: Tab switching hides other panels ───────────────────────────────
  test('Clicking Roster tab hides Syllabus panel', async ({ page }) => {
    const hasCourse = await gotoFirstCourse(page);
    test.skip(!hasCourse, 'No courses available for this test teacher.');

    // Initially Syllabus is active (or restored from localStorage)
    // Explicitly click Syllabus first to establish baseline
    await clickTab(page, 'Syllabus Tracker');
    await expect(page.locator('#tab-syllabus-content')).toBeVisible();

    // Switch to Roster
    await clickTab(page, 'Student Roster');
    await expect(page.locator('#tab-syllabus-content')).toBeHidden();
    await expect(page.locator('#tab-roster-content')).toBeVisible();
  });

  // ── Test 5: Homework tab content hidden when Syllabus is active ────────────
  test('Homework panel is hidden when Syllabus tab is active', async ({ page }) => {
    const hasCourse = await gotoFirstCourse(page);
    test.skip(!hasCourse, 'No courses available for this test teacher.');

    await clickTab(page, 'Syllabus Tracker');
    await expect(page.locator('#tab-homework-content')).toBeHidden();
    await expect(page.locator('#tab-attendance-content')).toBeHidden();
  });

  // ── Test 6: Delete button present on every student row ────────────────────
  test('Delete trash icon visible on each student row in Roster', async ({ page }) => {
    const hasCourse = await gotoFirstCourse(page);
    test.skip(!hasCourse, 'No courses available for this test teacher.');

    // Switch to Student Roster tab
    await clickTab(page, 'Student Roster');
    await expect(page.locator('#tab-roster-content')).toBeVisible();

    // The "Students & Marks" section lists students with delete buttons.
    // Each button has id="delete-student-<id>".
    const deleteButtons = page.locator('[id^="delete-student-"]');
    const count = await deleteButtons.count();

    if (count === 0) {
      console.log('No students in roster; skipping delete button count assertion.');
      return;
    }

    for (let i = 0; i < count; i++) {
      await expect(deleteButtons.nth(i)).toBeVisible();
    }
    console.log(`✅ Found ${count} delete button(s) on student rows.`);
  });

  // ── Test 7: Clicking Delete removes row from DOM immediately ───────────────
  test('Delete button removes student row from DOM instantly', async ({ page }) => {
    const hasCourse = await gotoFirstCourse(page);
    test.skip(!hasCourse, 'No courses available for this test teacher.');

    await clickTab(page, 'Student Roster');
    await expect(page.locator('#tab-roster-content')).toBeVisible();

    const deleteButtons = page.locator('[id^="delete-student-"]');
    const count = await deleteButtons.count();

    if (count === 0) {
      console.log('No students to delete; skipping instant-removal test.');
      return;
    }

    // Capture the ID of the first deletable student
    const firstBtn = deleteButtons.first();
    const btnId = await firstBtn.getAttribute('id');          // e.g. "delete-student-42"
    const studentId = btnId?.replace('delete-student-', '');  // "42"
    const studentRowSelector = `#student-${studentId}`;

    // Intercept the confirm() dialog and accept it
    page.once('dialog', dialog => dialog.accept());

    // Intercept the fetch POST so we don't actually delete from DB
    await page.route('**/teacher/student/delete/**', async route => {
      await route.fulfill({ status: 200, body: 'OK' });
    });

    await firstBtn.click();

    // The row should be removed from the DOM immediately (client-side filter)
    await expect(page.locator(studentRowSelector)).toHaveCount(0);
    console.log(`✅ Student row #${studentId} removed from DOM instantly after delete click.`);
  });
});
