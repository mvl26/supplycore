<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { updateDoc, call } from '../api'
import { useToastStore } from '../stores/toast'
import { fmtNumber } from '../utils'
import Icon from './Icon.vue'
import ScanBox from './ScanBox.vue'

const props = defineProps({
  doc: Object,        // SC Inventory Count Sheet
  doctype: String,
})
const emit = defineEmits(['after'])
const toast = useToastStore()

const search = ref('')
const filter = ref('all')   // all | pending | mismatch | recount
const saving = ref(false)
const focusedIdx = ref(-1)

const items = computed(() => props.doc?.items || [])
const threshold = computed(() => Number(props.doc?.recount_threshold_pct || 5))
// UX-V33-03: "In phiếu ẩn SL hệ thống" chỉ áp cho bản in; màn hình chỉ đếm mù khi phiếu thuộc đợt kiểm kê đang đếm mù
const hideSys = computed(() => Number(props.doc?.blind_active) === 1)

const stats = computed(() => {
  const total = items.value.length
  let counted = 0, mismatch = 0, recount = 0
  for (const r of items.value) {
    const a = Number(r.actual_qty ?? 0)
    const s = Number(r.system_qty ?? 0)
    if (Number(r.is_counted) === 1) counted++
    if (Number(r.is_counted) === 1 && a !== s && !hideSys.value) mismatch++  // UX-V33-03: chỉ ẩn khi đợt kiểm kê đang đếm mù
    if (r.needs_recount) recount++
  }
  return { total, counted, mismatch, recount, remaining: total - counted }
})

const progressPct = computed(() => {
  if (!stats.value.total) return 0
  return Math.round((stats.value.counted / stats.value.total) * 100)
})

const filtered = computed(() => {
  const q = search.value.trim().toLowerCase()
  let arr = items.value
  if (q) arr = arr.filter(r =>
    String(r.item || '').toLowerCase().includes(q) ||
    String(r.item_name || '').toLowerCase().includes(q) ||
    String(r.batch || '').toLowerCase().includes(q) ||
    String(r.bin_codes || r.bin_location || '').toLowerCase().includes(q))
  if (filter.value === 'pending') arr = arr.filter(r => Number(r.is_counted) !== 1)
  else if (filter.value === 'mismatch') arr = arr.filter(r => {
    const a = Number(r.actual_qty), s = Number(r.system_qty || 0)
    return Number(r.is_counted) === 1 && a !== s
  })
  else if (filter.value === 'recount') arr = arr.filter(r => r.needs_recount)
  return arr
})

// Variance calculation per row
// UX-V71-03: số đếm cuối — lần 3 > lần 2 (người khác) > lần 1, giống máy chủ (final_count_qty)
function finalQty(row) {
  if (Number(row.third_count_qty)) return Number(row.third_count_qty)
  if (row.counted_by_2 || Number(row.recount_actual_qty)) return Number(row.recount_actual_qty || 0)
  return Number(row.actual_qty || 0)
}
function variancePct(row) {
  if (hideSys.value) return 0  // F26-BR01 đếm mù
  const s = Number(row.system_qty || 0)
  const a = finalQty(row)
  if (s === 0) return a === 0 ? 0 : 100
  return ((a - s) / s) * 100
}

function rowCls(row) {
  if (Number(row.is_counted) !== 1) return ''
  const v = variancePct(row)
  if (Math.abs(v) > threshold.value) return 'bg-red-50'
  if (Math.abs(v) > 0) return 'bg-amber-50'
  return 'bg-green-50'
}

async function saveDamaged(row, val) {
  const d = Number(val || 0)
  if (d < 0) { toast.error('SL hỏng không âm'); return }
  saving.value = true
  try {
    await call('supplycore.utils.stock_count.set_damaged', { sheet: props.doc.name, row: row.name, damaged_qty: d })
    row.damaged_qty = d
  } catch (e) { toast.error(e.message) } finally { saving.value = false }
}

