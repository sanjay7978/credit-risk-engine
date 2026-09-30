import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    // tests/phase6_integration.test.js uses node:test and runs under `node --test`.
    include: ['tests/**/*.test.jsx'],
    setupFiles: ['tests/setup.js'],
  },
})
