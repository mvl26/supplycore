<script setup>
import { ref, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { fmtDate, fmtNumber, fmtShort, fmtVND } from '../utils'
import { fieldLabel, doctypeLabel } from '../i18n'
import { statusLabel } from '../modules'
import Icon from './Icon.vue'
import PeekLink from './PeekLink.vue'  // UX-LINKPEEK
import { canPeek } from '../linkPeek'

const props = defineProps({
  doctype: { type: String, required: true },
  name:    { type: String, required: true },
})

const router = useRouter()
const related = ref({})
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    related.value = await call('supplycore.api.frontend.related_docs',
      { doctype: props.doctype, name: props.name })
  } catch (e) {
    related.value = {}
  } finally {
    loading.value = false
  }
}

watch(() => [props.doctype, props.name], load)
onMounted(load)

const SECTION_LABELS = {
  purchase_orders:      { title: 'Đơn mua hàng (PO)', icon: 'shopping-cart', dt: 'SC Purchase Order' },
  material_requests:    { title: 'Yêu cầu vật tư',  icon: 'file-text', dt: 'SC Material Request' },
  purchase_receipts:    { title: 'Phiếu nhập',   icon: 'package', dt: 'SC Purchase Receipt' },
  linked_receipts:      { title: 'Phiếu trả / hàng đổi liên quan', icon: 'link', dt: 'SC Purchase Receipt' },  // HDND-C-09
  quality_inspections:  { title: 'Kiểm tra QC (QI)',  icon: 'flask-conical', dt: 'SC Quality Inspection' },
  batches:              { title: 'Lô đã nhập',         icon: 'tag', dt: 'SC Batch' },
  purchase_invoices:    { title: 'Hóa đơn mua (PI)',  icon: 'receipt', dt: 'SC Purchase Invoice' },
  payment_entries:      { title: 'Phiếu chi',         icon: 'banknote', dt: 'SC Payment Entry' },
  stock_balance:        { title: 'Tồn kho hiện tại',  icon: 'bar-chart', dt: null },
  recent_movements:     { title: 'Sổ kho gần đây',    icon: 'trending-up', dt: 'SC Stock Ledger Entry' },
  movements:            { title: 'Lịch sử SLE',       icon: 'trending-up', dt: 'SC Stock Ledger Entry' },
  recalls:              { title: 'Recall liên quan',  icon: 'siren', dt: 'SC Recall Notice' },
  dispensings:          { title: 'Lịch sử cấp phát',  icon: 'syringe', dt: 'SC Patient Dispensing' },
  patient_dispensings:  { title: 'Cấp phát BN từ DR', icon: 'syringe', dt: 'SC Patient Dispensing' },
  stock_entries:        { title: 'Phiếu xuất kho', icon: 'package', dt: 'SC Stock Entry' },  // UX-R6-G1-08
  framework_contracts:  { title: 'HĐ khung',           icon: 'file-text', dt: 'Framework Contract' },
  affected_items:       { title: 'Vật tư bị ảnh hưởng', icon: 'alert-triangle', dt: null },
}

const STATUS_KEYS = new Set(['status', 'qc_status', 'overall_status', 'severity',
  'request_type', 'warehouse_type', 'entry_type', 'alert_type', 'bhyt_type', 'payment_method'])

// Per-section item navigation override (vd stock_balance click → batch detail)
const NAV_OVERRIDE = {
  stock_balance: (row) => row.batch ? `/doc/SC Batch/${encodeURIComponent(row.batch)}` :
                          row.item ? `/doc/SC Item/${encodeURIComponent(row.item)}` : null,
}

function openDoc(dt, recName) {
  if (!dt || !recName) return
  router.push(`/doc/${encodeURIComponent(dt)}/${encodeURIComponent(recName)}`)
}

function rowClick(sectionKey, row) {
  const override = NAV_OVERRIDE[sectionKey]
  if (override) {
    const url = override(row)
    if (url) { router.push(url); return }
  }
  const dt = SECTION_LABELS[sectionKey]?.dt
  if (dt && row.name) openDoc(dt, row.name)
}

function fmt(value, key) {
  if (value == null || value === '') return '—'
  // UX-R11-G2-04: cột loại chứng từ (sổ kho của Lô…) hiện nhãn tiếng Việt, không "SC Stock Entry"
  if (/(^|_)(voucher_type|reference_doctype|against_voucher_type|ref_doctype)$/.test(key) && typeof value === 'string') return doctypeLabel(value)
  if (/_date$/.test(key)) return fmtDate(value)
  if (STATUS_KEYS.has(key) && typeof value === 'string') return statusLabel(value, key)
  // UX-V17-05: số lượng trước (balance_qty là tồn, không phải tiền)
  if (/qty/.test(key) && typeof value === 'number') return fmtNumber(value)
  // UX-V54-10: giấy báo nợ — số âm "còn nợ" là khoản giảm công nợ
  if (key === 'outstanding_amount' && typeof value === 'number' && value < 0) return `${fmtVND(-value)} (giảm công nợ)`
  if (/total|value|amount|cost|balance|pays/.test(key) && typeof value === 'number') {
    return fmtVND(value)
  }
  // UX-R10-G2-03: chỉ cột đánh dấu (is_/has_/…) mới hiện "Có"; số khác (SL, số dòng…) hiện số
  if (typeof value === 'number' && !/^(is|has|allow|needs|enabled|disabled|blocked)(_|$)/.test(key)) return fmtNumber(value)
  if (value === 1) return 'Có'
  if (value === 0) return '—'
  return value
}

