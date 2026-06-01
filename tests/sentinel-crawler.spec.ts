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
