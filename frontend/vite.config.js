import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

const backend = process.env.STUDYPATH_BACKEND || 'http://127.0.0.1:8000'
const proxy = { target: backend, changeOrigin: true }

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    open: true,
    proxy: {
      '/media': proxy,
      '/api': proxy,
      '/admin/': proxy,
      '/static/': proxy,
    },
  },
})
