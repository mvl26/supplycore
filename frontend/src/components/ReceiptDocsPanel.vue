<script setup>
// F20 — Danh mục chứng từ nhận hàng: tích đã nhận, nhập số, tải tệp / chụp ảnh (mobile). Dùng cả khi phiếu đã nhập kho
// (chứng từ cho phép bổ sung sau). Tệp riêng tư, xem theo quyền phiếu nhận (BR03).
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { call, uploadFile } from '../api'
import { useToastStore } from '../stores/toast'
import Icon from './Icon.vue'
import { fmtDate } from '../utils'
import { useAccessStore } from '../stores/access'

const props = defineProps({ name: { type: String, required: true }, mobile: Boolean, readonly: Boolean })  // UX-V78-10: readonly — vai chỉ xem
const emit = defineEmits(['changed'])
const toast = useToastStore()
const rows = ref([])
const busy = ref('')

// UX-V75-01/02: số chứng từ đã lưu trên máy chủ theo dòng — so để không gửi trùng, và để lưu khi rời trang
const _saved = {}
const _remember = (list) => { for (const x of list || []) _saved[x.name] = x.doc_no || '' }
async function load() {
  try { rows.value = await call('supplycore.utils.receipt_docs.checklist', { purchase_receipt: props.name }); _remember(rows.value) }
  catch (e) { rows.value = [] }
}
watch(() => props.name, load, { immediate: true })
defineExpose({ load })

const missing = computed(() => rows.value.filter(r => !r.received))
const blocking = computed(() => missing.value.filter(r => r.is_blocking && !r.allow_later_days))
// UX-B08: công tắc "Chặn nhập kho khi thiếu chứng từ" tắt → chỉ cảnh báo, không ghi "chặn"
const access = useAccessStore()
const enforced = computed(() => access.features?.enforce_receipt_docs === true)

const _timers = {}
// UX-V75-02: các lần lưu của cùng một phiếu chạy nối tiếp (không gửi song song → không lỗi "người khác cập nhật");
// lưu số chứng từ không đổi so với bản đã lưu thì bỏ qua
let _chain = Promise.resolve()
function save(r, extra = {}) {
  const p = _chain.then(() => _doSave(r, extra))
  _chain = p.catch(() => {})
  return p
}
async function _doSave(r, extra = {}) {
  if (!Object.keys(extra).length && (r.doc_no || '') === (_saved[r.name] ?? '')) return
  busy.value = r.name
  try {
    // UX-V73-01: chỉ gửi cờ đã nhận / tệp khi người dùng đổi chúng — sửa số chứng từ không xóa tệp
    const args = { purchase_receipt: props.name, row: r.name, doc_no: r.doc_no || '', note: r.note || '' }
    if (extra.received !== undefined) args.received = extra.received
    if (extra.attachment) args.attachment = extra.attachment
    if (extra.file_doc) args.file_doc = extra.file_doc  // UX-V74-03
    const res = await call('supplycore.utils.receipt_docs.mark_received', args)
    // UX-V74-04: dòng đang gõ tiếp (còn hẹn lưu) giữ số đang gõ, không bị trả về số cũ
    const typing = Object.fromEntries(rows.value.filter(x => _timers[x.name]).map(x => [x.name, x.doc_no]))
    _remember(res.rows)
    rows.value = res.rows.map(x => (x.name in typing ? { ...x, doc_no: typing[x.name] } : x))
    emit('changed', res.sc_doc_complete)
  } catch (e) { toast.error(e.message); load() } finally { busy.value = '' }
}
async function onFile(r, ev) {
  const file = ev.target.files?.[0]
  if (!file) return
  busy.value = r.name
  try {
    const up = await uploadFile(file, { isPrivate: true })
    await save(r, { attachment: up.file_url, received: 1, file_doc: up.name })
    toast.success('Đã tải chứng từ')
  } catch (e) { toast.error(e.message) } finally { busy.value = ''; ev.target.value = '' }
}
// UX-V74-04: lưu số chứng từ trong lúc gõ (sau 0,8 giây) — rời trang bằng nút Back không mất số vừa gõ
function onDocNoInput(r) {
  clearTimeout(_timers[r.name])
  _timers[r.name] = setTimeout(() => { delete _timers[r.name]; save(r) }, 800)
}
function onDocNoChange(r) {
  if (_timers[r.name]) { clearTimeout(_timers[r.name]); delete _timers[r.name] }
  save(r)
}
// UX-V75-01: tải lại / Back ra khỏi ứng dụng / đóng tab — trang bị hủy trước khi Vue kịp gỡ khung →
// gửi số chưa lưu bằng fetch keepalive (trình duyệt vẫn gửi xong sau khi trang đóng)
function _flushOnPageHide() {
  // UX-V76-02: gom mọi ô chưa lưu vào MỘT yêu cầu (các yêu cầu song song từng đè nhau, chỉ giữ một ô)
  const dirty = rows.value.filter(r => (r.doc_no || '') !== (_saved[r.name] ?? ''))
  if (!dirty.length) return
  for (const r of dirty) { clearTimeout(_timers[r.name]); delete _timers[r.name] }
  const tok = window.sc_csrf || document.querySelector('meta[name="csrf-token"]')?.content || ''
  try {
    fetch('/api/method/supplycore.utils.receipt_docs.mark_doc_nos', {
      method: 'POST', keepalive: true, credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': tok },
      body: JSON.stringify({ purchase_receipt: props.name, rows: dirty.map(r => ({ row: r.name, doc_no: r.doc_no || '', note: r.note || '' })) }),
    })
    for (const r of dirty) _saved[r.name] = r.doc_no || ''
  } catch (e) { /* trang đang đóng — không báo được */ }
}
window.addEventListener('pagehide', _flushOnPageHide)
onBeforeUnmount(() => window.removeEventListener('pagehide', _flushOnPageHide))
// rời trang khi còn hẹn lưu → lưu ngay
onBeforeUnmount(() => {
  // UX-V76-02: chuyển trang trong ứng dụng — cũng gom một yêu cầu cho mọi ô chưa lưu
  _flushOnPageHide()
})
function overdue(r) { return !r.received && r.due_date && new Date(r.due_date) < new Date(new Date().toDateString()) }
</script>

