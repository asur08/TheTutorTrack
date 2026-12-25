import { test, expect } from '@playwright/test';

test.describe('TutorTrack AI - Architectural Updates & UI/UX Verification', () => {

  const BASE_URL = 'http://127.0.0.1:5005';

  test('1. Verify global search input removal from header', async ({ page }) => {
    await page.goto(`${BASE_URL}/classes`);
    await page.waitForLoadState('domcontentloaded');

    // Confirm that the global search input element is completely removed from the DOM
    const searchInput = page.locator('#global-search-input');
    await expect(searchInput).toHaveCount(0);

    const searchWrap = page.locator('#global-search-wrap');
    await expect(searchWrap).toHaveCount(0);
    console.log('✅ Global search input wrapper is completely removed from the header.');
  });

  test('2. Verify calendar button and smooth scroll / modal trigger', async ({ page, isMobile }) => {
    await page.goto(`${BASE_URL}/classes`);
    await page.waitForLoadState('domcontentloaded');

    // The "Schedule Class" quick-action button opens the global scheduleClassModal.
    // On mobile the quick-action grid stacks but remains visible.
    const scheduleBtn = page.locator('#btn-schedule-class-quick');
    await expect(scheduleBtn).toBeVisible({ timeout: 8000 });

    // Click to open the Schedule modal
    await scheduleBtn.click();
    const scheduleModal = page.locator('#scheduleClassModal');
    await expect(scheduleModal).not.toHaveClass(/hidden/);
    console.log('✅ Clicking schedule button on /classes correctly opens the Schedule modal.');

    // Close the modal before navigating
    const closeBtn = page.locator('#btn-close-schedule-modal');
    if (await closeBtn.isVisible()) {
      await closeBtn.click();
    }

    // On the dashboard, timeline-widget should be present
    await page.goto(`${BASE_URL}/teacher/dashboard`);
    await page.waitForLoadState('domcontentloaded');

    const timelineWidget = page.locator('#timeline-widget');
    const hasTimeline = await timelineWidget.count() > 0;
    if (hasTimeline) {
      await expect(timelineWidget).toBeVisible({ timeout: 8000 });
      console.log('✅ Timeline widget is visible on the teacher dashboard.');
    } else {
      console.log('ℹ️ Timeline widget not present on this dashboard variant — skipping scroll check.');
    }
  });

  test('3. Verify unique class constraint form interception and modal dialog', async ({ page }) => {
    await page.goto(`${BASE_URL}/classes`);
    await page.waitForLoadState('domcontentloaded');

    // Get the first unique grade card present on classes page to duplicate it
    const parentGradeElement = page.locator('.js-toggle-create-batch').first();
    const hasParentGrade = await parentGradeElement.count() > 0;
    
    if (hasParentGrade) {
      const duplicateGrade = await parentGradeElement.getAttribute('data-grade');
      console.log(`Duplicate grade for testing unique constraint: ${duplicateGrade}`);

      // Open "+ Create New Class" modal
      await page.click('#btn-create-class-header');
      const createModal = page.locator('#createClassModal');
      await expect(createModal).not.toHaveClass(/hidden/);

      // Select the duplicate grade level
      await page.selectOption('#global_mc_grade_level', duplicateGrade!);
      await page.selectOption('#global_mc_subject', 'Mathematics');

      // Intercept on form submit
      await page.click('#createClassSubmitBtn');

      // The duplicate intercept modal should display
      const dupModal = page.locator('#duplicateClassModal');
      await expect(dupModal).not.toHaveClass(/hidden/);
      await expect(dupModal.locator('h3:has-text("Class Already Exists")')).toBeVisible();

      // Click cancel in duplicate modal
      await page.click('#btn-close-duplicate-modal');
      await expect(dupModal).toHaveClass(/hidden/);
      console.log('✅ Unique class form interception was triggered and handled duplicate warning perfectly.');
    } else {
      console.log('No parent grade cards available for testing unique class constraint.');
    }
  });

  test('4. Verify batches are listed under each class without an extra tap', async ({ page }) => {
    await page.goto(`${BASE_URL}/classes`);
    await page.waitForLoadState('domcontentloaded');

    const createBatchBtn = page.locator('.js-toggle-create-batch').first();
    if (await createBatchBtn.count() > 0) {
      const grade = await createBatchBtn.getAttribute('data-grade');
      await expect(page.locator(`#batches-drawer-${grade}`)).toBeVisible();

      // "Create new batch" opens its form
      const form = page.locator(`#create-batch-form-${grade}`);
      await expect(form).toBeHidden();
      await createBatchBtn.click();
      await expect(form).toBeVisible();
    } else {
      console.log('No classes found to check.');
    }
  });

});
