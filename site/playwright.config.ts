import { defineConfig, devices } from '@playwright/test'

const PORT = 8123
const still = { reducedMotion: 'reduce' } as const

// The tests use the finished page (npm run build) with our own server and the made-up league. Nothing leaves the computer.
export default defineConfig({
  testDir: 'tests',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0, // a test that only passes sometimes has to be fixed
  timeout: 60_000, // the other checks run beside this one, and can slow it down
  expect: { timeout: 15_000 },
  workers: process.env.CI ? 2 : '50%',
  reporter: 'list',
  snapshotPathTemplate: 'tests/pictures/{projectName}/{arg}{ext}',
  use: { baseURL: `http://127.0.0.1:${PORT}`, contextOptions: still },
  projects: [
    { name: 'computer', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 800 } } },
    { name: 'phone', use: { ...devices['Pixel 7'], viewport: { width: 393, height: 852 }, deviceScaleFactor: 2 } },
  ],
  webServer: {
    command: `uv run -q python -m nba_cap.chat_server --port ${PORT}`,
    cwd: '..',
    url: `http://127.0.0.1:${PORT}/api/start`,
    reuseExistingServer: false,
  },
})
