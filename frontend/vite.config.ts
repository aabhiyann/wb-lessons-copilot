import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Build straight into the FastAPI static folder, so one `databricks apps deploy` ships both.
// In dev, Vite proxies /api to a locally running uvicorn so the hook talks to the real endpoint.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: '../src/app/static',
    emptyOutDir: true,
  },
  server: {
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
