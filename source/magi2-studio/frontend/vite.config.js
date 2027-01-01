import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    proxy: {
      "/comfy": { target: "http://127.0.0.1:16006", ws: true },
      "/api": { target: "http://127.0.0.1:16006", changeOrigin: false },
      "/ws": { target: "ws://127.0.0.1:16006", ws: true },
    },
  },
  build: { assetsInlineLimit: 0, sourcemap: false },
})
