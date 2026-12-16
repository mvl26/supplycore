<script setup>
// F22 — Ô quét mã (GS1-128 / DataMatrix / mã nội bộ): máy quét USB dạng bàn phím hoặc dán mã; âm báo đúng / sai.
// Chế độ "doc": điền thẳng vào bảng items của phiếu đang sửa. Chế độ "emit": trả kết quả cho component cha (kiểm kê).
import { ref, nextTick } from 'vue'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import Icon from './Icon.vue'
import LinkAutocomplete from './LinkAutocomplete.vue'

const props = defineProps({
  doctype: String,
  doc: Object,
  mode: { type: String, default: 'doc' }, // doc | emit
})
const emit = defineEmits(['scanned'])
const toast = useToastStore()
const code = ref('')
const last = ref(null)
const busy = ref(false)
const linkItem = ref('')
const input = ref(null)
const CONTEXT = { 'SC Purchase Receipt': 'receipt', 'SC Stock Entry': 'issue', 'SC Patient Dispensing': 'issue',
  'SC Inventory Count Sheet': 'count' }

let audio
function beep(ok) {
  try {
    audio = audio || new (window.AudioContext || window.webkitAudioContext)()
    const o = audio.createOscillator(), g = audio.createGain()
    o.frequency.value = ok ? 1046 : 220
    o.type = ok ? 'sine' : 'square'
    g.gain.value = 0.08
    o.connect(g); g.connect(audio.destination)
    o.start(); o.stop(audio.currentTime + (ok ? 0.12 : 0.35))
  } catch (e) { /* trình duyệt chặn âm thanh */ }
}

function warehouseOf() {
  const d = props.doc || {}
  return d.from_warehouse || d.warehouse || d.set_warehouse || (d.items || []).find((r) => r.warehouse)?.warehouse || undefined
}

// AC03: cộng theo ĐVT của mã (hộp → +1 hộp nếu dòng tính theo hộp, hoặc +hệ số nếu dòng tính theo ĐVT kho)
function addQty(row, r) {
  if (!row.uom || row.uom === r.uom) return 1
  if (row.uom === r.stock_uom) return Number(r.conversion_factor || 1)
  return Number(r.conversion_factor || 1) / Number(row.conversion_factor || 1)
}

function applyToDoc(r) {
  const d = props.doc
  d.items = d.items || []
  const ctx = CONTEXT[props.doctype]
  if (ctx === 'receipt') {
    const same = d.items.filter((x) => x.item === r.item)
    if (!same.length && (d.purchase_order || d.items.some((x) => x.po_item_ref))) {
      return { ok: false, msg: `Vật tư ${r.item} không có trên đơn hàng — không tự thêm dòng (E3)` }
    }
    let row = same.find((x) => (x.supplier_batch_no || '') === (r.batch || '') && x._scanned)
      || same.find((x) => !x._scanned && !x.supplier_batch_no)
    if (!row && same.length) { // lô mới của vật tư đã có trên PO → tách dòng
      const base = same[0]
      row = { ...base, name: undefined, idx: undefined, qty: 0, supplier_batch_no: '', expiry_date: '', manufacturing_date: '',
        batch_no: '', sc_serials: '' }
      d.items.push(row)
    }
    if (!row) { row = { item: r.item, item_name: r.item_name, uom: r.uom, qty: 0 }; d.items.push(row) }
    if (!row._scanned) { row._scanned = true; row.qty = 0 }
    row.qty = Number(row.qty || 0) + addQty(row, r)
    if (r.batch) row.supplier_batch_no = r.batch
    if (r.expiry) row.expiry_date = r.expiry
    if (r.mfg) row.manufacturing_date = r.mfg
    if (r.serial) row.sc_serials = [row.sc_serials, r.serial].filter(Boolean).join('\n')
    return { ok: true, msg: `${r.item} · lô ${r.batch || '—'} · SL ${row.qty} ${row.uom || ''}` }
  }
  // cấp phát
  const batch = r.batch_name || ''
  let row = d.items.find((x) => x.item === r.item && (x.batch || '') === batch)
    || d.items.find((x) => x.item === r.item && !x.batch)
  if (!row) {
    row = { item: r.item, item_name: r.item_name, uom: r.uom, qty: 0 }
    if (props.doctype === 'SC Patient Dispensing') row.warehouse = warehouseOf()
    d.items.push(row)
  }
  row.batch = batch || row.batch
  row.qty = Number(row.qty || 0) + addQty(row, r)
  if (r.fefo_violation && props.doctype === 'SC Stock Entry') { // E4 cấu hình mềm: cho phép, ghi lý do
    row.fefo_override = 1
    row.fefo_override_reason = row.fefo_override_reason || `Quét lô ${batch}, FEFO gợi ý ${r.fefo_batch}`
  }
  return { ok: true, msg: `${r.item} · lô ${batch || '—'} · SL ${row.qty} ${row.uom || ''}` }
}