async function saveRow(row, key, val) {
  if (props.doc.docstatus !== 0) {
    toast.warning('Phiếu đã ghi sổ — không sửa được')
    return
  }
  if (['Cancelled', 'Đã hủy'].includes(props.doc.status)) {  // UX-V71-10: phiếu đếm của đợt đã hủy
    toast.warning('Phiếu đếm đã hủy (theo đợt kiểm kê) — không nhập số đếm')
    return
  }
  saving.value = true
  // F26: phiếu thuộc đợt kiểm kê → server ghi người đếm, so ngưỡng với tồn sổ ẩn, chặn đếm lại cùng người
  if (props.doc.campaign && (key === 'actual_qty' || key === 'recount_actual_qty')) {
    try {
      const res = await call('supplycore.utils.stock_count.record_count', {
        sheet: props.doc.name, row: row.name, qty: val ?? 0, round: key === 'actual_qty' ? 1 : 2 })
      Object.assign(row, res)
      if (res.needs_recount && key === 'actual_qty') toast.warning(`${row.item}: chênh quá ngưỡng — cần người khác đếm lại`)
    } catch (e) { toast.error(e.message) } finally { saving.value = false }
    return
  }
  try {
    // Batch update các field tính toán cùng lúc
    const s = Number(row.system_qty || 0)
    const a = key === 'actual_qty' ? Number(val || 0) : Number(row.actual_qty || 0)
    const updates = { [key]: val }
    if (key === 'actual_qty') {
      updates.is_counted = 1
      updates.difference = a - s
      updates.variance_pct = s !== 0 ? ((a - s) / s) * 100 : (a !== 0 ? 100 : 0)
      updates.needs_recount = Math.abs(updates.variance_pct) > threshold.value ? 1 : 0
      updates.variance_value = (a - s) * Number(row.valuation_rate || 0)
    }
    await call('frappe.client.set_value', {
      doctype: 'SC ICS Item',
      name: row.name,
      fieldname: updates,
    })
    Object.assign(row, updates)
    if (key === 'recount_actual_qty') emit('after')  // UX-V70-06: tải lại để số "Cần đếm lại / Đã đếm lại" và dấu người đếm lần 2 khớp ngay
  } catch (e) {
    toast.error(`Lỗi lưu: ${e.message}`)
    emit('after')  // UX-V69-09: tải lại phiếu để ô trở về giá trị đã lưu
  } finally {
    saving.value = false
  }
}

// F22: quét mã → cộng 1 đơn vị (theo ĐVT của mã) vào dòng cùng vật tư + lô
function onScanned(r) {
  const batch = r.batch_name || ''
  const row = items.value.find((x) => x.item === r.item && (x.batch || '') === batch)
    || items.value.find((x) => x.item === r.item && !x.batch)
  if (!row) { toast.warning(`${r.item} ${batch ? 'lô ' + batch : ''} không có trong phiếu kiểm kê`); return }
  const add = !row.uom || row.uom === r.uom ? 1 : row.uom === r.stock_uom ? Number(r.conversion_factor || 1) : 1
  const base = Number(row.is_counted) === 1 ? Number(row.actual_qty || 0) : 0
  saveRow(row, 'actual_qty', base + add)
}

let saveTimer = null
function onCountInput(row, val) {
  // Debounce save: chờ 500ms sau khi gõ xong
  clearTimeout(saveTimer)
  row.actual_qty = val
  saveTimer = setTimeout(() => saveRow(row, 'actual_qty', val == null || val === '' ? null : Number(val)), 500)
}

function onRecountInput(row, val) {
  clearTimeout(saveTimer)
  row.recount_actual_qty = val
  saveTimer = setTimeout(() => saveRow(row, 'recount_actual_qty', val == null || val === '' ? null : Number(val)), 500)
}

function onKey(e, idx) {
  if (e.key === 'Enter' || (e.key === 'ArrowDown')) {
    e.preventDefault()
    const next = idx + 1
    if (next < filtered.value.length) {
      focusedIdx.value = next
      nextTick(() => {
        const el = document.querySelector(`#count-input-${filtered.value[next].name}`)
        if (el) el.focus()
      })
    }
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    const prev = idx - 1
    if (prev >= 0) {
      focusedIdx.value = prev
      nextTick(() => {
        const el = document.querySelector(`#count-input-${filtered.value[prev].name}`)
        if (el) el.focus()
      })
    }
  }
}

function reloadDoc() {
  emit('after')
}
</script>

