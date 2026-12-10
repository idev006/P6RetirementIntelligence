import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from 'tailwindcss'
import autoprefixer from 'autoprefixer'
import { fileURLToPath } from 'node:url'

const here = (path) => fileURLToPath(new URL(path, import.meta.url))

// The public calculator: its own source, theme and build, apart from the staff screen.
export default defineConfig({
  root: here('./calc'),
  base: './',
  plugins: [vue()],
  css: { postcss: { plugins: [tailwindcss({ config: here('./calc/tailwind.config.js') }), autoprefixer()] } },
  server: { port: 5174, proxy: { '/api': 'http://127.0.0.1:8770' } },
  build: { outDir: here('./dist-calc'), emptyOutDir: true },
})
