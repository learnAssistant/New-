import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react(), {
    name: 'dev-csp-react-refresh',
    apply: 'serve',
    transformIndexHtml(html) { return html.replace("script-src 'self';", "script-src 'self' 'unsafe-inline';") },
  }],
  server: { host: 'localhost', port: 5173, strictPort: true },
  preview: { host: 'localhost', port: 5173, strictPort: true },
  build: { rollupOptions: { output: { manualChunks: { validation: ['zod'], react: ['react', 'react-dom'] } } } },
  test: { environment: 'jsdom', setupFiles: ['./src/testSetup.ts'], restoreMocks: true },
})
