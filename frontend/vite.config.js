import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { VitePWA } from 'vite-plugin-pwa'
import path from 'path'
import fs from 'fs'

// Build vào supplycore/public/frontend/ để Frappe serve qua /assets/supplycore/frontend/
// Khi CAP_BUILD=1: build native bundle ra dist/ với base='./' (relative assets, Capacitor).
const isNativeBuild = !!process.env.CAP_BUILD

// Plugin: sinh dist/index.html cho Capacitor (cap sync yêu cầu file này làm entry).
// HTML được tạo INLINE ở đây vì entry point là src/main.js (không phải HTML entry) —
// không đọc file ngoài; index.native.html đã bị xoá để tránh nhầm lẫn.
function nativeIndexHtml() {
  return {
    name: 'native-index-html',
    apply: 'build',
    closeBundle() {
      const html = `<!DOCTYPE html>
<html lang="vi">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
    <title>SupplyCore</title>
    <link rel="stylesheet" href="./index.css" />
  </head>
  <body>
    <div id="app"></div>
    <script type="module" src="./index.js"><\/script>
  </body>
</html>`
      fs.writeFileSync(path.resolve(__dirname, 'dist/index.html'), html)
    },
  }
}

export default defineConfig({
  plugins: [
    vue(),
    ...(isNativeBuild ? [nativeIndexHtml()] : []),
    VitePWA({
      registerType: 'autoUpdate',
      injectRegister: null,          // tự đăng ký trong src/pwa.js (cần custom path + scope)
      filename: 'sw.js',
      manifestFilename: 'manifest.webmanifest',
      scope: '/supplycore',
      manifest: {
        name: 'SupplyCore — Cung ứng Bệnh viện',
        short_name: 'SupplyCore',
        start_url: '/supplycore',
        scope: '/supplycore',
        display: 'standalone',
        background_color: '#333e48',
        theme_color: '#333e48',
        lang: 'vi',
        icons: [
          { src: '/assets/supplycore/frontend/icons/icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/assets/supplycore/frontend/icons/icon-512.png', sizes: '512x512', type: 'image/png' },
          { src: '/assets/supplycore/frontend/icons/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        // SW phục vụ ở gốc /sw.js → importScripts("./workbox-*.js") sẽ phân giải về
        // /workbox-*.js (404). Gộp runtime vào sw.js để bỏ hẳn file rời + importScripts.
        inlineWorkboxRuntime: true,
        globPatterns: ['**/*.{js,css,png,svg,woff,woff2}'],
        // SW phục vụ ở gốc /sw.js nhưng asset ở /assets/supplycore/frontend/. Workbox
        // phân giải precache URL tương đối theo vị trí SW (/) → /index.js (404). Ép các
        // entry globbed (js/css/icon/chunk) thành tuyệt đối dưới base. Riêng
        // manifest.webmanifest do plugin thêm SAU transform nên không vào đây — nó được
        // phục vụ ở gốc /manifest.webmanifest qua page_renderer (supplycore/pwa.py).
        manifestTransforms: [
          async (entries) => ({
            manifest: entries.map((e) =>
              e.url.startsWith('/') || e.url.startsWith('http')
                ? e
                : { ...e, url: '/assets/supplycore/frontend/' + e.url }
            ),
          }),
        ],
        navigateFallback: null,        // build này không có index.html (input = src/main.js)
        runtimeCaching: [
          {
            urlPattern: ({ request, url }) => request.mode === 'navigate' && url.pathname.startsWith('/supplycore'),
            handler: 'NetworkFirst',
            options: { cacheName: 'sc-shell', networkTimeoutSeconds: 3 },
          },
          {
            urlPattern: ({ url }) => url.pathname.startsWith('/api') || url.pathname.startsWith('/method'),
            handler: 'NetworkOnly',
          },
        ],
      },
    }),
  ],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 8080,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/method': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/assets': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  build: isNativeBuild
    ? {
        // Native Capacitor build: relative base, emits dist/ for cap sync
        outDir: 'dist',
        emptyOutDir: true,
        rollupOptions: {
          input: 'src/main.js',
          output: {
            entryFileNames: 'index.js',
            chunkFileNames: 'chunks/[name]-[hash].js',
            assetFileNames: (info) => info.name === 'main.css' || info.name?.endsWith('.css')
              ? 'index.css'
              : 'assets/[name]-[hash][extname]',
            manualChunks: {
              'vue-vendor': ['vue', 'vue-router', 'pinia'],
              'chart': ['chart.js', 'vue-chartjs'],
            },
          },
        },
      }
    : {
        // Web build: Frappe serves from /assets/supplycore/frontend/
        outDir: '../supplycore/public/frontend',
        emptyOutDir: true,
        rollupOptions: {
          input: 'src/main.js',
          output: {
            entryFileNames: 'index.js',
            chunkFileNames: 'chunks/[name]-[hash].js',
            assetFileNames: (info) => info.name === 'main.css' || info.name?.endsWith('.css')
              ? 'index.css'
              : 'assets/[name]-[hash][extname]',
            // UX-V7-03: shell nạp entry là index.js?v=<build> nhưng chunk import "../index.js" (không query) → trình duyệt coi
            // là module khác, chạy main.js LẦN HAI khi mở trang lazy đầu tiên → router thứ hai ghi đè URL về trang cũ
            // ("bấm lần đầu không chuyển trang"). Đưa mọi mã dùng chung (trừ main.js) vào chunk có hash để không chunk
            // nào phải import entry.
            manualChunks(id) {
              if (/node_modules\/(vue|@vue|vue-router|pinia)\//.test(id)) return 'vue-vendor'
              if (/node_modules\/(chart\.js|vue-chartjs|@kurkle)\//.test(id)) return 'chart'
              if (id.includes('/frontend/src/') && !/\/src\/main\.js$/.test(id) && !/\/src\/(pages|mobile\/screens)\//.test(id)) return 'app-core'
            },
          },
        },
      },
  base: isNativeBuild ? './' : '/assets/supplycore/frontend/',
})
