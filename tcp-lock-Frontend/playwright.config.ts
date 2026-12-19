import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  testMatch: 'dashboard.spec.ts',
  use: { baseURL: 'http://127.0.0.1:4173', channel: 'chrome' },
  webServer: {
    command: 'npm run build:demo && npm run preview:demo -- --port 4173 --strictPort',
    url: 'http://127.0.0.1:4173',
  },
  reporter: 'list',
})
