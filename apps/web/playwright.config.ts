import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests run against the real stack: Next.js (:3000), FastAPI (:8000) on the dev
 * database, and Mailpit (:8025) for emails. Start local services first
 * (scripts/dev-services.ps1 start); the servers below start automatically if not running.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] }, testMatch: /journey\.spec\.ts/ },
  ],
  webServer: [
    {
      command: "uv run uvicorn app.main:app --port 8000",
      cwd: "../api",
      url: "http://localhost:8000/api/v1/health/ready",
      // Always a fresh API: the suite creates many accounts from one IP, which the production
      // rate limits would block (limits are covered by the API's own tests). Stop any dev API
      // on :8000 before running.
      reuseExistingServer: false,
      env: { EMAIL_PROVIDER: "smtp", RATE_LIMIT_ENABLED: "false" },
    },
    {
      command: "pnpm start --port 3000",
      url: "http://localhost:3000",
      reuseExistingServer: true,
    },
  ],
});
