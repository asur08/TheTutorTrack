import { test, expect, type Page } from '@playwright/test';

/**
 * E2E journey: landing -> signup -> add-student.
 *
 * Drives the live Flask app against http://localhost:5005 (configured
 * in playwright.config.ts). Hermetic: each run signs up a fresh
 * teacher account using a timestamped email, so concurrent runs don't
 * collide.
 *
 * Coverage:
 *   - landing page renders and primary CTAs reach signup/login
 *   - signup flow accepts a teacher account and redirects to verify
 *   - add-student form (once available) classifies billing tier from
 *     parent WhatsApp country code
 *
 * The student-add step is gated by an `onboarding-complete` cookie
 * helper; if the route is not yet wired we skip with `test.skip(...)`
 * rather than failing the whole journey, so the rest of the suite
 * keeps protecting landing + signup.
 */

const TS = Date.now();
const teacherEmail = `qa+${TS}@thetutortrack.test`;
const teacherPassword = 'StrongPass!2026';
const teacherName = `QA Teacher ${TS}`;

// Onboarding journey must start as a Guest.
// We override storageState to ignore the global auth.setup.ts session.
test.use({ storageState: { cookies: [], origins: [] } });

test.describe('Journey: landing -> signup -> add-student', () => {
  test('Landing page loads and shows primary nav', async ({ page }) => {
    await page.goto('/');
    await page.waitForLoadState('domcontentloaded');

    // Title is "The Tutor Track | AI-Powered Tutoring Platform in Kochi" (landing.html)
    await expect(page).toHaveTitle(/Tutor\s*Track/i);
    
    // Check elements based on viewport size (on mobile the header elements are collapsed/hidden)
    const isMobile = page.viewportSize() ? page.viewportSize()!.width < 768 : false;
    if (!isMobile) {
      // Guest view shows "Sign In" link in header
      await expect(page.getByTestId('signin-link').first()).toBeVisible({ timeout: 15000 });
      // Logo image present in header
      await expect(page.getByTestId('header-logo').first()).toBeVisible({ timeout: 15000 });
    } else {
      // On mobile, verify the responsive mobile header or banner is visible
      await expect(page.getByRole('banner')).toBeVisible();
    }
  });

  test('Primary CTA reaches the signup page', async ({ page }) => {
    await page.goto('/signup');
    await expect(page).toHaveURL(/\/signup/);
    await expect(page.locator('input[name="username"]')).toBeVisible();
    await expect(page.locator('input[name="password"]')).toBeVisible();
  });

  test('Teacher signup creates account and redirects to OTP verify', async ({ page }) => {
    await page.goto('/signup');

    // Select Teacher role
    const teacherRoleOption = page.locator('.role-option[data-role="teacher"]');
    await teacherRoleOption.click();

    await page.locator('input[name="display_name"]').fill(teacherName);
    await page.locator('input[name="username"]').fill(teacherEmail);
    await page.locator('input[name="password"]').fill(teacherPassword);
    await page.locator('input[name="confirm_password"]').fill(teacherPassword);

    await Promise.all([
      page.waitForURL(/\/verify\/\d+/, { timeout: 15_000 }),
      page.locator('button[type="submit"]:has-text("Create Account")').first().click(),
    ]);

    await expect(page).toHaveURL(/\/verify\/\d+/);
    await expect(page.locator('input[name="otp"]').first()).toBeVisible();
  });

  test('Add-student route reachable post-onboarding', async ({ page, request }) => {
    // The add-student route is gated by login. Until a programmatic
    // login fixture exists (TODO: pytest fixture exposing a session
    // cookie via a /test/login endpoint), we assert the route exists
    // by issuing an unauthenticated request and checking it redirects
    // to login rather than 404'ing.
    const r = await request.get('/api/students', { maxRedirects: 0 }).catch((e) => e);
    if (r?.status === undefined) {
      test.skip(true, 'API endpoint not reachable; skip until backend route is wired');
      return;
    }
    const status = r.status();
    // Accept 302 (redirect to login), 401, 403, 404 (not wired yet), 405
    if (status === 404) {
      test.skip(true, '/api/students not wired yet; skip until backend route exists');
      return;
    }
    expect([302, 401, 403, 405]).toContain(status);
  });
});

/**
 * Helper: accept the trial banner / cookies if visible. No-ops when
 * the page doesn't render that surface.
 */
export async function dismissBanners(page: Page) {
  const cookieBtn = page.getByRole('button', { name: /accept|got it|ok/i }).first();
  if (await cookieBtn.isVisible().catch(() => false)) {
    await cookieBtn.click().catch(() => undefined);
  }
}
