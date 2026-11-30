import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

const apiProxy = { '/api': { target: process.env.TCP_LOCK_API_TARGET ?? 'http://127.0.0.1:18080', ws: true } }

export default defineConfig({
  server: { proxy: apiProxy },
  preview: { proxy: apiProxy },
  test: { include: ['tests/**/*.test.ts'] },
  plugins: [
    react(),
    VitePWA({
      manifest: {
        id: '/', start_url: '/', scope: '/', lang: 'vi',
        name: 'TCP Lock · Kiểm soát ra vào', short_name: 'TCP Lock',
        display: 'standalone', theme_color: '#102f61', background_color: '#f3f6fc',
        icons: [
          { src: '/icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/icon-512.png', sizes: '512x512', type: 'image/png' },
          { src: '/icon-maskable.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,png,woff2}'],
        navigateFallbackDenylist: [/^\/api(?:\/|$)/, /^\/ws(?:\/|$)/],
        clientsClaim: true,
        cleanupOutdatedCaches: true,
      },
    }),
  ],
})
