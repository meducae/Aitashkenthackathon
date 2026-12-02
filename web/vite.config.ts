import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The API runs on 127.0.0.1:8740 in development (`uv run xray serve`); the proxy keeps cookies same-origin.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': { target: 'http://127.0.0.1:8740', changeOrigin: false },
      '/healthz': { target: 'http://127.0.0.1:8740' },
      '/readyz': { target: 'http://127.0.0.1:8740' },
    },
  },
  build: {
    chunkSizeWarningLimit: 900,
  },
})
