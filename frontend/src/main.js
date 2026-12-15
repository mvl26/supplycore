import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { clickOutside } from './directives/clickOutside'
// Font đóng gói kèm app (chạy được trong mạng nội bộ không có internet)
import '@fontsource/be-vietnam-pro/400.css'
import '@fontsource/be-vietnam-pro/500.css'
import '@fontsource/be-vietnam-pro/600.css'
import '@fontsource/be-vietnam-pro/700.css'
import '@fontsource/jetbrains-mono/400.css'
import '@fontsource/jetbrains-mono/500.css'
import './assets/main.css'
import './mobile/mobile.css'
import { registerPwa } from './pwa'
import { isNative } from './platform'
import { initNative } from './mobile/native'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.directive('click-outside', clickOutside)
app.mount('#app')
// PWA service worker chỉ cho web. Trên native (Capacitor) KHÔNG đăng ký SW:
// SW build theo base web /supplycore → precache URL sai (404) + can thiệp WebView.
if (!isNative()) registerPwa()
else initNative()   // StatusBar navy + ẩn splash + keyboard (no-op nếu lỗi plugin)