// UX-V62-08: cột số chứng từ đầu tiên; trạng thái chứng từ (Nháp / Đã ghi sổ / Đã hủy) ở cột riêng, không đè cột KCS
function columnsFor(rows) {
  if (!rows.length) return []
  const skip = new Set(['name', 'doctype', 'parent', 'idx', 'creation', 'modified',
                          'modified_by', 'owner', 'docstatus'])
  const keys = Object.keys(rows[0]).filter(k => !skip.has(k)).slice(0, 5)
  const lead = 'name' in rows[0] ? ['name'] : []
  return [...lead, ...keys, ...('docstatus' in rows[0] ? ['docstatus'] : [])]
}
function colLabel(c) {
  if (c === 'name') return 'Số chứng từ'
  if (c === 'docstatus') return 'Chứng từ'
  if (c === 'relation') return 'Liên quan'  // HDND-C-09
  return fieldLabel(c)
}
// UX-LINKPEEK: số chứng từ và các ô tham chiếu (vật tư, lô, NCC, kho, chứng từ gốc) bấm được → panel xem nhanh;
// bấm phần còn lại của dòng vẫn mở thẳng chứng từ như trước
const KEY_DT = { item: 'SC Item', item_code: 'SC Item', batch: 'SC Batch', batch_no: 'SC Batch', supplier: 'SC Supplier',
  warehouse: 'SC Warehouse', from_warehouse: 'SC Warehouse', to_warehouse: 'SC Warehouse', department: 'SC Department',
  purchase_order: 'SC Purchase Order', material_request: 'SC Material Request', purchase_receipt: 'SC Purchase Receipt',
  framework_contract: 'Framework Contract' }
function peekDt(key, r, c) {
  const v = r[c]
  if (!v || typeof v !== 'string') return null
  let dt = c === 'name' ? SECTION_LABELS[key]?.dt : KEY_DT[c]
  if (c === 'voucher_no' && r.voucher_type) dt = r.voucher_type
  if (c === 'reference_name' && r.reference_doctype) dt = r.reference_doctype
  return canPeek(dt, v) ? dt : null
}
function cell(r, c) {
  // UX-V86-05: phiếu KCS không có bước ghi sổ — đã kết luận thì ghi "Đã kết luận (khóa)" thay vì "Nháp"
  if (c === 'docstatus' && r.docstatus === 0 && ['Accepted', 'Rejected', 'Conditional'].includes(r.overall_status)) return 'Đã kết luận (khóa)'
  if (c === 'docstatus') return ['Nháp', 'Đã ghi sổ', 'Đã hủy'][r.docstatus] || '—'
  return fmt(r[c], c)
}
</script>

<template>
  <div v-if="loading" class="text-sm text-sc-text-muted px-5 py-3">Đang tải tham chiếu...</div>
  <div v-else>
    <div v-for="(rows, key) in related" :key="key">
      <div v-if="Array.isArray(rows) && rows.length" class="sc-card mb-4 overflow-hidden">
        <div class="flex items-center gap-2 px-5 py-3 border-b border-sc-border">
          <Icon :name="SECTION_LABELS[key]?.icon || 'link'" :size="18" />
          <h3 class="font-semibold text-sc-navy">
            {{ SECTION_LABELS[key]?.title || key }}
            <span class="text-xs font-normal text-sc-text-muted ml-1">({{ rows.length }})</span>
          </h3>
        </div>
        <div class="overflow-x-auto">
          <table class="sc-table text-sm">
            <thead>
              <tr>
                <th v-for="c in columnsFor(rows)" :key="c">{{ colLabel(c) }}</th>
                <th v-if="SECTION_LABELS[key]?.dt" class="w-12"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(r, idx) in rows" :key="idx"
                :class="(NAV_OVERRIDE[key] || SECTION_LABELS[key]?.dt) ? 'cursor-pointer hover:bg-sc-bg' : ''"
                @click="rowClick(key, r)">
                <td v-for="c in columnsFor(rows)" :key="c"
                  :class="[typeof r[c] === 'number' ? 'font-mono text-right' : '',
                            c === 'name' ? 'font-mono text-xs' : '']">
                  <span v-if="c === 'docstatus' && r.docstatus === 2" class="text-sc-danger font-medium">Đã hủy</span>
                  <PeekLink v-else-if="peekDt(key, r, c)" :doctype="peekDt(key, r, c)" :name="r[c]" :label="cell(r, c)" />
                  <template v-else>{{ cell(r, c) }}</template>
                </td>
                <td v-if="SECTION_LABELS[key]?.dt && r.name" class="text-right">
                  <span class="text-sc-royal"><Icon name="arrow-right" :size="12" /></span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>
