import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/
export default defineConfig(({ command }) => ({
  // Без цього Vite не бачить, що змінну не задано, і тягне в збірку сторінки лише для тестового сайту.
  define: command === 'build' ? { 'import.meta.env.VITE_DEMO': JSON.stringify(process.env.VITE_DEMO ?? '') } : {},
  plugins: [react()],
  server: {
    // В разработке запросы /api/* уходят на FastAPI, поэтому CORS не мешает.
    proxy: {
      '/api': process.env.API_URL ?? 'http://127.0.0.1:8000',
      '/media': process.env.API_URL ?? 'http://127.0.0.1:8000',  // фото товарів
    },
  },
  // Шрифти — завжди окремими файлами: вбудовані в CSS (data:) блокує політика безпеки сайту (nginx.conf).
  build: { assetsInlineLimit: (file) => (file.endsWith('.woff2') ? false : undefined) },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: { include: [/index\.css/] }, // інакше тести бачать стилі порожніми
  },
}))
