/**
 * End-to-end tests (design 13.1): real browser journeys on a laptop and a phone size.
 *
 * Needs the whole app running (docker compose up), then:
 *   npx playwright install chromium      (first time only)
 *   npm run e2e
 *
 * E2E_BASE_URL   the website (default http://localhost:3000)
 * MAILPIT_URL    the fake inbox that catches emails (default http://localhost:8025)
 * E2E_STAFF_*    a Super Admin for the support-access journey (W14); skipped if unset
 * PW_CHROME      path to an installed Chrome, instead of Playwright's own browser
 */
import { defineConfig, devices } from "@playwright/test";

const launchOptions = process.env.PW_CHROME ? { executablePath: process.env.PW_CHROME } : {};

export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "e2e-report" }]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    launchOptions,
  },
  projects: [
    { name: "laptop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "phone", use: { ...devices["Pixel 7"], launchOptions } },
  ],
});
