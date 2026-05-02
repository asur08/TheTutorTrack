import { test, expect } from '@playwright/test';

test.describe('Teacher Batch Workspace', () => {
  const batchId = '123';
  const workspaceUrl = `http://localhost:3000/teacher/classes/${batchId}`;

  test.beforeEach(async ({ page }) => {
    // Mock the workspace data API
    await page.route(`**/api/classes/${batchId}/workspace`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          batch: {
            id: 123,
            name: 'Class 10 - Mathematics',
            subject: 'Mathematics'
          },
          syllabus: [
            {
              id: 1,
              name: 'Quadratic Equations',
              status: 'pending',
              planned_hours: 5,
              taught_hours: 2
            },
            {
              id: 2,
              name: 'Trigonometry',
              status: 'completed',
              planned_hours: 8,
              taught_hours: 8
            }
          ],
          roster: [
            {
              id: 1,
              name: 'Arjun Singh',
              status: 'active',
              parent_id: 101
            },
            {
              id: 2,
              name: 'Sanya Malhotra',
              status: 'active',
              parent_id: 102
            }
          ]
        })
      });
    });

    // Mock the toggle syllabus API
    await page.route(`**/api/classes/${batchId}/syllabus/toggle`, async (route) => {
      if (route.request().method() === 'POST') {
        const body = JSON.parse(route.request().postData() || '{}');
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({
            success: true,
            new_status: 'completed',
            topic_id: body.chapter_id
          })
        });
      }
    });
  });

  test('should display batch details and roster', async ({ page }) => {
    // Note: We are assuming the Next.js app is running on port 3000
    // In a real CI environment, we would start the server first.
    // For this test, we navigate to the page and check the UI.
    await page.goto(workspaceUrl);

    // Check Header
    await expect(page.getByText('Class 10 - Mathematics Workspace')).toBeVisible();
    await expect(page.getByText('Mathematics • 2 Students enrolled')).toBeVisible();

    // Check Student Roster
    await expect(page.getByText('Student Roster')).toBeVisible();
    await expect(page.getByText('Arjun Singh')).toBeVisible();
    await expect(page.getByText('Sanya Malhotra')).toBeVisible();
  });

  test('should display syllabus GPS and toggle topic status', async ({ page }) => {
    await page.goto(workspaceUrl);

    // Check Syllabus GPS
    await expect(page.getByText('Syllabus GPS')).toBeVisible();
    await expect(page.getByText('Quadratic Equations')).toBeVisible();
    
    // Check if Trigonometry is marked as completed (should have a check icon or specific class)
    // In our implementation, completed items have "text-primary" and a CheckCircle2 icon
    const completedTopic = page.getByText('Trigonometry');
    await expect(completedTopic).toHaveClass(/text-primary/);

    // Toggle Quadratic Equations
    const pendingTopic = page.getByText('Quadratic Equations');
    await pendingTopic.click();

    // After toggle, it should become completed (mocked response returns 'completed')
    await expect(pendingTopic).toHaveClass(/text-primary/);
  });
});
