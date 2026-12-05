import { defineConfig, devices } from '@playwright/test'

// Tests normally reuse the preview server on 5173. Set PLAYWRIGHT_BASE_URL to
// run against an already-running server on another port (e.g. a demo build or
// a preview that had to fall back because 5173 was occupied).
const BASE_URL = process.env.PLAYWRIGHT_BASE_URL || 'http://localhost:5173'
const EXTERNAL_SERVER = Boolean(process.env.PLAYWRIGHT_BASE_URL)

export default defineConfig({
  testDir: './e2e',
  timeout: 30000,
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: BASE_URL,
    channel: 'chrome',
    trace: 'on-first-retry',
  },
  projects: [
    {
      name: 'Mobile RTL (360px)',
      use: {
        viewport: { width: 360, height: 740 },
      },
    },
    {
      name: 'Tablet RTL (768px)',
      use: {
        viewport: { width: 768, height: 1024 },
      },
    },
    {
      name: 'Desktop RTL (1280px)',
      use: {
        viewport: { width: 1280, height: 800 },
      },
    },
  ],
  webServer: EXTERNAL_SERVER
    ? undefined
    : {
        command: 'npm run preview -- --port 5173',
        port: 5173,
        reuseExistingServer: !process.env.CI,
        timeout: 120000,
      },
})
