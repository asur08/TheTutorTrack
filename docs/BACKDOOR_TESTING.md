# TutorTrack AI: Backdoor Testing Bot Suite

This document provides instructions for using the automated "Backdoor Testing Bots" designed to harden the TutorTrack AI ecosystem. These bots simulate real user journeys across the Admin, Teacher, Student, and Parent portals.

## 🚀 Overview
The testing suite is built using **MS Playwright** and is configured to run against the local development environment (`APP_ENV=testing`).

### Key Bot Roles:
1.  **Admin Bot**: Validates user management, role assignment, and badge counters.
2.  **Teacher Bot**: Audits class creation, batch management, and fee verification.
3.  **Student Bot**: Checks quiz functionality, schedule views, and quest map previews.
4.  **Parent Bot**: Verifies the Linkage Wizard, child progress monitoring, and fee ledgers.

---

## 🛠️ Prerequisites
-   **Environment**: `APP_ENV=testing` must be set in your `.env` file or shell.
-   **Server**: The Flask app should be running (e.g., `python app.py` on port 5005).
-   **Playwright**: Installed via `npm install -D @playwright/test`.

---

## 🏃 Running the Bots

### 1. Run All Portal Audits
To perform a complete sweep of the entire ecosystem:
```bash
npx playwright test tests/portal_audits/
```

### 2. Run Individual Portal Tests
To focus on a specific role:
```bash
# Admin Portal Only
npx playwright test tests/portal_audits/admin.spec.js

# Teacher Portal Only
npx playwright test tests/portal_audits/teacher.spec.js

# Student Portal Only
npx playwright test tests/portal_audits/student.spec.js

# Parent Portal Only
npx playwright test tests/portal_audits/parent.spec.js
```

---

## 🔍 Understanding the "Backdoor"
The bots use dedicated testing endpoints to bypass standard OAuth/OTP flows during local development:
-   `/testing/login-as-admin`
-   `/testing/login-as-teacher`
-   `/testing/login-as-student`
-   `/testing/login-as-parent`

> [!WARNING]
> These routes are ONLY active when `APP_ENV=testing`. They are disabled in production for security.

---

## 📊 Visual Regression & Fallacy Detection
The suite is integrated with **Argos-CI**. Every test run captures high-fidelity screenshots to detect visual "fallacies" (e.g., broken layouts, missing badges, or flickering animations).

To view visual diffs locally:
```bash
npx playwright show-report
```

---

## 🧪 Identifying Issues
The bots are programmed to flag the following fallacies:
-   **Blank Screens**: Navigating between dashboard tabs resulting in empty views.
-   **Stale Badges**: Counters not updating after actions (e.g., pending approval not clearing).
-   **Broken Modals**: Dropdowns not populating or "Submit" buttons failing.
-   **Orphaned Links**: CTAs that lead to 404s or infinite loops.

For detailed logs, check the `tests/portal_audits/results/` directory.
