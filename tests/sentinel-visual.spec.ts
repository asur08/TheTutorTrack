import { test } from '@playwright/test';
import { argosScreenshot } from '@argos-ci/playwright';

const ROUTES = [
  { name: 'dashboard', path: '/dashboard' },
  { name: 'classes', path: '/classes' },
  { name: 'ledger', path: '/ledger' },
  { name: 'syllabus', path: '/syllabus' },
  { name: 'moderation', path: '/moderation' },
  { name: 'support', path: '/support' },
];

test.describe('Sentinel: Visual Integrity', () => {
  for (const route of ROUTES) {
    test(`Capture screenshot of ${route.name}`, async ({ page }) => {
      await page.goto(route.path, { waitUntil: 'networkidle' });
      
      // Wait for any animations to finish or force them to finish
      await page.addStyleTag({
        content: `
          *, *::before, *::after {
            animation-duration: 0.01s !important;
            animation-delay: 0s !important;
            transition-duration: 0.01s !important;
            transition-delay: 0s !important;
          }
        `,
      });

      // Hide dynamic data that might cause false positives (e.g. AI Energy Tracker)
      // Actually, we want to see if the UI breaks.
      
      await argosScreenshot(page, `sentinel-${route.name}`, {
        fullPage: true,
      });
    });
  }
});
