<script setup>
// UX-LINKPEEK: panel nhỏ trượt từ bên phải — tóm tắt bản ghi được bấm (vật tư, NCC, lô, chứng từ…).
// Một instance trong App.vue. Đóng: nút X / Esc / bấm ra ngoài / chuyển trang. Mobile: chiếm toàn màn hình.
import { computed, onMounted, onBeforeUnmount, watch, ref, nextTick } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import Icon from './Icon.vue'
import PeekLink from './PeekLink.vue'
import { peekState, closePeek, docRoute } from '../linkPeek'
import { doctypeLabel, fieldLabel } from '../i18n'
import { statusLabel, STATUS_BADGE } from '../modules'

const router = useRouter()
const route = useRoute()
const panel = ref(null)
const d = computed(() => peekState.data)
const title = computed(() => d.value?.title || peekState.name)
// UX-R13-G3-03: bảng nhãn Vue không có giá trị → dùng nhãn tiếng Việt máy chủ trả về (status_display / display)
const viSel = (value, field, fallback) => {
  const t = statusLabel(value, field)
  return (t && t !== value) ? t : (fallback || t)
}
// UX-R13-G2-04: loại chứng từ chưa có trong bảng nhãn Vue → nhãn tiếng Việt máy chủ trả về
const dtLabel = computed(() => {
  const dt = peekState.doctype || ''
  const l = doctypeLabel(dt)
  return (l === dt.replace(/^SC /, '') && d.value?.doctype_label) ? d.value.doctype_label : l
})
const statusText = computed(() => d.value?.status ? viSel(d.value.status, d.value.status_field, d.value.status_display) : '')
const statusCls = computed(() => {
  const s = d.value?.status
  if (!s) return 'sc-badge-neutral'
  if (STATUS_BADGE[s]) return STATUS_BADGE[s]
  if (/hủy|không đạt|từ chối|thu hồi|khóa|ngừng|hết hạn|cấm/i.test(statusText.value)) return 'sc-badge-critical'
  if (/chờ|đang|nháp|biệt trữ/i.test(statusText.value)) return 'sc-badge-warning'
  if (/đã duyệt|đạt|khả dụng|hoàn|còn hiệu lực|đã ghi/i.test(statusText.value)) return 'sc-badge-success'
  return 'sc-badge-info'
})
const docstatusText = computed(() => d.value?.docstatus == null ? '' : ['Nháp', 'Đã ghi sổ', 'Đã hủy'][d.value.docstatus] || '')
const href = computed(() => peekState.doctype && peekState.name ? router.resolve(docRoute(peekState.doctype, peekState.name)).href : '#')

// Nhãn tiếng Anh còn sót trong meta → nhãn của giao diện; giá trị lựa chọn → nhãn tiếng Việt
const labelOf = (f) => (/^[A-Za-z][A-Za-z ()/]*$/.test(f.label || '') && fieldLabel(f.field) !== f.field.replace(/_/g, ' ')) ? fieldLabel(f.field) : f.label
const displayOf = (f) => f.type === 'Select' ? viSel(f.value, f.field, f.display) : f.display

function goDetail() {
  const to = docRoute(peekState.doctype, peekState.name)
  closePeek()
  router.push(to)
}

function onKey(e) { if (e.key === 'Escape' && peekState.open) { e.stopPropagation(); closePeek() } }
function onDown(e) {
  if (!peekState.open || !panel.value) return
  if (panel.value.contains(e.target)) return
  if (e.target?.closest?.('[data-sc-peek]')) return  // bấm link khác → đổi nội dung, không đóng rồi mở lại
  closePeek()
}
onMounted(() => {
  document.addEventListener('keydown', onKey, true)
  document.addEventListener('mousedown', onDown, true)
  document.addEventListener('touchstart', onDown, { capture: true, passive: true })
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKey, true)
  document.removeEventListener('mousedown', onDown, true)
  document.removeEventListener('touchstart', onDown, { capture: true })
})
watch(() => route.fullPath, () => { if (peekState.open) closePeek() })
watch(() => peekState.open, (o) => { if (o) nextTick(() => panel.value?.querySelector('[data-peek-focus]')?.focus()) })
</script>

