import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    // Convenience proxy so the frontend can call `/api/*` in dev without CORS.
    // (The typed client in src/services/api.ts uses VITE_API_BASE directly.)
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
    },
  },
})
