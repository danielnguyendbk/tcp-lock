import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

import { readFileSync } from 'node:fs'

const cert = process.env.TCP_LOCK_WEB_CERT
const key = process.env.TCP_LOCK_WEB_KEY
if (Boolean(cert) !== Boolean(key)) throw new Error('Set both TCP_LOCK_WEB_CERT and TCP_LOCK_WEB_KEY.')
const https = cert && key ? { cert: readFileSync(cert), key: readFileSync(key) } : undefined
const apiProxy = { '/api': { target: process.env.TCP_LOCK_API_TARGET ?? 'http://127.0.0.1:18080', ws: true, headers: { 'X-Forwarded-Proto': https ? 'https' : 'http' } } }

export default defineConfig({
  server: { proxy: apiProxy, https },
  preview: { proxy: apiProxy, https },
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
