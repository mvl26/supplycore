<script setup>
import { vnNumbers, humanizeDoctypes, decodeEntities } from './i18n'
import { onMounted, computed } from 'vue'
import { useRoute } from 'vue-router'
import AppShell from './components/AppShell.vue'
import ToastContainer from './components/ToastContainer.vue'
import ConfirmDialog from './components/ConfirmDialog.vue'
import LinkPeekPanel from './components/LinkPeekPanel.vue'  // UX-LINKPEEK
import { useAuthStore } from './stores/auth'
import { useToastStore } from './stores/toast'
import { isNative } from './platform'

const route = useRoute()
const auth = useAuthStore()
// Blank layout: Login page and other chrome-free pages.
const isBlank = computed(() => route.meta?.layout === 'blank')
// Mobile bypass: mobile routes provide their own chrome (MobileShell / setup screens).
// isNative() is a static boolean set at page load — safe to use in computed.
const isMobile = computed(() => !!(route.meta?.mobile || isNative()))

// UX-R03: thông báo server trả kèm khi lưu thành công → toast (cảnh báo giữ 8 giây)
const toast = useToastStore()
const _srvToasts = new Set()
window.addEventListener('sc:server-messages', (e) => {
  // UX-V49-08: kết quả mới thay thông báo cũ của lần lưu trước (đối chiếu…), không chồng lên nhau
  for (const id of _srvToasts) toast.dismiss(id)
  _srvToasts.clear()
  for (const m of e.detail || []) {
    const text = vnNumbers(humanizeDoctypes(decodeEntities(String(m.message).replace(/<br\s*\/?>/gi, '\n').replace(/<[^>]+>/g, ''))))  // UX-R8-G2-05
    const lines = text.split('\n').map(s => s.trim()).filter(Boolean)
    const title = m.title && !['Message', 'Tin nhắn', 'Thông báo'].includes(m.title) ? humanizeDoctypes(decodeEntities(m.title)) : ''  // UX-R3-G2-13: tiêu đề mặc định msgprint (vi: "Tin nhắn") không hiện
    _srvToasts.add(toast.push(title || lines[0], ['orange', 'red', 'yellow'].includes(m.indicator) ? 'warning' : 'info',
      8000, title ? lines : (lines.length > 1 ? lines.slice(1) : null)))
  }
})

onMounted(async () => {
  // getSession() catches all network errors and returns 'Guest', so boot() never
  // throws on native pre-login. The mobile beforeEach guard then redirects the
  // unauthenticated native user to /m/setup.
  await auth.boot()
})
</script>

<template>
  <div class="sc-app">
    <template v-if="isBlank || isMobile">
      <router-view />
    </template>
    <template v-else>
      <AppShell>
        <router-view v-slot="{ Component, route }">
          <!-- Keyed wrapper: remounts per route → CSS enter animation replays.
               Avoids <Transition mode="out-in">, which deadlocks on multi-root pages. -->
          <div :key="route.path" class="sc-route-view">
            <component :is="Component" />
          </div>
        </router-view>
      </AppShell>
    </template>
    <ToastContainer />
    <ConfirmDialog />
    <LinkPeekPanel /><!-- UX-LINKPEEK: xem nhanh bản ghi liên kết -->
  </div>
</template>
