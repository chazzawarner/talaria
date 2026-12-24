import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  server: { port: 5199, strictPort: true, watch: { ignored: ['**/src-tauri/**'] } },
  build: {
    target: 'safari16',
    chunkSizeWarningLimit: 2000,
    rollupOptions: { input: ['index.html', 'design.html'] },
  },
  test: { include: ['src/**/*.test.ts'] },
})
