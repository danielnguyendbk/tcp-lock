import { fileURLToPath } from 'node:url'
import { defineConfig } from '@playwright/test'

const apiTarget = 'http://127.0.0.1:18081'
const testDatabase = process.env.TEST_DATABASE_URL
if (!testDatabase || !/^postgresql(?:\+psycopg)?:\/\/[^@]+@(?:127\.0\.0\.1|localhost):55434\/tcp_lock_test$/.test(testDatabase)) {
  throw new Error('Set TEST_DATABASE_URL for the dedicated loopback PostgreSQL test service.')
}
const python = process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : '.venv/bin/python'

export default defineConfig({
  testDir: './tests',
  testMatch: 'backend.spec.ts',
  use: { baseURL: 'http://127.0.0.1:4174', channel: 'chrome' },
  webServer: [
    {
      command: python + ' -m uvicorn app.main:app --host 127.0.0.1 --port 18081',
      env: { DATABASE_URL: testDatabase, APP_ENV: 'test' },
      cwd: fileURLToPath(new URL('../tcp-lock-Backend', import.meta.url)),
      url: apiTarget + '/api/health',
    },
    {
      command: 'npm run preview:api -- --port 4174 --strictPort',
      url: 'http://127.0.0.1:4174',
      env: { TCP_LOCK_API_TARGET: apiTarget },
    },
  ],
  reporter: 'list',
})
