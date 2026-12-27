import { defineConfig, searchForWorkspaceRoot } from 'vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'

const gameApiPort = process.env.DND_APP_PORT || '8001'
const gameApiTarget = process.env.DND_API_TARGET || `http://127.0.0.1:${gameApiPort}`

export default defineConfig({
  plugins: [react()],
  server: {
    fs: { allow: [searchForWorkspaceRoot(process.cwd()), fileURLToPath(new URL('../docs/design/artwork', import.meta.url))] },
    proxy: {
      '/api': {
        target: gameApiTarget,
        changeOrigin: true,
        ws: true,
      },
    },
  },
})
