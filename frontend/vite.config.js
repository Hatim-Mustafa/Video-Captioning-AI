import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': {
        target: 'https://caption-generator-ee9de7a2515e.herokuapp.com/',
        changeOrigin: true,
      },
    },
  },
})
