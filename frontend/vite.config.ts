import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // В разработке запросы /api/* уходят на FastAPI, поэтому CORS не мешает.
    proxy: {
      '/api': process.env.API_URL ?? 'http://127.0.0.1:8000',
      '/media': process.env.API_URL ?? 'http://127.0.0.1:8000',  // фото товарів
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
})
