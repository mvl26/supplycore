<script setup>
// F04 — nút In: chọn mẫu (Print Format), mở bản in của trình duyệt, tải PDF, in nhãn lô (phiếu nhập).
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import Icon from './Icon.vue'

const props = defineProps({ doctype: String, name: String })
const toast = useToastStore()
const formats = ref([])
const def = ref(null)
const custom = ref([])  // PRINT-CFG: mẫu tự cấu hình (màn Mẫu in)
const open = ref(false)
const root = ref(null)

async function load() {
  formats.value = []
  if (!props.doctype || !props.name) return
  try {
    const r = await call('supplycore.api.print.formats', { doctype: props.doctype, name: props.name })
    formats.value = r.formats || []
    def.value = r.default
    custom.value = r.custom || []
  } catch { formats.value = [] }
}
watch(() => [props.doctype, props.name], load, { immediate: true })

const enc = encodeURIComponent
function printHtml(fmt) {
  open.value = false
  const url = `/printview?doctype=${enc(props.doctype)}&name=${enc(props.name)}&format=${enc(fmt)}&no_letterhead=1&trigger_print=1`
  window.open(url, '_blank', 'noopener')
  call('supplycore.api.print.log_print', { doctype: props.doctype, name: props.name, print_format: fmt }).catch(() => {})
}
function pdf(fmt) {
  open.value = false
  window.open(`/api/method/supplycore.api.print.download_pdf?doctype=${enc(props.doctype)}&name=${enc(props.name)}&print_format=${enc(fmt)}`, '_blank')
}
async function labels() {
  open.value = false
  try {
    const html = await call('supplycore.api.print.batch_labels_html', { purchase_receipt: props.name })
    const w = window.open('', '_blank')
    // UX-V14-09: trình duyệt chặn cửa sổ bật lên → báo rõ thay cho lỗi "Cannot read properties of null"
    if (!w) { toast.error('Trình duyệt đang chặn cửa sổ bật lên — cho phép cửa sổ bật lên cho trang này rồi bấm In lại.'); return }
    w.document.write(`<!DOCTYPE html><html><head><meta charset="utf-8"><title>Nhãn lô ${props.name}</title></head><body>${html}<script>window.onload=()=>window.print()<\/script></body></html>`)
    w.document.close()
  } catch (e) { toast.error(e.message) }
}
function onDoc(e) { if (root.value && !root.value.contains(e.target)) open.value = false }
onMounted(() => document.addEventListener('click', onDoc))
onBeforeUnmount(() => document.removeEventListener('click', onDoc))
</script>

<template>
  <div v-if="formats.length" ref="root" class="relative">
    <div class="flex">
      <!-- UX-V17-03: có nhiều mẫu thì nút In mở danh sách mẫu (trước đây mẫu thứ 2 nằm ẩn sau mũi tên) -->
      <button class="sc-btn-secondary text-sm rounded-r-none" :title="formats.length > 1 ? 'Chọn mẫu in' : `In ${def}`"
        @click="formats.length > 1 ? (open = !open) : printHtml(def)">
        <Icon name="printer" :size="14" /> In{{ formats.length > 1 ? ` (${formats.length} mẫu)` : '' }}
      </button>
      <button class="sc-btn-secondary text-sm rounded-l-none border-l-0 px-2" aria-label="Chọn mẫu in" :aria-expanded="open" @click="open = !open">
        <Icon name="chevron-down" :size="14" />
      </button>
    </div>
    <div v-if="open" class="absolute right-0 mt-1 z-30 w-72 bg-sc-surface border border-sc-border rounded-lg shadow-sc-xl py-1 text-sm" role="menu">
      <template v-for="f in formats" :key="f">
        <button role="menuitem" class="w-full text-left px-3 py-2 hover:bg-sc-bg flex items-center gap-2" @click="printHtml(f)">
          <Icon name="printer" :size="14" /> <span class="flex-1">{{ f }}</span>
          <span v-if="f === def && formats.length > 1" class="text-[10px] text-sc-royal font-semibold">mặc định</span>
          <span v-else-if="custom.includes(f)" class="text-[10px] text-sc-text-muted">tự cấu hình</span>
        </button>
        <button role="menuitem" class="w-full text-left px-3 py-1.5 pl-9 hover:bg-sc-bg text-xs text-sc-text-muted" @click="pdf(f)">Tải PDF</button>
      </template>
      <button v-if="doctype === 'SC Purchase Receipt'" role="menuitem" class="w-full text-left px-3 py-2 hover:bg-sc-bg border-t border-sc-border flex items-center gap-2" @click="labels">
        <Icon name="tag" :size="14" /> In nhãn cho mọi lô của phiếu
      </button>
    </div>
  </div>
</template>
