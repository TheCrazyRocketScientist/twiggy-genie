import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The build goes straight into app/static, which FastAPI serves (index.html at /, bundles at /assets).
// Committed, so the Render deploy stays Python-only. `npm run dev` proxies the API to a local server on 8010.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { outDir: '../app/static', emptyOutDir: true },
  server: { proxy: { '/api': 'http://localhost:8010' } },
})
