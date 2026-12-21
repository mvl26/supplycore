<script setup>
// Khung trang theo bản demo Medcons: thanh trên slate (logo, tìm kiếm, cảnh báo, avatar)
// + sidebar trắng 11 phân hệ nghiệp vụ (workspaces.js). Mục nào người dùng không có quyền thì ẩn.
import { useApprovalStore } from '../stores/approval'
import { computed, ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { DT } from '../modules'
import { WORKSPACES, ADMIN_LINKS, workspaceForRoute, canSee, canSeeWorkspace } from '../workspaces'
import { useAuthStore } from '../stores/auth'
import { useAccessStore } from '../stores/access'
import { call, count } from '../api'
import Icon from './Icon.vue'
import Modal from './Modal.vue'
import OfflineBanner from './OfflineBanner.vue'
import ImpersonateBar from './ImpersonateBar.vue'
import AssistantPanel from './AssistantPanel.vue'
import { APP_VERSION, BUILD_DATE, RELEASE_NOTES } from '../version'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const access = useAccessStore()

const sidebarOpen = ref(false)
const userMenuOpen = ref(false)
const showVersionModal = ref(false)

// ---------- Theme (sáng / tối) ----------
const dark = ref(document.documentElement.classList.contains('dark'))
function toggleTheme() {
  dark.value = !dark.value
  document.documentElement.classList.toggle('dark', dark.value)
  localStorage.setItem('sc-theme', dark.value ? 'dark' : 'light')
}

// ---------- Điều hướng ----------
const itemVisible = (it) => canSee(access, it)
const workspaces = computed(() => WORKSPACES.filter(w => canSeeWorkspace(access, w)))
const adminLinks = computed(() => ADMIN_LINKS.filter(itemVisible))
const currentWs = computed(() => workspaceForRoute(route))

const isHome = computed(() => route.path === '/' || route.path === '/dashboard')
function wsActive(w) { return currentWs.value?.id === w.id }

// ---------- F03: Chờ tôi duyệt ----------
const approvals = useApprovalStore()

// ---------- Cảnh báo đang mở (chuông) ----------
const openAlerts = ref(0)
async function loadAlertCount() {
  if (!access.canDoctype('SC Alert')) return
  try { openAlerts.value = await count('SC Alert', { resolved: 0 }) } catch { /* bỏ qua */ }
}
let alertTimer = null
onMounted(() => {
  loadAlertCount(); approvals.refresh()
  alertTimer = setInterval(() => { loadAlertCount(); approvals.refresh() }, 120000)
})
onBeforeUnmount(() => clearInterval(alertTimer))
watch(() => access.loaded, (v) => v && loadAlertCount())

// ---------- Tìm kiếm chung ----------
const q = ref('')
const results = ref([])
const searchOpen = ref(false)
const searching = ref(false)
let searchTimer = null
watch(q, (v) => {
  clearTimeout(searchTimer)
  if ((v || '').trim().length < 2) { results.value = []; return }
  searchTimer = setTimeout(async () => {
    searching.value = true
    try { results.value = await call('supplycore.api.frontend.global_search', { q: v }) || [] }
    catch { results.value = [] }
    finally { searching.value = false }
  }, 250)
})
// Phân hệ / danh sách khớp tên — tìm ngay, không cần server
const navMatches = computed(() => {
  const t = (q.value || '').trim().toLowerCase()
  if (t.length < 2) return []
  const out = []
  for (const w of workspaces.value) {
    if (w.title.toLowerCase().includes(t)) out.push({ to: `/ws/${w.id}`, label: w.title, sub: 'Phân hệ' })
    for (const it of w.items.filter(i => i.dt && itemVisible(i))) {
      const label = it.label || DT[it.dt]?.label || it.dt
      if (label.toLowerCase().includes(t)) out.push({ to: `/list/${encodeURIComponent(it.dt)}`, label, sub: w.title })
    }
  }
  return out.slice(0, 5)
})
function openResult(r) {
  searchOpen.value = false; q.value = ''
  router.push(r.to || `/doc/${encodeURIComponent(r.doctype)}/${encodeURIComponent(r.name)}`)
}
function onSearchEnter() {
  const first = navMatches.value[0] || results.value[0]
  if (first) openResult(first)
}
const dtLabel = (dt) => DT[dt]?.label || dt

// ---------- Người dùng ----------
const initials = computed(() => {
  const n = auth.user.full_name || auth.user.name || 'G'
  // UX-V76-08: chỉ lấy chữ cái / số — bỏ dấu ngoặc, ký hiệu ("Test Quản lý 2 (UX)" → "Q2")
  // UX-V77-01: bỏ hẳn phần trong ngoặc ("Test Quản lý 2 (UX)" → "Q2", "Test Người lập (UX)" → "NL")
  const words = n.replace(/\([^)]*\)/g, ' ').replace(/[^\p{L}\p{N}\s]/gu, ' ').trim().split(/\s+/).filter(Boolean)
  return (words.slice(-2).map(w => w[0]).join('') || 'G').toUpperCase().slice(0, 2)
})
async function logout() {
  await auth.doLogout()
  router.replace('/login')
}
watch(() => route.fullPath, () => { sidebarOpen.value = false })
</script>

