import { test, expect } from '@playwright/test';

test.describe('Sentinel: Navigation Crawler', () => {
  // Navigation items to test (mirrors navItems in app-sidebar.tsx)
  const routes = [
    { name: 'Landing', path: '/' },
    { name: 'Dashboard', path: '/dashboard' },
    { name: 'My Classes', path: '/classes' },
    { name: 'Ledger', path: '/ledger' },
    { name: 'Syllabus', path: '/syllabus' },
    { name: 'Moderation', path: '/moderation' },
    { name: 'Support Center', path: '/support' },
  ];

  for (const route of routes) {
    test(`Verify ${route.name} (${route.path}) integrity`, async ({ page }) => {
      // Navigate to the route
      // Note: baseURL is set in playwright.config.ts to localhost:5005
      // But teacher pages might be on 3000 if they are Next.js
      // The app-sidebar uses absolute paths or relative? It's client side.
      // We will try both or rely on the baseURL.
      
      const targetUrl = route.path;
      console.log(`Sentinel: Auditing ${targetUrl}`);
      
      const response = await page.goto(targetUrl);
      
      // Pillar 1: Check HTTP Status
      expect(response?.status()).toBe(200);
      
      // Pillar 2: Link Identity (No redirects to unexpected places)
      // Exception: / might redirect to /dashboard, which is fine.
      // Exception: /syllabus redirects to /classes, which is also fine.
      if (route.path !== '/' && route.path !== '/syllabus') {
         expect(page.url()).toContain(route.path);
      }

      // Pillar 3: Blank Page Detection
      // Check for the presence of the Sidebar or a specific content container
      // If the page is blank, these elements won't exist.
      await expect(page.locator('body')).not.toBeEmpty();
      
      // Verify Sidebar is present (means the layout loaded)
      // In mobile, it might be hidden, so we check for its existence in DOM
      await expect(page.locator('nav, aside, .sidebar').first()).toBeAttached();

      // Pillar 4: Image Integrity
      const images = await page.locator('img').all();
      for (const img of images) {
        const src = await img.getAttribute('src');
        const isVisible = await img.isVisible();
        if (src && isVisible) {
          const isBroken = await img.evaluate((el: HTMLImageElement) => !el.complete || el.naturalWidth === 0);
          if (isBroken) {
            console.error(`Sentinel: Broken image detected at ${targetUrl}: ${src}`);
          }
          expect(isBroken, `Image with src "${src}" is broken at ${targetUrl}`).toBe(false);
        }
      }

      // Check for "Generic Error" text
      await expect(page.locator('body')).not.toContainText('Internal Server Error');
      await expect(page.locator('body')).not.toContainText('404 Not Found');
    });
  }
});

test.describe('Sentinel: Public Links, Forms & Interactive Controls', () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test('Public pages have zero broken internal links', async ({ page, request }) => {
    const publicPages = ['/', '/pricing', '/contact', '/login', '/signup'];
    const checked = new Map<string, number>();

    for (const route of publicPages) {
      await page.goto(route, { waitUntil: 'domcontentloaded' });
      const hrefs = await page.locator('a[href]').evaluateAll((els) =>
        els.map((el) => el.getAttribute('href') || '').filter(Boolean)
      );

      for (const href of hrefs) {
        if (!href.startsWith('/') || href.startsWith('//')) continue;
        const pathOnly = href.split('#')[0] || '/';
        if (!checked.has(pathOnly)) {
          const resp = await request.get(pathOnly, { maxRedirects: 0 });
          checked.set(pathOnly, resp.status());
        }
        const status = checked.get(pathOnly)!;
        expect(status, `Broken internal link "${href}" on ${route} (HTTP ${status})`).toBeLessThan(400);
      }
    }
  });

  test('Pricing toggles and tabs switch cleanly', async ({ page }) => {
    await page.goto('/pricing', { waitUntil: 'domcontentloaded' });
    const annualBtn = page.locator('#toggle-annual');
    const monthlyBtn = page.locator('#toggle-monthly');
    await expect(annualBtn).toBeVisible();
    await annualBtn.click();
    await expect(page.locator('.period-display').first()).toContainText('/yr');
    await monthlyBtn.click();
    await expect(page.locator('.period-display').first()).toContainText('/mo');

    // Institute plans are hidden while INSTITUTES_ENABLED is off.
    await expect(page.locator('#tab-institution')).toHaveCount(0);
    await expect(page.locator('#grid-institution')).toHaveCount(0);
    await expect(page.locator('#grid-individual')).toBeVisible();
  });

  test('Auth forms render enabled primary submit buttons', async ({ page }) => {
    await page.goto('/login', { waitUntil: 'domcontentloaded' });
    await expect(page.locator('form button[type="submit"]').first()).toBeEnabled();

    await page.goto('/signup', { waitUntil: 'domcontentloaded' });
    await expect(page.locator('#signup-form button[type="submit"]')).toBeEnabled();
  });
});
