import { test, expect } from '@playwright/test';

test.describe('Landing Page', () => {
  // Use clean storage state so we are not logged in
  test.use({ storageState: { cookies: [], origins: [] } });

  test.beforeEach(async ({ page }) => {
    // Go to the landing page
    await page.goto('/');
  });

  test('should have the correct title and meta description', async ({ page }) => {
    await expect(page).toHaveTitle(/Tutor ?Track/);
    const description = await page.locator('meta[name="description"]').first().getAttribute('content');
    expect(description).toContain('WhatsApp');
  });

  test('should display the hero section', async ({ page }) => {
    const heroSection = page.locator('#hero');
    await expect(heroSection).toBeVisible();
    await expect(heroSection).toContainText('Run your tuition batches without the paperwork');
    await expect(heroSection).toContainText(/free until 31 March 2027|free for one month/i);
  });

  test('should have functional CTAs', async ({ page }) => {
    const startJourneyBtn = page.locator('#hero a:has-text("Start free")');
    await expect(startJourneyBtn).toBeVisible();
    await expect(startJourneyBtn).toHaveAttribute('href', '/signup');
    
    // Check if clicking it takes us to signup
    await startJourneyBtn.click();
    await expect(page).toHaveURL(/\/signup/);
  });

  test('register demo sends a parent update', async ({ page }) => {
    await page.locator('[data-student="Fathima"] [data-mark="absent"]').click();
    await expect(page.locator('#demo-to')).toHaveText("Fathima's parent");
    await expect(page.locator('#demo-text')).toContainText('missed Class 10 Physics');
  });

  test('should display role cards', async ({ page }) => {
    await page.goto('/');
    const rolesSection = page.locator('#roles');
    await expect(rolesSection).toBeVisible();
    
    for (const role of ['Tutors', 'Parents', 'Students', 'Institutes']) {
      await expect(rolesSection.locator(`h3:has-text("${role}")`)).toBeAttached();
    }
  });

  test('should display pricing section', async ({ page }) => {
    const pricingSection = page.locator('#pricing');
    await expect(pricingSection).toBeVisible();
    await expect(pricingSection).toContainText('Starter');
    await expect(pricingSection).toContainText(/free until 31 March 2027|first month free/i);

    const viewPricingBtn = pricingSection.locator('a:has-text("View All Pricing Plans")');
    await expect(viewPricingBtn).toBeVisible();
    await expect(viewPricingBtn).toHaveAttribute('href', '/pricing');
  });

  test('should display contact form', async ({ page }) => {
    const contactSection = page.locator('#contact');
    await expect(contactSection).toBeVisible();
    
    const nameInput = page.locator('#contact-name');
    const emailInput = page.locator('#contact-email');
    const messageInput = page.locator('#contact-message');
    const submitBtn = page.locator('#contact-submit-btn');
    
    await expect(nameInput).toBeVisible();
    await expect(emailInput).toBeVisible();
    await expect(messageInput).toBeVisible();
    await expect(submitBtn).toBeVisible();

    // Fill the form
    await nameInput.fill('Test User');
    await emailInput.fill('test@example.com');
    await messageInput.fill('This is a test message from Playwright.');
    
    // Intercept the API call or just check the status box
    await submitBtn.click();
    
    const statusBox = page.locator('#contact-status');
    await expect(statusBox).toBeVisible({ timeout: 15000 });
    await expect(statusBox).toContainText(/Message sent successfully|Message saved\/sent successfully/, { timeout: 15000 });
  });
});