<template>
  <div class="min-h-screen sc-app-bg">
    <OfflineBanner />

    <!-- ============ Thanh trên ============ -->
    <ImpersonateBar />
    <header class="sc-topbar">
      <button class="sc-tb-btn sc-menu-btn" aria-label="Mở menu" @click="sidebarOpen = !sidebarOpen">
        <Icon name="menu" :size="20" />
      </button>

      <router-link to="/dashboard" class="sc-brand" aria-label="SupplyCore by Medcons — Tổng quan">
        <svg viewBox="429.88 111.59 140.25 51.59" aria-hidden="true" class="sc-brand-mark">
          <path d="M 566.734375 135.996094 L 565.863281 136.859375 C 563.210938 139.480469 558.929688 139.457031 556.304688 136.804688 L 536.003906 116.269531 C 533.378906 113.617188 529.097656 113.589844 526.445312 116.21875 L 510.953125 131.535156 L 505.410156 137.015625 C 502.753906 139.640625 498.476562 139.613281 495.851562 136.960938 L 475.617188 116.492188 C 472.992188 113.839844 468.710938 113.816406 466.058594 116.441406 L 431.875 150.234375 L 433.265625 151.640625 L 447.148438 137.914062 C 449.804688 135.289062 454.085938 135.3125 456.710938 137.96875 L 477.007812 158.503906 C 479.632812 161.15625 483.914062 161.179688 486.566406 158.554688 L 502.058594 143.238281 L 501.996094 143.171875 L 507.539062 137.691406 C 510.191406 135.066406 514.472656 135.09375 517.097656 137.746094 L 537.398438 158.28125 C 540.023438 160.933594 544.300781 160.957031 546.957031 158.332031 L 568.125 137.402344 Z M 566.734375 135.996094 " fill="#34D9C3"/>
        </svg>
        <span>SupplyCore</span>
        <small>by Medcons</small>
      </router-link>

      <!-- Tìm kiếm -->
      <div class="sc-search" v-click-outside="() => searchOpen = false">
        <Icon name="search" :size="16" class="sc-search-ico" />
        <input v-model="q" placeholder="Tìm chứng từ, vật tư, nhà cung cấp…" autocomplete="off"
          aria-label="Tìm kiếm" @focus="searchOpen = true" @keydown.enter.prevent="onSearchEnter"
          @keydown.esc="searchOpen = false" />
        <div v-if="searchOpen && q.trim().length >= 2" class="sc-search-res">
          <a v-for="m in navMatches" :key="m.to" href="#" @click.prevent="openResult(m)">
            {{ m.label }} <small>{{ m.sub }}</small>
          </a>
          <a v-for="r in results" :key="r.doctype + r.name" href="#" @click.prevent="openResult(r)">
            <span class="font-mono text-[12.5px]">{{ r.name }}</span>
            <span v-if="r.label"> · {{ r.label }}</span>
            <small>{{ dtLabel(r.doctype) }}</small>
          </a>
          <div v-if="!searching && !navMatches.length && !results.length" class="sc-search-empty">
            Không tìm thấy “{{ q }}”
          </div>
          <div v-if="searching" class="sc-search-empty">Đang tìm…</div>
        </div>
      </div>

      <button class="sc-tb-btn" :aria-label="dark ? 'Chuyển giao diện sáng' : 'Chuyển giao diện tối'"
        :title="dark ? 'Giao diện sáng' : 'Giao diện tối'" @click="toggleTheme">
        <Icon :name="dark ? 'sun' : 'moon'" :size="19" />
      </button>

      <router-link v-if="access.canFeature('alerts')" to="/alerts" class="sc-tb-btn" aria-label="Cảnh báo" title="Cảnh báo">
        <Icon name="bell" :size="19" />
        <b v-if="openAlerts" class="sc-tb-count">{{ openAlerts > 99 ? '99+' : openAlerts }}</b>
      </router-link>

      <!-- Avatar + menu người dùng -->
      <div class="relative" v-click-outside="() => userMenuOpen = false">
        <button class="sc-ava" :title="auth.user.full_name || auth.user.name" @click.stop="userMenuOpen = !userMenuOpen">
          {{ initials }}
        </button>
        <Transition name="sc-pop">
          <div v-if="userMenuOpen" class="sc-user-menu">
            <div class="px-3.5 py-2.5 border-b border-sc-border">
              <div class="text-[13px] font-semibold text-sc-text truncate">{{ auth.user.full_name || auth.user.name }}</div>
              <div class="text-[11.5px] text-sc-text-muted truncate">{{ auth.user.email || auth.user.name }}</div>
              <div class="text-[11.5px] text-sc-text-muted mt-0.5">{{ auth.primaryRole }}</div>
            </div>
            <button class="sc-um-item" @click="userMenuOpen = false; showVersionModal = true">
              <Icon name="info" :size="16" /> Phiên bản v{{ APP_VERSION }}
            </button>
            <button class="sc-um-item text-sc-danger" @click="userMenuOpen = false; logout()">
              <Icon name="log-out" :size="16" /> Đăng xuất
            </button>
          </div>
        </Transition>
      </div>
    </header>

    <div class="sc-wrap">
      <!-- nền mờ khi mở menu trên mobile -->
      <div v-if="sidebarOpen" class="sc-backdrop" @click="sidebarOpen = false" />

      <!-- ============ Sidebar ============ -->
      <nav class="sc-side" :class="{ on: sidebarOpen }" aria-label="Điều hướng chính">
        <router-link to="/dashboard" :class="{ on: isHome }">
          <Icon name="home" :size="18" /> Tổng quan
        </router-link>
        <router-link v-if="access.canFeature('alerts')" to="/alerts" :class="{ on: route.path === '/alerts' }">
          <Icon name="bell" :size="18" /> Cảnh báo
          <span v-if="openAlerts" class="cnt">{{ openAlerts }}</span>
        </router-link>
        <router-link to="/approvals" :class="{ on: route.path === '/approvals' }">
          <Icon name="approve" :size="18" /> Chờ tôi duyệt
          <span v-if="approvals.count" class="cnt" :class="{ ok: !approvals.overdue }"
            :title="approvals.overdue ? `${approvals.overdue} quá hạn` : ''">{{ approvals.count }}</span>
        </router-link>

        <h6>PHÂN HỆ</h6>
        <router-link v-for="w in workspaces" :key="w.id" :to="`/ws/${w.id}`" :class="{ on: wsActive(w) }">
          <Icon :name="w.icon" :size="18" /> {{ w.title }}
        </router-link>

        <template v-if="adminLinks.length">
          <h6>QUẢN TRỊ</h6>
          <router-link v-for="a in adminLinks" :key="a.to" :to="a.to" :class="{ on: route.path === a.to }">
            <Icon :name="a.icon" :size="18" /> {{ a.label }}
          </router-link>
        </template>

        <button class="sc-side-ver" @click="showVersionModal = true">
          <span class="h-1.5 w-1.5 rounded-full bg-sc-success" /> v{{ APP_VERSION }}
        </button>
      </nav>

      <!-- ============ Nội dung ============ -->
      <main class="sc-main">
        <!-- F02-E1: thủ kho chưa được phân kho -->
        <div v-if="access.scope?.missing_warehouse" class="sc-e1" role="alert">
          <Icon name="alert-triangle" :size="18" />
          <span><b>Chưa được phân kho, liên hệ quản trị.</b> Danh sách và số liệu kho sẽ trống cho tới khi được gán kho.</span>
        </div>
        <slot />
      </main>
    </div>

    <!-- Phiên bản / changelog -->
    <Modal :open="showVersionModal" title="Phiên bản & Changelog" @close="showVersionModal = false" size="lg">
      <div class="space-y-1 text-sm mb-4 pb-3 border-b border-sc-border">
        <div><span class="text-sc-text-muted">Phiên bản:</span> <strong>v{{ APP_VERSION }}</strong></div>
        <div><span class="text-sc-text-muted">Ngày build:</span> {{ BUILD_DATE }}</div>
        <div><span class="text-sc-text-muted">Vai trò:</span> {{ auth.primaryRole }}</div>
      </div>
      <div class="space-y-5 max-h-[60vh] overflow-y-auto">
        <div v-for="r in RELEASE_NOTES" :key="r.version">
          <div class="flex items-baseline gap-2 mb-2">
            <h3 class="font-semibold text-sc-text">v{{ r.version }}</h3>
            <span class="text-xs text-sc-text-muted">{{ r.date }} — {{ r.title }}</span>
          </div>
          <ul class="space-y-1.5 text-sm pl-1">
            <li v-for="(i, k) in r.items" :key="k" class="flex items-start gap-2">
              <span class="sc-pill flex-shrink-0">{{ i.type.toUpperCase() }}</span>
              <span>{{ i.text }}</span>
            </li>
          </ul>
        </div>
      </div>
    </Modal>
    <AssistantPanel />
  </div>
