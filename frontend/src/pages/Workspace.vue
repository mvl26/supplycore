<script setup>
// Trang phân hệ (giao diện Medcons): luồng nghiệp vụ, danh sách chứng từ (kèm số lượng),
// màn hình chức năng, chứng từ gần đây. Chỉ hiện những gì người dùng có quyền.
import { ref, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { DT, statusLabel, STATUS_BADGE } from '../modules'
import { WORKSPACE_BY_ID, canSee } from '../workspaces'
import { useAccessStore } from '../stores/access'
import { count, getList } from '../api'
import { fmtCell, fmtDateTime } from '../utils'
import Icon from '../components/Icon.vue'

const route = useRoute()
const router = useRouter()
const access = useAccessStore()

const ws = computed(() => WORKSPACE_BY_ID[route.params.ws])
const visible = (it) => canSee(access, it)
const lists = computed(() => (ws.value?.items || []).filter(visible).map(it => ({
  ...it, label: it.label || DT[it.dt]?.label || it.dt, icon: DT[it.dt]?.icon || 'file-text',
})))
const listGroups = computed(() => {
  const daily = lists.value.filter(l => !l.ref), ref = lists.value.filter(l => l.ref)
  if (!ref.length) return daily.length ? [{ title: 'Chứng từ & danh mục', items: daily }] : []
  return [{ title: 'Việc hằng ngày', items: daily }, { title: 'Danh mục, cấu hình, sổ tra cứu', items: ref }].filter(g => g.items.length)
})
const primary = computed(() => {
  const dt = ws.value?.create === undefined ? lists.value[0]?.dt : ws.value.create
  if (!dt || !access.canDoctype(dt, 'create')) return null
  return { dt, label: DT[dt]?.label || dt }
})
const tools = computed(() => (ws.value?.tools || []).filter(visible))

const counts = ref({})
const recent = ref([])
const recentDt = ref(null)
const loading = ref(false)

async function load() {
  counts.value = {}
  recent.value = []
  if (!ws.value) return
  const uniq = [...new Set(lists.value.map(l => l.dt))]
  await Promise.all(uniq.map(async dt => {
    try { counts.value[dt] = await count(dt) } catch { counts.value[dt] = null }
  }))
  // Chứng từ gần đây: doctype đầu tiên có dữ liệu
  recentDt.value = uniq.find(dt => counts.value[dt]) || null
  if (!recentDt.value) return
  loading.value = true
  try {
    const meta = DT[recentDt.value] || {}
    const fields = (meta.listFields || ['name', 'modified']).filter(f => typeof f === 'string')
    recent.value = await getList(recentDt.value, { fields: [...new Set(['name', 'modified', ...fields])], order_by: 'modified desc', limit: 8 })
  } catch { recent.value = [] }
  finally { loading.value = false }
}
watch(() => [route.params.ws, access.loaded], load, { immediate: true })

const recentCols = computed(() => {
  const all = (DT[recentDt.value]?.listColumns || []).filter(c => c.key !== 'name')
  // UX-P08: ưu tiên cột Trạng thái (không lấy cột badge đầu tiên, vd "3-way")
  const status = all.find(c => c.key === 'status') || all.find(c => c.type === 'badge')
  const cols = all.filter(c => c !== status).slice(0, status ? 3 : 4)
  return status ? [...cols, status] : cols
})
const pillClass = (s) => {
  const b = STATUS_BADGE[s] || ''
  if (/success/.test(b)) return 'sc-pill g'
  if (/critical|danger/.test(b)) return 'sc-pill r'
  if (/warning/.test(b)) return 'sc-pill o'
  if (/info/.test(b)) return 'sc-pill b'
  return 'sc-pill'
}
const fmt = (v, c = {}) => (c.translate && v ? statusLabel(v, c.key) : fmtCell(v, c)) || '—'
const canCreate = (dt) => !DT[dt]?.readonly && access.canDoctype(dt, 'create')  // V-04
const openList = (dt) => router.push(`/list/${encodeURIComponent(dt)}`)
const openNew = (dt) => router.push(`/doc/${encodeURIComponent(dt)}/new`)
const openDoc = (name) => router.push(`/doc/${encodeURIComponent(recentDt.value)}/${encodeURIComponent(name)}`)
</script>

<template>
  <div v-if="!ws" class="sc-card p-8 text-center text-sc-text-muted">Không tìm thấy phân hệ.</div>
  <div v-else class="space-y-5">
    <nav class="sc-crumb" aria-label="Đường dẫn">
      <router-link to="/dashboard">Tổng quan</router-link> › <span>{{ ws.title }}</span>
    </nav>

    <div class="flex flex-wrap items-start gap-3">
      <div class="min-w-0 flex-1">
        <h1 class="text-[22px] font-bold text-sc-text flex items-center gap-2.5">
          <span class="sc-ws-ico"><Icon :name="ws.icon" :size="20" /></span>{{ ws.title }}
        </h1>
        <p class="text-sc-text-muted text-[14px] mt-1">{{ ws.desc }}</p>
      </div>
      <button v-if="primary" class="sc-btn-primary" @click="openNew(primary.dt)">
        <Icon name="plus" :size="16" /> Tạo {{ primary.label.toLowerCase() }}
      </button>
    </div>

    <!-- Luồng nghiệp vụ -->
    <section v-if="ws.flow?.length" class="sc-card p-4">
      <h2 class="sc-h2">Luồng nghiệp vụ</h2>
      <ol class="sc-steps">
        <li v-for="(f, i) in ws.flow" :key="i"><b>{{ i + 1 }}</b><span>{{ f }}</span></li>
      </ol>
    </section>

    <!-- Danh sách chứng từ — U-12: tách việc hằng ngày và danh mục, cấu hình, sổ tra cứu -->
    <section v-for="g in listGroups" :key="g.title">
      <h2 class="sc-h2">{{ g.title }}</h2>
      <div class="sc-ws-grid">
        <div v-for="l in g.items" :key="l.dt + l.label" class="sc-ws-tile" role="link" tabindex="0"
          @click="openList(l.dt)" @keydown.enter="openList(l.dt)">
          <span class="sc-ws-ico"><Icon :name="l.icon" :size="18" /></span>
          <div class="min-w-0 flex-1">
            <div class="font-semibold text-[14px] truncate">{{ l.label }}</div>
          </div>
          <span class="sc-ws-count">{{ counts[l.dt] ?? '…' }}</span>
          <button v-if="canCreate(l.dt)" class="sc-icon-btn" :title="`Tạo ${l.label}`" :aria-label="`Tạo ${l.label}`"
            @click.stop="openNew(l.dt)"><Icon name="plus" :size="16" /></button>
        </div>
      </div>
    </section>

    <!-- Màn hình chức năng -->
    <section v-if="tools.length">
      <h2 class="sc-h2">Màn hình chức năng</h2>
      <div class="flex flex-wrap gap-2">
        <router-link v-for="t in tools" :key="t.to" :to="t.to" class="sc-chip">
          <Icon :name="t.icon" :size="16" /> {{ t.label }}
        </router-link>
      </div>
    </section>

    <!-- Gần đây -->
    <section v-if="recentDt" class="sc-card overflow-hidden">
      <div class="flex items-center px-4 pt-4 pb-2">
        <h2 class="sc-h2 !mb-0 flex-1">Gần đây · {{ DT[recentDt]?.label || recentDt }}</h2>
        <button class="sc-btn-ghost text-[13px]" @click="openList(recentDt)">Xem tất cả <Icon name="arrow-right" :size="14" /></button>
      </div>
      <div class="overflow-x-auto">
        <table class="sc-table">
          <thead><tr><th>Mã</th><th v-for="c in recentCols" :key="c.key">{{ c.label }}</th><th>Cập nhật</th></tr></thead>
          <tbody>
            <tr v-if="loading"><td :colspan="recentCols.length + 2"><div class="sc-skeleton h-4 w-1/2" /></td></tr>
            <tr v-for="r in recent" :key="r.name" class="cursor-pointer" @click="openDoc(r.name)">
              <td class="font-mono text-[12.5px]">{{ r.name }}</td>
              <td v-for="c in recentCols" :key="c.key" :class="{ 'text-right tabular-nums': c.align === 'right', 'font-mono text-[12.5px]': c.mono }">
                <span v-if="c.type === 'badge'" :class="pillClass(r[c.key])">{{ statusLabel(r[c.key], c.key) }}</span>
                <template v-else>{{ fmt(r[c.key], c) }}</template>
              </td>
              <td class="text-sc-text-muted text-[12.5px] whitespace-nowrap">{{ fmtDateTime(r.modified) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.sc-crumb { font-size: 13px; color: rgb(var(--c-text-muted)); }
.sc-crumb a { color: rgb(var(--c-royal)); }
.sc-crumb a:hover { text-decoration: underline; }
.sc-ws-ico { width: 36px; height: 36px; border-radius: 10px; display: grid; place-items: center; background: rgb(var(--c-royal-50)); color: rgb(var(--c-royal)); flex: none; }
html.dark .sc-ws-ico { color: rgb(var(--c-royal-light)); }
.sc-ws-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; }
.sc-ws-tile { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-radius: 12px; border: 1px solid rgb(var(--c-border)); background: rgb(var(--c-surface)); cursor: pointer; transition: border-color .15s, box-shadow .15s; }
.sc-ws-tile:hover { border-color: rgb(var(--c-royal) / .5); box-shadow: 0 2px 10px rgba(20, 30, 40, .06); }
.sc-ws-tile:focus-visible { outline: 2px solid rgb(var(--c-royal)); outline-offset: 2px; }
.sc-ws-count { font-weight: 700; font-size: 16px; font-variant-numeric: tabular-nums; color: rgb(var(--c-text)); }
</style>
