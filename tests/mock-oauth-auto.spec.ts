import { test, expect } from '@playwright/test';

test.describe('Mock OAuth Auto-Detection', () => {
  test('should trigger mock login when host looks like a Render PR', async ({ page }) => {
    // Navigate to login page with a spoofed host header
    await page.route('**/*', route => {
      const headers = { ...route.request().headers(), 'host': 'tutortrack-ai-pr-1.onrender.com' };
      route.continue({ headers });
    });

    await page.goto('/login');

    // Check if Mock OAuth button is visible (it should be because of auto-detection)
    const mockButton = page.getByRole('link', { name: /Sign in with Mock OAuth/i });
    await expect(mockButton).toBeVisible();

    // Click the button
    await mockButton.click();

    // Verify successful login
    await expect(page).toHaveURL('http://tutortrack-ai-pr-1.onrender.com/');
    await expect(page.getByText(/Welcome back/i)).toBeVisible();
  });
});
