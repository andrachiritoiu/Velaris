import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // P1 FastAPI backend. Override with VITE_API_TARGET=http://host:port npm run dev
  const apiTarget = env.VITE_API_TARGET || 'http://127.0.0.1:8000'

  return {
    plugins: [react()],
    server: {
      host: '0.0.0.0',
      port: 5173,
      proxy: {
        '/api': apiTarget,
        '/health': apiTarget,
      },
      // The demo topology fixture lives in the repo root (fixtures/), outside this app.
      fs: { allow: ['..'] },
    },
    preview: {
      proxy: {
        '/api': apiTarget,
        '/health': apiTarget,
      },
    },
  }
})