<template>
  <div v-if="rows.length" :class="mobile ? 'm-card' : 'sc-card p-4 mb-4'">
    <div class="flex items-center justify-between mb-2 gap-2 flex-wrap">
      <h3 class="font-semibold flex items-center gap-2"><Icon name="file-text" :size="16" /> Chứng từ nhận hàng</h3>
      <span v-if="!missing.length" class="sc-badge sc-badge-success">Đủ</span>
      <span v-else-if="blocking.length && enforced" class="sc-badge sc-badge-critical">Thiếu {{ missing.length }} chứng từ{{ missing.length !== blocking.length ? `, ${blocking.length} bắt buộc` : '' }} — chặn nhập kho</span>
      <span v-else-if="blocking.length" class="sc-badge sc-badge-warning"
        title="Công tắc chặn nhập kho đang tắt trong Cấu hình hệ thống">Thiếu {{ missing.length }} chứng từ{{ missing.length !== blocking.length ? `, trong đó ${blocking.length} bắt buộc` : ' bắt buộc' }} (chưa chặn)</span>
      <span v-else class="sc-badge sc-badge-warning">Thiếu {{ missing.length }}, được bổ sung sau</span>
    </div>
    <div v-for="r in rows" :key="r.name" class="border-t border-sc-border py-2 flex flex-wrap items-center gap-2 text-sm">
      <label class="flex items-center gap-2 min-w-[14rem] flex-1">
        <input type="checkbox" :checked="!!r.received" :disabled="readonly || busy === r.name"
          @change="save(r, { received: $event.target.checked ? 1 : 0 })" />
        <span>
          <span class="font-medium">{{ r.doc_type }}</span>
          <span v-if="r.batch_no" class="text-xs text-sc-text-muted font-mono"> · lô {{ r.batch_no }}</span>
          <span v-if="r.is_blocking && !r.allow_later_days && !r.received" class="sc-badge sc-badge-critical ml-1">Bắt buộc</span>
          <span v-else-if="r.due_date && !r.received" :class="['ml-1 text-xs', overdue(r) ? 'text-sc-critical font-semibold' : 'text-amber-600']">
            Hạn bổ sung {{ fmtDate(r.due_date) }}</span>
        </span>
      </label>
      <input v-model="r.doc_no" class="sc-input w-32" placeholder="Số chứng từ" :readonly="readonly" :disabled="readonly" @input="onDocNoInput(r)" @change="onDocNoChange(r)" />
      <a v-if="r.attachment" :href="r.attachment" target="_blank" class="text-sc-royal text-xs underline">Xem tệp</a>
      <label v-if="!readonly" class="sc-btn-secondary text-xs cursor-pointer">
        <Icon name="download" :size="12" /> {{ mobile ? 'Chụp / tải' : 'Tải tệp' }}
        <input type="file" class="hidden" accept="image/*,application/pdf" :capture="mobile ? 'environment' : undefined"
          @change="onFile(r, $event)" />
      </label>
    </div>
  </div>
</template>