</template>

<style scoped>
/* ---- Thanh trên (luôn slate) ---- */
.sc-topbar {
  position: sticky; top: 0; z-index: 30; height: 52px;
  background: rgb(var(--c-topbar)); color: #fff;
  display: flex; align-items: center; gap: 12px; padding: 0 16px;
}
.sc-brand { display: flex; align-items: center; gap: 10px; color: #fff; font-weight: 700; font-size: 16px; white-space: nowrap; }
.sc-brand small { font-weight: 500; color: #c9d3da; font-size: 12px; }
.sc-brand-mark { width: 40px; height: 15px; flex: none; }
.sc-search { flex: 1; max-width: 460px; margin-inline: auto; position: relative; }
.sc-search input {
  width: 100%; height: 34px; border-radius: 8px; border: 1px solid #55626d;
  background: #2a343d; color: #fff; padding: 0 12px 0 34px; font-size: 14px;
}
.sc-search input::placeholder { color: #b8c3cb; }
.sc-search input:focus-visible { outline: 2px solid rgb(var(--c-mint)); outline-offset: 1px; }
.sc-search-ico { position: absolute; left: 10px; top: 9px; color: #b8c3cb; }
.sc-search-res {
  position: absolute; top: 40px; left: 0; right: 0; max-height: 60vh; overflow: auto;
  background: rgb(var(--c-surface)); color: rgb(var(--c-text));
  border: 1px solid rgb(var(--c-border)); border-radius: 8px;
  box-shadow: 0 8px 28px rgba(20, 30, 40, .18);
}
.sc-search-res a { display: block; padding: 8px 12px; border-bottom: 1px solid rgb(var(--c-border)); color: rgb(var(--c-text)); }
.sc-search-res a:hover, .sc-search-res a:focus { background: rgb(var(--c-royal-50)); }
.sc-search-res small { display: block; color: rgb(var(--c-text-muted)); font-size: 12px; }
.sc-search-empty { padding: 10px 12px; font-size: 13px; color: rgb(var(--c-text-muted)); }
.sc-tb-btn {
  background: none; border: 0; color: #fff; width: 40px; height: 40px; border-radius: 8px;
  display: grid; place-items: center; position: relative; flex: none;
}
.sc-tb-btn:hover { background: #2a343d; }
.sc-tb-btn:focus-visible, .sc-ava:focus-visible { outline: 2px solid rgb(var(--c-mint)); outline-offset: 2px; }
.sc-tb-count {
  position: absolute; top: 4px; right: 2px; background: rgb(var(--c-mint)); color: #333e48;
  font-size: 10px; border-radius: 10px; padding: 0 5px; line-height: 16px;
}
.sc-ava {
  width: 32px; height: 32px; border-radius: 50%; background: rgb(var(--c-mint)); color: #333e48;
  display: grid; place-items: center; font-weight: 700; font-size: 13px; border: 0; flex: none;
}
.sc-user-menu {
  position: absolute; right: 0; top: calc(100% + 8px); width: 240px; z-index: 40;
  background: rgb(var(--c-surface)); color: rgb(var(--c-text));
  border: 1px solid rgb(var(--c-border)); border-radius: 12px; padding: 6px 0;
  box-shadow: 0 8px 28px rgba(20, 30, 40, .18); transform-origin: top right;
}
.sc-um-item { display: flex; align-items: center; gap: 10px; width: 100%; text-align: left; padding: 9px 14px; font-size: 13px; font-weight: 500; background: none; border: 0; }
.sc-um-item:hover { background: rgb(var(--c-bg-soft)); }

/* ---- Bố cục ---- */
.sc-wrap { display: grid; grid-template-columns: 236px minmax(0, 1fr); min-height: calc(100vh - 52px); }
.sc-side {
  border-right: 1px solid rgb(var(--c-border)); background: rgb(var(--c-surface));
  padding: 12px 8px 24px; position: sticky; top: 52px; height: calc(100vh - 52px); overflow: auto;
  display: flex; flex-direction: column;
}
.sc-side h6 { margin: 14px 10px 6px; font-size: 11px; color: rgb(var(--c-text-muted)); font-weight: 600; letter-spacing: .4px; }
.sc-side a { display: flex; align-items: center; gap: 10px; padding: 7px 10px; border-radius: 8px; color: rgb(var(--c-text)); font-size: 14px; }
.sc-side a:hover { background: rgb(var(--c-bg)); }
.sc-side a.on { background: rgb(var(--c-royal-50)); font-weight: 600; }
.sc-side a :deep(.sc-icon) { color: rgb(var(--c-text-muted)); }
.sc-side a.on :deep(.sc-icon) { color: rgb(var(--c-royal)); }
html.dark .sc-side a.on :deep(.sc-icon) { color: rgb(var(--c-royal-light)); }
.sc-side a:focus-visible { outline: 2px solid rgb(var(--c-royal)); outline-offset: 1px; }
.sc-side .cnt { margin-left: auto; font-size: 11px; background: rgb(var(--c-danger) / .12); color: rgb(var(--c-danger)); border-radius: 10px; padding: 0 7px; font-weight: 600; }
.sc-side .cnt.ok { background: rgb(var(--c-royal) / .12); color: rgb(var(--c-royal)); }
.sc-side-ver { margin-top: auto; display: flex; align-items: center; gap: 6px; padding: 12px 10px 0; font-size: 11px; color: rgb(var(--c-text-muted)); background: none; border: 0; }
.sc-e1 { display: flex; gap: 10px; align-items: center; padding: 12px 16px; margin-bottom: 16px; border-radius: 10px; background: rgb(var(--c-warning) / .12); color: rgb(var(--c-warning)); font-size: 14px; }
.sc-main { padding: 20px 24px 64px; max-width: 1400px; width: 100%; min-width: 0; }

/* nút menu + nền mờ chỉ dùng dưới 900px */
.sc-menu-btn { display: none; }
.sc-backdrop { display: none; }
@media (max-width: 900px) {
  .sc-menu-btn { display: grid; }
  .sc-backdrop { display: block; position: fixed; inset: 52px 0 0 0; z-index: 20; background: rgba(0,0,0,.3); }
  .sc-wrap { grid-template-columns: minmax(0, 1fr); }
  .sc-side {
    position: fixed; left: 0; top: 52px; bottom: 0; width: 260px; z-index: 25; height: auto;
    transform: translateX(-100%); transition: transform .2s; box-shadow: 0 8px 28px rgba(20, 30, 40, .18);
  }
  .sc-side.on { transform: none; }
  .sc-main { padding: 16px 12px 64px; }
  .sc-brand small { display: none; }
}
@media (max-width: 600px) { .sc-search { display: none; } }

.sc-pop-enter-active { transition: opacity .16s ease, transform .16s cubic-bezier(0.22, 1, 0.36, 1); }
.sc-pop-leave-active { transition: opacity .1s ease, transform .1s ease; }
.sc-pop-enter-from, .sc-pop-leave-to { opacity: 0; transform: translateY(-6px) scale(0.97); }
</style>
