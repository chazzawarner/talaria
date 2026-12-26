import { defineConfig } from '@playwright/test'

// Always headless: tests must never open a window. A separate build lets them run beside the open app;
// NODE_ENV keeps React's warnings, which the tests treat as failures.
export default defineConfig({
  testDir: 'tests',
  fullyParallel: true,
  workers: process.env.CI ? 4 : 6, // GitHub's machines have four cores.
  // CI has no graphics card, so there the page can be busy drawing for longer than the usual 5 s.
  expect: { timeout: process.platform === 'linux' ? 20_000 : 5_000 },
  // The Mac app draws with WebKit. Chromium is what the random runs use. Without a graphics card it draws 3D with
  // SwiftShader, which is slow, so on Linux it is sent to Mesa instead. Mesa's software renderer is on Chromium's
  // blocklist, hence the second flag.
  projects: [{ name: 'webkit', use: { browserName: 'webkit' } }, { name: 'chromium', use: { browserName: 'chromium', launchOptions: { args: process.platform === 'darwin' ? ['--use-angle=metal'] : ['--use-angle=gl-egl', '--ignore-gpu-blocklist'] } } }],
  use: { baseURL: 'http://localhost:5198', headless: true, viewport: { width: 1440, height: 900 } },
  webServer: { command: 'npx vite build --outDir node_modules/.ui-test --logLevel error && npx vite preview --outDir node_modules/.ui-test --port 5198 --strictPort', env: { NODE_ENV: 'development' }, url: 'http://localhost:5198', reuseExistingServer: false },
})
