import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: 'tests',
  workers: 1,
  timeout: 150000,
  expect: { timeout: 15000 },
  use: {
    actionTimeout: 18000,
    baseURL: 'http://127.0.0.1:15173',
    screenshot: 'only-on-failure',
  },
  webServer: {
    command:
      'npm run dev -- --mode e2e --host 127.0.0.1 --port 15173 --strictPort',
    url: 'http://127.0.0.1:15173',
    env: {
      VITE_FIREBASE_PROJECT_ID: 'demo-trustdesk',
      VITE_FIREBASE_APP_ID: 'demo',
      VITE_FIREBASE_API_KEY: 'demo',
      VITE_FIREBASE_AUTH_DOMAIN: 'demo-trustdesk.firebaseapp.com',
      VITE_API_BASE_URL: 'http://127.0.0.1:18081',
    },
  },
})
