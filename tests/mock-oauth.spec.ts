import { test, expect } from '@playwright/test';

test.describe('Mock OAuth Bypass', () => {
  test('should show mock login button and log in successfully', async ({ page }) => {
    // Navigate to login page
    await page.goto('/login');

    // Check if Mock OAuth button is visible
    const mockButton = page.getByRole('link', { name: /Sign in with Mock OAuth/i });
    await expect(mockButton).toBeVisible();

    // Click the button
    await mockButton.click();

    // Verify successful login (should redirect to root dashboard for teachers)
    await expect(page).toHaveURL('http://localhost:5005/');
    
    // Check for dashboard greeting
    await expect(page.getByText(/Welcome back/i)).toBeVisible();
    
    // Optional: Take a screenshot for Argos
    await page.screenshot({ path: 'screenshots/dashboard.png' });
  });
});
