import { fileURLToPath } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const target = loadEnv(mode, process.cwd(), '').VITE_API_TARGET || 'http://127.0.0.1:8000'
  const proxy = { '/api': target, '/health': target }
  const allowedFiles = [
    fileURLToPath(new URL('.', import.meta.url)),
    fileURLToPath(new URL('../fixtures/topology_p1_demo.json', import.meta.url)),
  ]

  return {
    plugins: [react()],
    server: { host: '127.0.0.1', port: 5173, proxy, fs: { allow: allowedFiles } },
    preview: { host: '127.0.0.1', proxy },
  }
})
