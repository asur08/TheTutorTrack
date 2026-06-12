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
  await aiBtn.click();
  await page.waitForTimeout(500);

  console.log('Checking computed style and bounding rect of modal and child...');
  const diagnostics = await page.evaluate(() => {
    const modal = document.getElementById('aiAssignmentModal');
    const container = modal?.querySelector('.bg-zinc-50') as HTMLElement;
    const input = document.getElementById('ai-topic-name');

    if (!modal) return { error: 'Modal not found' };
    if (!container) return { error: 'Container .bg-zinc-50 not found' };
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

  console.log('Taking screenshot...');
  fs.mkdirSync('artifacts', { recursive: true });
  await page.screenshot({ path: 'artifacts/modal_screenshot.png' });

  console.log('Diagnostics Output completed.');
  console.log('Diagnostics Output:', JSON.stringify(diagnostics, null, 2));
});
