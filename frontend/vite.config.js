import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    strictPort: true,
    // o backend roda em 8000; o front fala com ele por /api sem CORS no dev
    proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } },
  },
  build: { outDir: 'dist' },
  // Os testes de `e2e/` sao do Playwright (`npm run test:e2e`), nao do
  // vitest: sem esta exclusao o `npm run test` tentava rodar os dois e
  // quebrava em `page is not defined`.
  test: { exclude: ['e2e/**', 'e2e-real/**', 'node_modules/**', 'dist/**'] },
})
