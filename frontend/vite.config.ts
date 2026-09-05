import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const DJANGO_ORIGIN = 'http://localhost:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 8400,
    proxy: {
      '/api': { target: DJANGO_ORIGIN, changeOrigin: true },
      '/admin': { target: DJANGO_ORIGIN, changeOrigin: true },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/setupTests.ts'],
  },
})
