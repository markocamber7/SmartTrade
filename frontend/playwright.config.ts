import { defineConfig, devices } from "@playwright/test";

/** End-to-end tests of the main screens. The API is mocked in the browser (e2e/mock.ts), so no backend is needed. */
export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.e2e.ts",
  timeout: 30_000,
  retries: 0,
  reporter: [["list"]],
  use: { baseURL: "http://127.0.0.1:4173", trace: "off" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1360, height: 900 } } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
  webServer: { command: "npx vite --port 4173 --strictPort --host 127.0.0.1", url: "http://127.0.0.1:4173", reuseExistingServer: true, timeout: 60_000, env: { VITE_API_TOKEN: "e2e-token" } },
});
