import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'node:path'

/**
 * Proxy resolution order for /api and /media:
 *   1. VITE_PROXY_TARGET                (explicit override)
 *   2. origin of VITE_API_BASE_URL      (e.g. http://localhost:8000/api -> http://localhost:8000)
 *   3. http://backend:8000              (docker compose service name)
 */
function resolveProxyTarget(env: Record<string, string>): string {
  if (env.VITE_PROXY_TARGET) return env.VITE_PROXY_TARGET
  if (env.VITE_API_BASE_URL && /^https?:\/\//.test(env.VITE_API_BASE_URL)) {
    try {
      return new URL(env.VITE_API_BASE_URL).origin
    } catch {
      /* fall through */
    }
  }
  return 'http://backend:8000'
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const target = resolveProxyTarget(env)

  const proxy = {
    '/api': { target, changeOrigin: true },
    '/media': { target, changeOrigin: true },
  }

  return {
    plugins: [react()],
    resolve: {
      alias: { '@': path.resolve(__dirname, 'src') },
    },
    server: {
      host: '0.0.0.0',
      port: 5173,
      proxy,
      watch: { usePolling: env.CHOKIDAR_USEPOLLING === 'true' },
    },
    preview: { host: '0.0.0.0', port: 4173, proxy },
  }
})
