# TutorTrack AI: Sentinel QA Bot Documentation

The Sentinel bot is a suite of Playwright-driven automated tests designed to monitor the health and integrity of the TutorTrack AI platform. It serves as an early-warning system for regressions, broken links, and UI failures.

## 1. Key Test Suites

### A. Navigation Crawler (`tests/sentinel-crawler.spec.ts`)
Performs a deep audit of the platform's core routes.
- **HTTP Status Check**: Verifies that all routes return a `200 OK`.
- **Identity Verification**: Ensures the user lands on the correct URL (no unexpected redirects).
- **Blank Page Detection**: Confirms that the DOM is not empty and that the main layout (sidebar/nav) is rendered.
- **Error Text Scanning**: Scans for "Internal Server Error" or "404 Not Found" in the body.
- **Image Integrity**: (New) Automatically detects broken or missing images on each page.

### B. Mobile Viewport Audit (`tests/sentinel-mobile.spec.ts`)
Simulates user interactions on mobile devices to ensure the Bento-grid and sidebar are responsive and functional.

## 2. How to Run Sentinel

### Local Execution
Ensure your local server is running on port 5005 before starting.

```bash
# Run all Sentinel tests
npx playwright test tests/sentinel-

# Run specifically the Crawler
npx playwright test tests/sentinel-crawler.spec.ts

# Run with UI mode for debugging
npx playwright test tests/sentinel- --ui
```

### Continuous Integration (CI)
Sentinel is integrated into the GitHub Actions pipeline. Every PR to `main` triggers the `E2E journey` workflow, which runs the core journey tests.

## 3. Visual Regression (Argos CI)
The platform uses [Argos CI](https://app.argos-ci.com/asur08/tutortrack-ai) to detect visual regressions. Every push to `main` or PR updates the Argos build, providing a side-by-side comparison of UI changes.

## 4. Maintenance
- **Adding Routes**: Update the `routes` array in `tests/sentinel-crawler.spec.ts` when adding new main pages.
- **Asset Integrity**: The crawler automatically checks `<img>` tags. Ensure new assets have proper `alt` text for better accessibility and identification.
