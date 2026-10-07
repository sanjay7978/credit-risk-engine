import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    // The only chunk above Vite's 500 kB default is the landing hero's realistic 3D scene
    // (three, drei, postprocessing), lazy-loaded on the landing page when WebGL is available.
    chunkSizeWarningLimit: 1200,
  },
  test: {
    environment: 'jsdom',
    // tests/phase6_integration.test.js uses node:test and runs under `node --test`.
    include: ['tests/**/*.test.jsx'],
    setupFiles: ['tests/setup.js'],
  },
})
