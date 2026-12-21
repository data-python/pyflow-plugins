import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath } from 'node:url'

const here = fileURLToPath(new URL('.', import.meta.url))

export default defineConfig({
  root: here,
  base: './',
  plugins: [vue()],
  build: {
    outDir: process.env.PLUGIN_UI_OUT || 'dist',
    emptyOutDir: true,
    sourcemap: false,
  },
})