import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// base './' lets the Python server host the build under /app/ (or anywhere else)
export default defineConfig(({ mode }) => ({
  base: './',
  plugins: [vue()],
  define: { __STUB__: JSON.stringify(mode === 'stub') },
  server: { proxy: { '/api': 'http://127.0.0.1:8765' } },
  build: { outDir: 'dist', emptyOutDir: true },
  test: { environment: 'jsdom', globals: true },
}))
