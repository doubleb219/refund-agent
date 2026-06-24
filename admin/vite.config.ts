import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Admin dashboard — runs on its own port (5174), separate from the customer
// storefront (5173). https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5174,
  },
})
