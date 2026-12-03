import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'node',
    include: ['src/**/*.test.{ts,tsx}'],
    restoreMocks: true,
    setupFiles: ['src/test/setup.ts'],
    // The development machine runs many sessions at once, and interaction-heavy tests that take 1-2 s alone can pass
    // 5 s under load. A longer timeout changes how long a test may take, never what it asserts.
    testTimeout: 20_000,
    hookTimeout: 20_000,
  },
})