async function onScan() {
  const c = code.value
  if (!c.trim() || busy.value) return
  busy.value = true
  try {
    const r = await call('supplycore.api.scan.parse', { code: c, context: CONTEXT[props.doctype] || 'lookup',
      reference_doctype: props.doc?.name ? props.doctype : undefined, reference_name: props.doc?.name || undefined,
      warehouse: warehouseOf() })
    last.value = { ...r, applied: null }
    if (r.errors?.length) { beep(false); return }
    if (props.mode === 'emit') { emit('scanned', r); beep(true); last.value.applied = { ok: true }; return }
    const res = applyToDoc(r)
    last.value.applied = res
    beep(res.ok)
    if (!res.ok) toast.warning(res.msg)
  } catch (e) {
    beep(false); last.value = { errors: [e.message] }
  } finally {
    busy.value = false; code.value = ''
    nextTick(() => input.value?.focus())
  }
}

async function link() {
  try {
    await call('supplycore.api.scan.link_gtin', { item: linkItem.value, barcode: last.value.raw })
    toast.success('Đã gắn mã cho vật tư — quét lại')
    linkItem.value = ''; last.value = null
  } catch (e) { toast.error(e.message) }
}
</script>

<template>
  <div class="sc-card p-4 mb-4">
    <div class="flex items-center gap-3">
      <Icon name="scan" :size="20" class="text-sc-primary" />
      <input ref="input" v-model="code" class="sc-input flex-1 font-mono" autocomplete="off"
        placeholder="Quét mã GS1 / mã vạch (máy quét hoặc dán mã rồi Enter)" @keydown.enter.prevent="onScan" />
      <button class="sc-btn-primary text-sm" :disabled="busy" @click="onScan">Quét</button>
    </div>
    <div v-if="last" class="mt-3 text-sm">
      <div v-if="last.errors?.length" class="rounded-lg bg-red-50 text-red-800 px-3 py-2">
        <div v-for="e in last.errors" :key="e"><Icon name="x-circle" :size="14" /> {{ e }}</div>
        <div v-if="last.unknown_gtin && last.can_link" class="mt-2 flex items-center gap-2">
          <span class="text-xs">Gắn GTIN {{ last.gtin }} cho vật tư:</span>
          <div class="w-72"><LinkAutocomplete v-model="linkItem" link-to="SC Item" size="sm" /></div>
          <button class="sc-btn-secondary text-xs" :disabled="!linkItem" @click="link">Gắn mã</button>
        </div>
        <div v-else-if="last.unknown_gtin" class="mt-2 text-xs">
          Báo chuyên viên danh mục gắn mã {{ last.gtin }} cho vật tư, hoặc chọn vật tư trực tiếp ở bảng dòng hàng.
        </div>
      </div>
      <div v-else-if="last.item" class="rounded-lg px-3 py-2" :class="last.applied?.ok === false ? 'bg-amber-50 text-amber-900' : 'bg-green-50 text-green-900'">
        <Icon :name="last.applied?.ok === false ? 'alert-triangle' : 'check-circle'" :size="14" />
        <b>{{ last.item_name }}</b> <span class="font-mono text-xs">{{ last.item }}</span>
        <span v-if="last.batch"> · lô <b>{{ last.batch }}</b></span>
        <span v-if="last.expiry"> · HD {{ last.expiry.split('-').reverse().join('/') }}</span>
        <span v-if="last.serial"> · seri {{ last.serial }}</span>
        <span v-if="last.conversion_factor > 1"> · 1 {{ last.uom }} = {{ last.conversion_factor }} {{ last.stock_uom }}</span>
        <div v-if="last.applied?.msg" class="text-xs mt-1">{{ last.applied.msg }}</div>
        <div v-for="w in last.warnings || []" :key="w" class="text-xs text-amber-800 mt-1"><Icon name="alert-triangle" :size="12" /> {{ w }}</div>
      </div>
    </div>
  </div>
</template>
