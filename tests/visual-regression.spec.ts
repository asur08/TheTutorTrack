import { test } from '@playwright/test';
import { argosScreenshot } from '@argos-ci/playwright';

/**
 * Visual-regression smoke. Argos uploads each screenshot, compares it
 * to the baseline on `main`, and posts a PR comment if anything moved.
 *
 * Free tier: 5,000 screenshots/month per account. We currently cover
 * 3 viewports x 3 routes = 9 screenshots per run. CI runs only on PRs
 * + main pushes, so monthly burn is well below the cap.
 *
 * Setup (one-time):
 *   1. Sign up at https://app.argos-ci.com with the GitHub account
 *      that owns this repo.
 *   2. Install the Argos GitHub App on the repo.
 *   3. Copy the ARGOS_TOKEN from the Argos project settings.
 *   4. Add it to GitHub repo Secrets as ARGOS_TOKEN.
 *   5. The CI workflow at .github/workflows/visual.yml passes the
 *      token through automatically.
 */

const ROUTES: { name: string; path: string }[] = [
  { name: 'landing',  path: '/' },
  { name: 'pricing',  path: '/pricing' },
  { name: 'login',    path: '/login' },
];

const VIEWPORTS = [
  { name: 'mobile',  width: 390,  height: 844  },
  { name: 'tablet',  width: 834,  height: 1112 },
  { name: 'desktop', width: 1440, height: 900  },
];

for (const route of ROUTES) {
  for (const vp of VIEWPORTS) {
    test(`${route.name} @ ${vp.name}`, async ({ page }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.goto(route.path, { waitUntil: 'networkidle' });

      // Stabilise dynamic surfaces so screenshots are deterministic.
      // Disable animations + freeze time-based widgets (e.g. countdowns).
      await page.evaluate(() => {
        const nonce = document.querySelector('script[nonce], style[nonce]')?.getAttribute('nonce') || '';
        const style = document.createElement('style');
        if (nonce) {
          style.setAttribute('nonce', nonce);
        }
        style.innerHTML = `
          *, *::before, *::after {
            animation-duration: 0s !important;
            animation-delay: 0s !important;
            transition-duration: 0s !important;
            transition-delay: 0s !important;
          }
        `;
        document.head.appendChild(style);
      });

      // Web fonts: wait for them to settle so a font swap doesn't fail diff.
      await page.evaluate(() => document.fonts?.ready);

      await argosScreenshot(page, `${route.name}-${vp.name}`, {
        // fullPage on long pages catches below-the-fold regressions.
        fullPage: true,
      });
    });
  }
}
