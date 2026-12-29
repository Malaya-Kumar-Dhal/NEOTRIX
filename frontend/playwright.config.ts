import { defineConfig } from '@playwright/test'

// The app uses one isolated SQLite database across routes; UI flows that create
// or delete fixtures must run serially so one case cannot invalidate another.
export default defineConfig({
  workers: 1,
  fullyParallel: false,
  retries: 0,
  use: process.env.NEOTRIX_PLAYWRIGHT_EXECUTABLE
    ? { launchOptions: { executablePath: process.env.NEOTRIX_PLAYWRIGHT_EXECUTABLE } }
    : {},
})