<template>
  <Transition name="sc-peek">
    <aside v-if="peekState.open" ref="panel" role="dialog" aria-modal="false" :aria-label="`Xem nhanh ${title}`"
      class="sc-peek-panel fixed z-[1200] bg-white shadow-2xl border-l border-sc-border flex flex-col
             inset-0 sm:inset-auto sm:top-0 sm:right-0 sm:bottom-0 sm:w-[400px] sm:max-w-[92vw]">
      <header class="flex items-start gap-3 px-4 py-3 border-b border-sc-border bg-sc-bg">
        <div class="min-w-0 flex-1">
          <div class="text-[11px] uppercase tracking-wider text-sc-text-muted">{{ dtLabel }}</div>
          <h2 class="font-semibold text-sc-navy leading-snug break-words">{{ title }}</h2>
          <div v-if="title !== peekState.name" class="text-xs font-mono text-sc-text-muted break-all">{{ peekState.name }}</div>
          <div v-if="statusText || docstatusText" class="mt-1.5 flex flex-wrap gap-1.5">
            <span v-if="statusText" :class="['sc-badge', statusCls]">{{ statusText }}</span>
            <span v-if="docstatusText && docstatusText !== statusText" class="sc-badge"
              :class="d?.docstatus === 2 ? 'sc-badge-critical' : d?.docstatus === 1 ? 'sc-badge-info' : 'sc-badge-neutral'">{{ docstatusText }}</span>
          </div>
        </div>
        <button type="button" data-peek-focus class="p-1.5 rounded hover:bg-white text-sc-text-muted hover:text-sc-navy"
          aria-label="Đóng xem nhanh" title="Đóng (Esc)" @click="closePeek"><Icon name="x" :size="18" /></button>
      </header>

      <div class="flex-1 overflow-y-auto px-4 py-3">
        <div v-if="peekState.loading" class="space-y-2.5">
          <div v-for="n in 6" :key="n" class="sc-skeleton h-6 w-full" />
        </div>
        <div v-else-if="peekState.error" class="flex flex-col items-center gap-2 py-10 text-sm text-sc-text-muted" role="alert">
          <Icon :name="/quyền/.test(peekState.error) ? 'lock' : 'eye'" :size="28" />
          <span class="font-medium text-sc-text">{{ peekState.error }}</span>
        </div>
        <dl v-else-if="d" class="text-sm divide-y divide-sc-border">
          <div v-for="f in d.fields" :key="f.field" class="grid grid-cols-[120px_1fr] gap-2 py-2">
            <dt class="text-sc-text-muted">{{ labelOf(f) }}</dt>
            <dd class="text-sc-text font-medium break-words min-w-0">
              <PeekLink v-if="f.link_doctype" :doctype="f.link_doctype" :name="f.link_name || f.value" :label="f.display" />
              <template v-else>{{ displayOf(f) }}</template>
            </dd>
          </div>
          <div v-if="!d.fields.length" class="py-6 text-center text-sc-text-muted">Không có thông tin tóm tắt</div>
        </dl>
      </div>

      <footer class="px-4 py-3 border-t border-sc-border flex items-center gap-2">
        <button type="button" class="sc-btn-primary text-sm flex-1 justify-center" :disabled="!!peekState.error && /quyền/.test(peekState.error)"
          @click="goDetail"><Icon name="arrow-right" :size="14" /> Xem chi tiết</button>
        <a :href="href" target="_blank" rel="noopener" class="sc-btn-secondary text-sm" title="Mở trong tab mới"
          aria-label="Mở trong tab mới"><Icon name="external-link" :size="14" /></a>
      </footer>
    </aside>
  </Transition>
</template>

<style scoped>
.sc-peek-enter-active, .sc-peek-leave-active { transition: transform .18s ease, opacity .18s ease; }
.sc-peek-enter-from, .sc-peek-leave-to { transform: translateX(24px); opacity: 0; }
</style>
