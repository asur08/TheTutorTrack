import { test as setup, expect } from '@playwright/test';
import path from 'path';

const authFile = path.join(__dirname, '../playwright/.auth/user.json');

setup('authenticate as teacher', async ({ page }) => {
  // Use the backdoor testing endpoint if available, otherwise use standard login
  // Use the backdoor testing endpoint for speed and reliability
  await page.goto('http://127.0.0.1:5005/testing/login-as-teacher');

  // Wait for dashboard to load
  await page.waitForURL('**/dashboard');
  
  // End of authentication steps.
  await page.context().storageState({ path: authFile });
});
