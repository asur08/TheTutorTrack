import { test, expect } from '@playwright/test';
import fs from 'fs';

test('debug modal interactivity', async ({ page }) => {
  // Track console logs and errors
  page.on('console', msg => console.log('BROWSER LOG:', msg.text()));
  page.on('pageerror', err => console.log('BROWSER ERROR:', err.message));

  console.log('Logging in as teacher...');
  await page.goto('http://127.0.0.1:5005/testing/login-as-teacher');
  await page.waitForURL('**/dashboard');

  console.log('Navigating to classes...');
  await page.goto('http://127.0.0.1:5005/classes');
  
  console.log('Opening class...');
  const courseLink = page.locator('a[href*="/course/"]').first();
  const href = await courseLink.getAttribute('href');
  if (!href) throw new Error('No course link found!');
  console.log('Navigating directly to:', href);
  await page.goto('http://127.0.0.1:5005' + href);
  await page.waitForLoadState('domcontentloaded');



  console.log('Switching to Homework tab...');
  await page.evaluate(() => {
    const btn = document.getElementById('tab-homework-btn');
    if (btn) btn.click();
  });
  await page.waitForTimeout(500);

  console.log('Opening AI Assignment Builder modal...');
  const aiBtn = page.locator('.js-open-ai-assignment').first();
  test.skip(await aiBtn.count() === 0, 'The AI button is only shown when GEMINI_API_KEY is set.');
  await aiBtn.click();
  await page.waitForTimeout(500);

  console.log('Checking computed style and bounding rect of modal and child...');
  const diagnostics = await page.evaluate(() => {
    const modal = document.getElementById('aiAssignmentModal');
    const container = modal?.querySelector('.tt-modal-panel') as HTMLElement;
    const input = document.getElementById('ai-topic-name');

    if (!modal) return { error: 'Modal not found' };
    if (!container) return { error: 'Container .tt-modal-panel not found' };
    if (!input) return { error: 'Input not found' };

    const modalStyle = window.getComputedStyle(modal);
    const containerStyle = window.getComputedStyle(container);
    const inputStyle = window.getComputedStyle(input);

    return {
      modal: {
        display: modalStyle.display,
        visibility: modalStyle.visibility,
        opacity: modalStyle.opacity,
        rect: modal.getBoundingClientRect()
      },
      container: {
        display: containerStyle.display,
        visibility: containerStyle.visibility,
        opacity: containerStyle.opacity,
        rect: container.getBoundingClientRect()
      },
      input: {
        display: inputStyle.display,
        visibility: inputStyle.visibility,
        opacity: inputStyle.opacity,
        rect: input.getBoundingClientRect()
      }
    };
  });

  console.log('Interacting with left panel controls...');
  
  // 1. Focus and type in the topic input
  const topicInput = page.locator('#ai-topic-name');
  await topicInput.focus();
  await topicInput.fill('Trigonometry Basics');
  await expect(topicInput).toHaveValue('Trigonometry Basics');

  // 2. Click "Conceptual" question type pill
  const shortAnswerPill = page.locator('#type-pill-short_answer');
  await shortAnswerPill.click();
  await expect(page.locator('#ai-question-type')).toHaveValue('short_answer');

  // 3. Adjust slider value
  const slider = page.locator('#ai-question-count');
  await slider.evaluate((el: HTMLInputElement) => {
    el.value = '4';
    el.dispatchEvent(new Event('input'));
  });
  await expect(page.locator('#ai-count-val')).toHaveText('4 Questions');

  // 4. Click "Hard" difficulty pill
  const hardPill = page.locator('#diff-pill-hard');
  await hardPill.click();
  await expect(page.locator('#ai-difficulty')).toHaveValue('hard');

  // 5. Select Cognitive Tier
  const cognitiveSelect = page.locator('#ai-cognitive-level');
  await cognitiveSelect.selectOption('evaluating');
  await expect(cognitiveSelect).toHaveValue('evaluating');

  // 6. Click the Generate button
  const generateBtn = page.locator('#btn-generate-draft');
  await expect(generateBtn).toBeVisible();
  await generateBtn.click();

  // 7. Verify sandbox loading state or error (since we're using mock / no API key, it might fail, but it should fire the API request)
  console.log('Verifying API request trigger...');
  const loadingState = page.locator('#sandbox-loading');
  await expect(loadingState).toBeVisible();

  console.log('Taking screenshot...');
  fs.mkdirSync('artifacts', { recursive: true });
  await page.screenshot({ path: 'artifacts/modal_screenshot.png' });

  console.log('Diagnostics Output completed.');
  console.log('Diagnostics Output:', JSON.stringify(diagnostics, null, 2));
});
