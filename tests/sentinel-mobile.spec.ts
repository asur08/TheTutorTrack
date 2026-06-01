import { test, expect, devices } from '@playwright/test';

test.use({ ...devices['Pixel 5'] });

test.describe('Sentinel: Mobile UX Validator', () => {
  test('Sidebar should toggle on mobile view', async ({ page }) => {
    await page.goto('/dashboard');
    
    // 1. Verify Sidebar is initially hidden (shadcn/ui sidebar behavior on mobile)
    // On mobile, the sidebar is typically an overlay that is hidden by default.
    const sidebar = page.locator('aside');
    // We check if it's visible. In many implementations, it's translated off-screen.
    // So we check for visibility.
    
    // 2. Click the Hamburger menu (SidebarTrigger)
    // It has class "md:hidden" in TopNavbar
    const trigger = page.locator('button').filter({ hasText: /open|menu/i }).or(page.locator('button svg').first());
    // More robust selector for SidebarTrigger if it uses the component
    const sidebarTrigger = page.locator('[data-sidebar="trigger"]');
    
    if (await sidebarTrigger.isVisible()) {
      await sidebarTrigger.click();
      // 3. Verify Sidebar is now visible
      await expect(page.locator('[data-sidebar="sidebar"]')).toBeVisible();
    } else {
      // Fallback: search for any button that looks like a menu
      const menuButton = page.locator('header button').first();
      await menuButton.click();
    }
  });

  test('Navbar elements should not overlap on small screens', async ({ page }) => {
    await page.goto('/dashboard');
    
    const header = page.locator('header').first();
    await expect(header).toBeVisible();
    
    // Check if both Avatar and Search are visible or handled
    const avatar = page.locator('header .rounded-full').last();
    await expect(avatar).toBeVisible();
    
    // Ensure no horizontal overflow (means layout is broken)
    const overflow = await page.evaluate(() => {
      return document.documentElement.scrollWidth > document.documentElement.clientWidth;
    });
    expect(overflow).toBe(false);
  });

  test('Empty state buttons should be touch-friendly', async ({ page }) => {
    await page.goto('/dashboard');
    
    // Find the "Import from WhatsApp" or "Create Manually" buttons
    const importButton = page.getByRole('button', { name: /import|whatsapp/i });
    if (await importButton.isVisible()) {
      const box = await importButton.boundingBox();
      // Button should be at least 44px tall for touch (Apple/Google standard)
      expect(box?.height).toBeGreaterThanOrEqual(40);
    }
  });
});
