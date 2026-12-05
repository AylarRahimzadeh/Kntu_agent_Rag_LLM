import base from './playwright.config.js'

// Demo-mode checks run against a dev/preview server built with
// VITE_DEMO_MODE=true (default http://localhost:5180). Start that server first:
//   $env:VITE_DEMO_MODE='true'; npm run dev -- --port 5180
// Then:
//   npx playwright test -c playwright.demo.config.js e2e/login_phase15.spec.js --grep demo
export default {
  ...base,
  use: {
    ...base.use,
    baseURL: process.env.DEMO_BASE_URL || 'http://localhost:5180',
  },
  webServer: undefined,
}