<template>
  <div v-if="doc && doc.docstatus === 0 && items.length"
    class="sc-card p-5 mb-4">
    <div class="flex items-center justify-between mb-3">
      <h3 class="font-semibold text-sc-navy flex items-center gap-2">
        <Icon name="clipboard-list" :size="20" /> Bảng nhập đếm
        <span class="text-xs text-sc-text-muted ml-2">
          (Enter/↓ chuyển dòng · Tự lưu sau 500ms)
        </span>
      </h3>
      <div class="flex items-center gap-2 text-sm">
        <span v-if="saving" class="text-amber-700 text-xs inline-flex items-center gap-1"><Icon name="save" :size="14" /> Đang lưu...</span>
        <button @click="reloadDoc" class="sc-btn-secondary text-xs inline-flex items-center gap-1"><Icon name="rotate-cw" :size="14" /> Tải lại</button>
      </div>
    </div>

    <ScanBox :doctype="doctype" :doc="doc" mode="emit" @scanned="onScanned" />

    <!-- Progress bar -->
    <div class="mb-3">
      <div class="flex items-center justify-between text-xs mb-1">
        <span>
          Đã đếm <strong class="font-mono">{{ stats.counted }}/{{ stats.total }}</strong>
          ({{ progressPct }}%)
        </span>
        <span class="text-sc-text-muted">
          Lệch: <strong class="text-amber-700">{{ stats.mismatch }}</strong>
          · Cần đếm lại: <strong class="text-red-700">{{ stats.recount }}</strong>
          · Còn: <strong>{{ stats.remaining }}</strong>
        </span>
      </div>
      <div class="h-2 bg-gray-200 rounded-full overflow-hidden">
        <div class="h-full bg-sc-success transition-all"
          :style="{ width: progressPct + '%' }"></div>
      </div>
    </div>

    <!-- Filter bar -->
    <div class="flex flex-wrap items-center gap-2 mb-3">
      <div class="relative flex-1 min-w-[200px] max-w-sm">
        <span class="absolute left-3 top-1/2 -translate-y-1/2 text-sc-text-muted"><Icon name="search" :size="15" /></span>
        <input v-model="search" class="sc-input pl-8 py-1 text-sm"
          placeholder="Tìm mã/tên/lô/vị trí..." />
      </div>
      <button v-for="f in [
          {k:'all',l:'Tất cả',c:stats.total},
          {k:'pending',l:'Chưa đếm',c:stats.remaining},
          {k:'mismatch',l:'Lệch',c:stats.mismatch},
          {k:'recount',l:'Đếm lại',c:stats.recount}]"
        :key="f.k" @click="filter = f.k"
        class="px-3 py-1.5 rounded-md text-xs font-medium transition"
        :class="filter === f.k ? 'bg-sc-navy text-white' : 'bg-sc-bg hover:bg-sc-border'">
        {{ f.l }} <span class="ml-1 font-mono">({{ f.c }})</span>
      </button>
    </div>

    <!-- Count entry table -->
    <div class="overflow-x-auto max-h-[600px] overflow-y-auto">
      <table class="sc-table text-xs">
        <thead class="sticky top-0 bg-white z-10">
          <tr>
            <!-- UX-V56-05: màn hẹp (di động) ẩn cột phụ để ô SL đếm nằm trong màn hình -->
            <th class="w-10 hidden sm:table-cell">#</th>
            <th class="hidden sm:table-cell">Mã VT</th>
            <th class="max-w-[9rem] sm:max-w-none">Tên</th>
            <th class="hidden sm:table-cell">Lô</th>
            <th class="hidden sm:table-cell">Vị trí</th>
            <th v-if="!hideSys" class="text-right">SL HT</th>
            <th class="text-right">SL đếm</th>
            <th v-if="doc.campaign" class="text-right" title="Hàng hỏng / hết hạn phát hiện khi đếm — khi duyệt đợt sẽ chuyển sang kho Chờ hủy">SL hỏng</th>
            <th class="text-right">% lệch</th>
            <th>Cờ</th>
            <th class="text-right">SL đếm lần 2</th>
            <th class="text-right">SL đếm lần 3</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, idx) in filtered" :key="r.name"
            :class="rowCls(r)">
            <td class="text-sc-text-muted font-mono hidden sm:table-cell">{{ idx + 1 }}</td>
            <td class="font-mono hidden sm:table-cell">{{ r.item }}</td>
            <td class="max-w-[9rem] sm:max-w-none break-words">{{ r.item_name }}
              <span v-if="Number(r.added_in_count) === 1" class="sc-badge sc-badge-warning ml-1">Phát hiện khi đếm</span><!-- UX-V68-03 -->
              <span v-if="r.counted_by_2" class="sc-badge sc-badge-info ml-1" :title="`Đếm lần 2: ${r.counted_by_2}`">Đã đếm lại</span><!-- UX-V70-06 -->
              <div class="sm:hidden font-mono text-[11px] text-sc-text-muted">{{ r.batch || '—' }}</div></td>
            <td class="font-mono hidden sm:table-cell">{{ r.batch || '—' }}</td>
            <td class="font-mono text-xs hidden sm:table-cell">{{ r.bin_codes || r.bin_location || '—' }}</td>
            <td v-if="!hideSys" class="text-right font-mono">{{ fmtNumber(r.system_qty) }}</td>
            <td class="text-right">
              <input :id="`count-input-${r.name}`"
                type="number" step="any" inputmode="decimal"
                :value="Number(r.is_counted) === 1 && !r.actual_qty_hidden ? r.actual_qty : ''"
                :placeholder="r.actual_qty_hidden ? 'đã đếm (ẩn)' : 'chưa đếm'"
                :disabled="!!r.actual_qty_hidden"
                :title="r.actual_qty_hidden ? 'Đếm mù: số đếm lần 1 của người khác được ẩn để lần đếm lại độc lập' : ''"
                @input="e => onCountInput(r, e.target.value)"
                @keydown="e => onKey(e, idx)"
                class="w-20 sm:w-24 text-right font-mono px-2 py-1 border rounded focus:border-sc-royal focus:outline-none focus:ring-2 focus:ring-sc-royal/30" />
            </td>
            <!-- UX-V57-03: SL hỏng / hết hạn phát hiện khi đếm (trong SL đếm) -->
            <td v-if="doc.campaign" class="text-right">
              <input type="number" step="any" min="0" inputmode="decimal" :disabled="Number(r.is_counted) !== 1 || doc.docstatus !== 0"
                :value="Number(r.damaged_qty) || ''" placeholder="0" :aria-label="`SL hỏng dòng ${idx + 1}`"
                :title="Number(r.is_counted) !== 1 ? 'Nhập SL đếm trước' : ''"
                @change="e => saveDamaged(r, e.target.value)"
                class="w-16 text-right font-mono px-1 py-0.5 border rounded text-xs" />
            </td>
            <td class="text-right font-mono"
              :class="Math.abs(variancePct(r)) > threshold ? 'text-red-700 font-bold' : (Math.abs(variancePct(r)) > 0 ? 'text-amber-700' : 'text-sc-text-muted')">
              {{ Number(r.is_counted) === 1 && !hideSys ? variancePct(r).toFixed(1).replace('.', ',') + '%' : '—' }}
            </td>
            <td>
              <span v-if="r.needs_recount" class="sc-badge sc-badge-warning text-xs">Đếm lại</span>
              <span v-else-if="!hideSys && Number(r.is_counted) === 1 && Number(r.actual_qty) === Number(r.system_qty || 0)"
                class="text-green-700"><Icon name="check" :size="14" /></span>
            </td>
            <td class="text-right">
              <input v-if="r.needs_recount" :disabled="['Cancelled', 'Đã hủy'].includes(doc?.status)"
                type="number" step="any"
                :value="Number(r.recount_actual_qty) || r.counted_by_2 ? r.recount_actual_qty : ''"
                @input="e => onRecountInput(r, e.target.value)"
                class="w-20 text-right font-mono px-1 py-0.5 border rounded text-xs"
                placeholder="—" />
              <span v-else-if="r.counted_by_2" class="font-mono">{{ r.recount_actual_qty }}</span><!-- UX-V71-06: đã đếm lần 2 thì hiện số -->
              <span v-else class="text-sc-text-muted">—</span>
            </td>
            <td class="text-right">
              <span v-if="Number(r.third_count_qty)">{{ r.third_count_qty }}</span>  <!-- UX-V35-14: 0 = chưa đếm lần 3 -->
              <span v-else class="text-sc-text-muted">—</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="!filtered.length" class="text-center py-6 text-sc-text-muted text-sm">
      Không có item nào khớp bộ lọc
    </div>

    <div class="mt-3 text-xs text-sc-text-muted">
      <Icon name="info" :size="14" /> Mẹo: Bấm <kbd class="px-1 py-0.5 bg-gray-100 rounded">Enter</kbd> hoặc <kbd class="px-1 py-0.5 bg-gray-100 rounded">↓</kbd> để chuyển ô tiếp theo · <kbd class="px-1 py-0.5 bg-gray-100 rounded">↑</kbd> quay lại.
      Ngưỡng đếm lại: <strong>{{ threshold }}%</strong>. Mặt hàng có |% lệch| > ngưỡng sẽ tự bật cờ "Đếm lại".
    </div>
  </div>
</template>
