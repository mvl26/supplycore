<script setup>
import { csvSafe } from '../utils.js'
import DateInput from '../components/DateInput.vue'
import { ref, computed, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { call, getList } from '../api'
import PageHeader from '../components/PageHeader.vue'
import Modal from '../components/Modal.vue'
import Icon from '../components/Icon.vue'
import { useToastStore } from '../stores/toast'
import { useAccessStore } from '../stores/access'
import { bhytOn } from '../features'
import { fmtNumber, fmtVNDShort, fmtDate, fmtVND , todayISO } from '../utils'

const router = useRouter()
const toast = useToastStore()

// === Tabs ===
const ALL_TABS = [
  { id: 'inventory', label: 'Tồn kho — giá trị', api: 'inventory_value_report' },
  { id: 'ap_aging',  label: 'Công nợ NCC (Aging)', api: 'ap_aging_report' },
  { id: 'period',    label: 'Chi phí vật tư kỳ',  api: 'period_cost_report' },
  { id: 'bhyt',      label: 'Quyết toán BHYT',     api: 'bhyt_settlement_report' },
]
// F01-BR05: không BHYT → ẩn báo cáo quyết toán BHYT
const _access = useAccessStore()
// UX-V36-07: vai chỉ có quyền Quyết toán BHYT (cán bộ BHYT) chỉ thấy tab BHYT
const TABS = computed(() => ALL_TABS.filter(t => (t.id !== 'bhyt' || bhytOn(_access))
  && (t.id === 'bhyt' || _access.canFeature('financial_reports'))))
const active = ref(_access.canFeature('financial_reports') && useRoute().query.tab !== 'bhyt' ? 'inventory' : 'bhyt')

// === Common filters ===
const today = todayISO()
const firstDayMonth = `${today.slice(0, 7)}-01`
const filters = ref({
  warehouse: '',
  item_group: '',
  supplier: '',
  department: '',
  bhyt_group: '',
  as_of_date: today,
  from_date: firstDayMonth,
  to_date: today,
})

// Suggestions
const whSuggestions = ref([])
const supSuggestions = ref([])
const deptSuggestions = ref([])

const loading = ref(false)
const data = ref(null)

// Drill-down
const drillOpen = ref(false)
const drillData = ref(null)

const API_PREFIX = 'supplycore.m8_accounting.api.financial_reports.'

async function loadSuggestions() {
  const [whs, sups, depts] = await Promise.all([
    getList('SC Warehouse', { fields: ['name'], filters: { is_group: 0, disabled: 0 }, limit: 200 }).catch(() => []),
    getList('SC Supplier', { fields: ['name', 'supplier_name'], filters: { disabled: 0 }, limit: 300 }).catch(() => []),
    getList('SC Department', { fields: ['name'], filters: { disabled: 0 }, limit: 100 }).catch(() => []),
  ])
  whSuggestions.value = whs
  supSuggestions.value = sups
  deptSuggestions.value = depts
}

async function runReport() {
  const tab = TABS.value.find(t => t.id === active.value)
  if (!tab) return
  loading.value = true
  data.value = null
  try {
    const args = {}
    if (active.value === 'inventory') {
      if (filters.value.warehouse) args.warehouse = filters.value.warehouse
      if (filters.value.item_group) args.item_group = filters.value.item_group
      if (filters.value.as_of_date) args.as_of_date = filters.value.as_of_date
    } else if (active.value === 'ap_aging') {
      if (filters.value.supplier) args.supplier = filters.value.supplier
      if (filters.value.as_of_date) args.as_of_date = filters.value.as_of_date
    } else if (active.value === 'period') {
      args.from_date = filters.value.from_date
      args.to_date = filters.value.to_date
      if (filters.value.item_group) args.item_group = filters.value.item_group
      if (filters.value.warehouse) args.warehouse = filters.value.warehouse
    } else if (active.value === 'bhyt') {
      args.from_date = filters.value.from_date
      args.to_date = filters.value.to_date
      if (filters.value.department) args.department = filters.value.department
      if (filters.value.bhyt_group) args.bhyt_group = filters.value.bhyt_group
    }
    data.value = await call(API_PREFIX + tab.api, args)
  } catch (e) {
    toast.error(`Lỗi báo cáo: ${e.message}`)
  } finally {
    loading.value = false
  }
}

function setTab(id) {
  active.value = id
  data.value = null
}

// === Drill-down vào voucher ===
async function drillVoucher(vt, vn) {
  if (!vn) return
  try {
    drillData.value = await call(API_PREFIX + 'get_voucher_details',
      { voucher_type: vt, voucher_no: vn })
    drillOpen.value = true
  } catch (e) {
    toast.error(`Drill-down lỗi: ${e.message}`)
  }
}

function goToDoc(dt, name) {
  router.push(`/doc/${encodeURIComponent(dt)}/${encodeURIComponent(name)}`)
}

// === Export CSV ===
const CSV_LABELS = {
  name: 'Số chứng từ', supplier: 'Mã NCC', supplier_name: 'Nhà cung cấp', supplier_invoice_no: 'Số HĐ NCC',
  invoice_date: 'Ngày HĐ', posting_date: 'Ngày ghi sổ', due_date: 'Ngày đến hạn', grand_total: 'Tổng', paid_amount: 'Đã trả',
  outstanding_amount: 'Còn lại', bucket: 'Nhóm tuổi nợ', days_overdue: 'Quá hạn (ngày)', overdue_days: 'Quá hạn (ngày)',
  item: 'Mã VT', item_code: 'Mã VT', item_name: 'Tên vật tư', item_group: 'Nhóm vật tư', warehouse: 'Kho', batch: 'Lô',
  qty: 'SL', valuation_rate: 'Đơn giá BQ', avg_rate: 'Đơn giá BQ', value: 'Giá trị', stock_value: 'Giá trị',
  expiry_date: 'Hạn dùng', loose: 'Không rõ lô',
  patient_count: 'Số lượt khám', total_bhyt_covered: 'BHYT trả', total_ceiling_overage: 'Vượt trần',  // UX-V36-11
  item_group_name: 'Nhóm vật tư',  // UX-V35-12
  pi_count: 'Số PI', total_qty: 'Tổng SL', subtotal: 'Thành tiền', pct: '% tổng', percent: '% tổng',
  bhyt_group: 'Nhóm BHYT', ward: 'Khoa', department: 'Khoa', pd_count: 'Số PD', encounter_count: 'Số lượt khám',
  visit_count: 'Số lượt khám', total_cost: 'Tổng CP', total_bhyt_pays: 'BHYT trả', bhyt_pays: 'BHYT trả',
  total_patient_pays: 'BN trả', patient_pays: 'BN trả', over_ceiling: 'Vượt trần', total_over_ceiling: 'Vượt trần',
  uom: 'ĐVT', status: 'Trạng thái',
}
// UX-V51-03: % theo nhóm làm tròn 0,1 mà vẫn cộng đủ 100 (phần dư dồn cho dòng có phần lẻ lớn nhất)
const pctRows = computed(() => {
  const rows = data.value?.by_item_group || []
  const tot = rows.reduce((a, r) => a + Number(r.subtotal || 0), 0)
  if (!tot) return rows.map(() => 0)
  const raw = rows.map(r => Number(r.subtotal || 0) / tot * 1000)
  const fl = raw.map(Math.floor)
  let left = 1000 - fl.reduce((a, b) => a + b, 0)
  raw.map((v, i) => [v - fl[i], i]).sort((a, b) => b[0] - a[0]).forEach(([, i]) => { if (left > 0) { fl[i]++; left-- } })
  return fl.map(v => v / 10)
})
const BUCKET_LABELS = { current: 'Chưa đến hạn', '0_30': '1–30 ngày', '31_60': '31–60 ngày', '61_90': '61–90 ngày', over_90: '> 90 ngày', unapplied: 'Ứng trước / chưa phân bổ' }  // UX-V31-D20-02
function csvValue(k, v) {
  if (k === 'bucket') return BUCKET_LABELS[v] || v
  if (k === 'bhyt_group' && v === 'NoBHYT') return 'Không BHYT'
  if (k === 'loose') return v ? 'Có' : ''
  return v
}
function exportCsv() {
  if (!data.value) return
  let rows = data.value.rows || data.value.by_item_group || []
  if (!rows.length) {
    toast.warning('Không có dữ liệu để xuất')
    return
  }
  const keys = Object.keys(rows[0])
  // UX-V34-09: tiêu đề và giá trị tiếng Việt như trên màn hình
  const csv = [
    keys.map(k => CSV_LABELS[k] || k).join(','),
    ...rows.map(r => keys.map(k => {
      const v = csvValue(k, r[k])
      if (v == null) return ''
      const s = String(csvSafe(v)).replace(/"/g, '""')  // UX-V31-D19-01
      return /[",\n]/.test(s) ? `"${s}"` : s
    }).join(',')),
  ].join('\n')
  const blob = new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `bao-cao-${active.value}-${today}.csv`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

// === Computed views ===
const apBuckets = computed(() => {
  if (active.value !== 'ap_aging' || !data.value) return null
  const b = data.value.buckets || {}
  const labels = {
    current: 'Chưa đến hạn',
    '0_30':  '1–30 ngày',
    '31_60': '31–60 ngày',
    '61_90': '61–90 ngày',
    over_90: '> 90 ngày',
    unapplied: 'Ứng trước / chưa phân bổ',  // UX-V31-D20-02
  }
  return Object.entries(b).map(([k, v]) => ({
    key: k, label: labels[k] || k, amount: v,
  }))
})

const bucketCls = {
  current: 'bg-green-50 border-green-200',
  '0_30':  'bg-blue-50 border-blue-200',
  '31_60': 'bg-amber-50 border-amber-200',
  '61_90': 'bg-orange-50 border-orange-200',
  over_90: 'bg-red-50 border-red-200',
  unapplied: 'bg-slate-50 border-slate-200',
}

onMounted(() => { loadSuggestions(); runReport() })  // UX-V13-05: mở trang là có số
</script>

<template>
  <PageHeader title="Báo cáo tài chính" icon="bar-chart"
    subtitle="Tồn kho theo giá trị, công nợ NCC theo tuổi nợ, chi phí vật tư theo kỳ, quyết toán BHYT — bấm số chứng từ (bảng công nợ) để xem chi tiết">
    <template #actions>
      <button @click="runReport" :disabled="loading"
        class="sc-btn-primary text-sm disabled:opacity-50">
        <Icon v-if="!loading" name="play" :size="14" />
        {{ loading ? 'Đang tải...' : 'Chạy báo cáo' }}
      </button>
      <button @click="exportCsv" :disabled="!data"
        class="sc-btn-secondary text-sm disabled:opacity-50">
        <Icon name="download" :size="14" /> Xuất CSV
      </button>
    </template>
  </PageHeader>

  <!-- Tabs -->
  <div class="sc-card mb-4 overflow-hidden">
    <div class="flex flex-wrap">
      <button v-for="t in TABS" :key="t.id"
        @click="setTab(t.id)"
        class="px-4 py-3 text-sm font-medium border-b-2 transition"
        :class="active === t.id
          ? 'border-sc-royal text-sc-navy bg-sc-bg'
          : 'border-transparent text-sc-text-muted hover:text-sc-navy hover:bg-sc-bg'">
        {{ t.label }}
      </button>
    </div>
  </div>

  <!-- Filters per tab -->
  <div class="sc-card p-4 mb-4">
    <div v-if="active === 'inventory'" class="grid grid-cols-1 md:grid-cols-3 gap-3">
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Kho</label>
        <select v-model="filters.warehouse" class="sc-input">
          <option value="">— Tất cả —</option>
          <option v-for="w in whSuggestions" :key="w.name" :value="w.name">{{ w.name }}</option>
        </select>
      </div>
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Nhóm vật tư</label>
        <input v-model="filters.item_group" class="sc-input" placeholder="Mã nhóm VT" />
      </div>
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Tại ngày</label>
        <DateInput v-model="filters.as_of_date" input-class="sc-input" />
      </div>
    </div>
    <div v-else-if="active === 'ap_aging'" class="grid grid-cols-1 md:grid-cols-3 gap-3">
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Nhà cung cấp</label>
        <select v-model="filters.supplier" class="sc-input">
          <option value="">— Tất cả —</option>
          <option v-for="s in supSuggestions" :key="s.name" :value="s.name">
            {{ s.name }} · {{ s.supplier_name }}
          </option>
        </select>
      </div>
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Tại ngày</label>
        <DateInput v-model="filters.as_of_date" input-class="sc-input" />
      </div>
    </div>
    <div v-else-if="active === 'period'" class="grid grid-cols-1 md:grid-cols-4 gap-3">
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Từ ngày <span class="text-red-500">*</span></label>
        <DateInput v-model="filters.from_date" input-class="sc-input" />
      </div>
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Đến ngày <span class="text-red-500">*</span></label>
        <DateInput v-model="filters.to_date" input-class="sc-input" />
      </div>
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Nhóm vật tư</label>
        <input v-model="filters.item_group" class="sc-input" placeholder="Mã nhóm" />
      </div>
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Kho</label>
        <select v-model="filters.warehouse" class="sc-input">
          <option value="">— Tất cả —</option>
          <option v-for="w in whSuggestions" :key="w.name" :value="w.name">{{ w.name }}</option>
        </select>
      </div>
    </div>
    <div v-else-if="active === 'bhyt'" class="grid grid-cols-1 md:grid-cols-4 gap-3">
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Từ ngày <span class="text-red-500">*</span></label>
        <DateInput v-model="filters.from_date" input-class="sc-input" />
      </div>
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Đến ngày <span class="text-red-500">*</span></label>
        <DateInput v-model="filters.to_date" input-class="sc-input" />
      </div>
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Khoa phòng</label>
        <select v-model="filters.department" class="sc-input">
          <option value="">— Tất cả —</option>
          <option v-for="d in deptSuggestions" :key="d.name" :value="d.name">{{ d.name }}</option>
        </select>
      </div>
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Nhóm BHYT (N01-N09)</label>
        <input v-model="filters.bhyt_group" class="sc-input" placeholder="VD: N01" />
      </div>
    </div>
  </div>

  <!-- Period finalization warning -->
  <div v-if="data && (data.period_finalized === false)"
    class="sc-card p-3 mb-4 bg-amber-50 border-amber-200">
    <div class="flex items-start gap-2">
      <span class="text-amber-700"><Icon name="alert-triangle" :size="18" /></span>
      <div class="text-sm text-amber-900 flex-1">
        <strong>Kỳ chưa khóa sổ</strong>
        — vẫn còn chứng từ <em>Nháp</em> trong kỳ. Số liệu có thể thay đổi:
        <span v-if="data.pending_drafts">
          PI nháp = <strong>{{ data.pending_drafts.purchase_invoice || 0 }}</strong>,
          PE nháp = <strong>{{ data.pending_drafts.payment_entry || 0 }}</strong>,
          PD nháp = <strong>{{ data.pending_drafts.patient_dispensing || 0 }}</strong>
        </span>
      </div>
    </div>
  </div>

  <!-- Results -->
  <div v-if="loading" class="sc-card p-10 text-center text-sc-text-muted">Đang tải dữ liệu báo cáo...</div>
  <div v-else-if="!data" class="sc-card p-10 text-center text-sc-text-muted">
    Bấm <strong>Chạy báo cáo</strong> để xem kết quả
  </div>

  <!-- TAB 1: Inventory Value -->
  <div v-else-if="active === 'inventory'" class="space-y-4">
    <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
      <div class="sc-card p-4">
        <div class="text-xs text-sc-text-muted">Số dòng</div>
        <div class="text-2xl font-bold text-sc-navy mt-1">{{ data.rows.length.toLocaleString('vi-VN') }}</div>
      </div>
      <div class="sc-card p-4">
        <div class="text-xs text-sc-text-muted">Tổng SL</div>
        <div class="text-2xl font-bold font-mono text-sc-navy mt-1">{{ fmtNumber(data.total_qty) }}</div>
      </div>
      <div class="sc-card p-4">
        <div class="text-xs text-sc-text-muted">Giá trị tồn (VND)</div>
        <div class="text-2xl font-bold font-mono text-sc-success mt-1">{{ fmtVNDShort(data.total_value) }}</div>
      </div>
    </div>
    <!-- UX-V35-02: dòng SL đã hết nhưng sổ còn giá trị (dữ liệu cũ xuất lệch giá) — nêu riêng để kế toán lập điều chỉnh -->
    <div v-if="data.residual_rows?.length" class="sc-card border-l-4 border-sc-warning bg-amber-50 p-4 text-sm">
      <div class="font-medium text-amber-900">Chênh lệch giá trị ở dòng đã hết hàng: {{ fmtVND(data.residual_value) }}</div>
      <div class="text-sc-text-muted mt-1">Các vật tư dưới đây số lượng tồn bằng 0 nhưng sổ kho còn giá trị (xuất trước đây với đơn giá khác giá nhập).
        Không tính vào giá trị tồn ở trên; kế toán lập bút toán điều chỉnh giá vốn. Từ nay xuất hết hàng thì giá trị về 0.</div>
      <ul class="mt-2 list-disc pl-5">
        <li v-for="(r, i) in data.residual_rows" :key="i">{{ r.item_name || r.item }} — {{ r.warehouse }}: {{ fmtVND(r.value) }}</li>
      </ul>
    </div>
    <div class="sc-card overflow-hidden">
      <div class="overflow-x-auto">
        <table class="sc-table">
          <thead>
            <tr>
              <th>Mã VT</th><th>Tên</th><th>Nhóm</th><th>Kho</th><th>Lô</th>
              <th class="text-right">SL</th><th class="text-right">Đơn giá BQ</th>
              <th class="text-right">Giá trị</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(r, idx) in data.rows" :key="idx"
              class="hover:bg-sc-bg cursor-pointer"
              @click="goToDoc('SC Item', r.item)">
              <td class="font-mono text-xs">{{ r.item }}</td>
              <td>{{ r.item_name }}</td>
              <td>{{ r.item_group }}</td>
              <td>{{ r.warehouse }}</td>
              <td class="font-mono text-xs">{{ r.batch || '—' }}</td>
              <td class="text-right font-mono">{{ fmtNumber(r.qty) }}</td>
              <td class="text-right font-mono">{{ fmtVND(r.avg_rate) }}</td>
              <td class="text-right font-mono font-semibold" :title="fmtVND(r.value)">{{ fmtVND(r.value) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <!-- TAB 2: AP Aging -->
  <div v-else-if="active === 'ap_aging'" class="space-y-4">
    <div class="grid grid-cols-2 md:grid-cols-5 gap-3" v-if="apBuckets">
      <div v-for="b in apBuckets" :key="b.key"
        :class="['sc-card p-3 border-2', bucketCls[b.key] || '']">
        <div class="text-xs text-sc-text-muted">{{ b.label }}</div>
        <div class="text-lg font-bold font-mono mt-1">{{ fmtVNDShort(b.amount) }}</div>
      </div>
    </div>
    <div class="sc-card p-3 text-sm">
      Tổng công nợ còn phải trả: <strong class="font-mono text-sc-danger">{{ fmtVND(data.total_outstanding) }}</strong>
      tại ngày {{ fmtDate(data.as_of_date) }}
    </div>
    <div class="sc-card overflow-hidden">
      <div class="overflow-x-auto">
        <table class="sc-table">
          <thead>
            <tr>
              <th>PI</th><th>NCC</th><th>Số HĐ NCC</th>
              <th>Ngày HĐ</th><th>Ngày đến hạn</th>
              <th class="text-right">Tổng</th>
              <th class="text-right">Đã trả</th>
              <th class="text-right">Còn lại</th>
              <th>Nhóm tuổi nợ</th>
              <th class="text-right">Quá hạn (ngày)</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in data.rows" :key="r.name || ('adv-' + r.supplier)"
              class="hover:bg-sc-bg cursor-pointer">
              <!-- UX-R5-G3-03: dòng tạm ứng chưa khấu trừ (không có chứng từ hóa đơn) -->
              <td v-if="r.is_advance" class="text-xs italic text-sc-text-muted">{{ r.description }}</td>
              <td v-else class="font-mono text-xs" @click.stop="drillVoucher('SC Purchase Invoice', r.name)">
                <span class="text-sc-royal hover:underline">{{ r.name }}</span>
              </td>
              <td>{{ r.supplier_name }}</td>
              <td class="font-mono text-xs">{{ r.supplier_invoice_no }}</td>
              <td>{{ fmtDate(r.invoice_date) }}</td>
              <td>{{ fmtDate(r.due_date) }}</td>
              <td class="text-right font-mono">{{ fmtVND(r.grand_total) }}</td>
              <td class="text-right font-mono">{{ fmtVND(r.paid_amount) }}</td>
              <td class="text-right font-mono font-semibold text-sc-danger">{{ fmtVND(r.outstanding_amount) }}</td>
              <td>
                <span class="text-xs px-2 py-0.5 rounded"
                  :class="bucketCls[r.bucket] || ''">{{ BUCKET_LABELS[r.bucket] || r.bucket }}</span>
              </td>
              <td class="text-right font-mono"
                :class="r.days_overdue > 60 ? 'text-sc-danger font-bold' : ''">
                {{ r.days_overdue > 0 ? r.days_overdue : '—' }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <!-- TAB 3: Period Cost -->
  <div v-else-if="active === 'period'" class="space-y-4">
    <div class="sc-card p-4">
      <div class="text-xs text-sc-text-muted">Chi phí vật tư kỳ {{ fmtDate(data.from_date) }} → {{ fmtDate(data.to_date) }}</div>
      <div class="text-3xl font-bold font-mono text-sc-navy mt-2">{{ fmtVND(data.net_total ?? data.total_cost) }}</div>
      <div class="text-xs text-sc-text-muted mt-1">Tiền hàng chưa VAT<template v-if="data.vat_total != null"> · VAT {{ fmtVND(data.vat_total) }} · Tổng gồm VAT {{ fmtVND(data.total_cost) }}</template></div>
    </div>
    <div class="sc-card overflow-hidden">
      <div class="overflow-x-auto">
        <table class="sc-table">
          <thead>
            <tr>
              <th>Nhóm vật tư</th>
              <th class="text-right">Số PI</th>
              <th class="text-right">Tổng SL</th>
              <th class="text-right">Thành tiền (chưa VAT)</th>
              <th class="text-right">% tổng</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(r, idx) in data.by_item_group" :key="idx" class="hover:bg-sc-bg">
              <td class="font-medium">{{ r.item_group }}</td>
              <td class="text-right font-mono">{{ r.pi_count }}</td>
              <td class="text-right font-mono">{{ fmtNumber(r.total_qty) }}</td>
              <td class="text-right font-mono font-semibold">{{ fmtVND(r.subtotal) }}</td>
              <td class="text-right font-mono">
                {{ (pctRows[idx] ?? 0).toFixed(1).replace('.', ',') }}%
              </td>
            </tr>
          </tbody>
          <tfoot v-if="data.by_item_group?.length">
            <tr class="font-semibold">
              <td>Tổng</td><td></td><td></td>
              <td class="text-right font-mono">{{ fmtVND(data.net_total ?? 0) }}</td>
              <td class="text-right font-mono">100,0%</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  </div>

  <!-- TAB 4: BHYT Settlement -->
  <div v-else-if="active === 'bhyt'" class="space-y-4">
    <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
      <div class="sc-card p-4">
        <div class="text-xs text-sc-text-muted">Tổng chi phí</div>
        <div class="text-xl font-bold font-mono text-sc-navy">{{ fmtVND(data.summary.total_cost) }}</div>
      </div>
      <div class="sc-card p-4 bg-green-50">
        <div class="text-xs text-sc-text-muted">BHYT chi trả</div>
        <div class="text-xl font-bold font-mono text-green-700">{{ fmtVND(data.summary.total_bhyt_covered) }}</div>
      </div>
      <div class="sc-card p-4 bg-amber-50">
        <div class="text-xs text-sc-text-muted">BN tự trả</div>
        <div class="text-xl font-bold font-mono text-amber-700">{{ fmtVND(data.summary.total_patient_pays) }}</div>
      </div>
      <div class="sc-card p-4 bg-red-50">
        <div class="text-xs text-sc-text-muted">Vượt trần</div>
        <div class="text-xl font-bold font-mono text-red-700">{{ fmtVND(data.summary.total_ceiling_overage) }}</div>
      </div>
    </div>
    <div class="sc-card overflow-hidden">
      <div class="overflow-x-auto">
        <table class="sc-table">
          <thead>
            <tr>
              <th>Nhóm BHYT</th><th>Khoa</th>
              <th class="text-right">Số PD</th>
              <th class="text-right">Số lượt khám</th>
              <th class="text-right">Tổng SL</th>
              <th class="text-right">Tổng CP</th>
              <th class="text-right">BHYT trả</th>
              <th class="text-right">BN trả</th>
              <th class="text-right">Vượt trần</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(r, idx) in data.rows" :key="idx" class="hover:bg-sc-bg">
              <td class="font-medium">{{ r.bhyt_group === 'NoBHYT' ? 'Không BHYT' : r.bhyt_group }}</td>
              <td>{{ r.ward }}</td>
              <td class="text-right font-mono">{{ r.pd_count }}</td>
              <td class="text-right font-mono">{{ r.patient_count }}</td>
              <td class="text-right font-mono">{{ fmtNumber(r.total_qty) }}</td>
              <td class="text-right font-mono font-semibold">{{ fmtVND(r.total_cost) }}</td>
              <td class="text-right font-mono text-green-700">{{ fmtVND(r.total_bhyt_covered) }}</td>
              <td class="text-right font-mono text-amber-700">{{ fmtVND(r.total_patient_pays) }}</td>
              <td class="text-right font-mono text-red-700">{{ fmtVND(r.total_ceiling_overage) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <!-- Drill-down modal -->
  <Modal :open="drillOpen" :title="drillData ? `Chứng từ: ${drillData.doctype} · ${drillData.name}` : ''"
    size="lg" @close="drillOpen = false">
    <div v-if="drillData" class="space-y-3 text-sm">
      <div v-if="drillData.exists === false" class="text-sc-danger">
        Chứng từ không tồn tại.
      </div>
      <template v-else>
        <div class="bg-sc-bg p-3 rounded">
          <div class="font-semibold mb-2">Header</div>
          <div class="grid grid-cols-2 gap-2 text-xs">
            <template v-for="(v, k) in drillData.header" :key="k">
              <div v-if="v != null && v !== ''" class="contents">
                <span class="text-sc-text-muted">{{ k }}:</span>
                <span class="font-mono break-all">{{ v }}</span>
              </div>
            </template>
          </div>
        </div>
        <div v-for="t in drillData.items" :key="t.table">
          <div class="font-semibold mb-1">{{ t.options }} ({{ t.rows.length }} dòng)</div>
          <div v-if="t.rows.length" class="overflow-x-auto bg-white border rounded">
            <table class="text-xs">
              <thead class="bg-sc-bg">
                <tr>
                  <th v-for="k in Object.keys(t.rows[0])" :key="k"
                    class="px-2 py-1 text-left whitespace-nowrap">{{ k }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, i) in t.rows.slice(0, 50)" :key="i" class="border-t">
                  <td v-for="k in Object.keys(row)" :key="k"
                    class="px-2 py-1 whitespace-nowrap">{{ row[k] }}</td>
                </tr>
              </tbody>
            </table>
            <div v-if="t.rows.length > 50" class="text-xs text-sc-text-muted p-2">
              + {{ t.rows.length - 50 }} dòng khác (rút gọn)
            </div>
          </div>
        </div>
        <button @click="goToDoc(drillData.doctype, drillData.name); drillOpen = false"
          class="sc-btn-primary text-sm">Mở chứng từ <Icon name="arrow-right" :size="14" /></button>
      </template>
    </div>
  </Modal>
</template>
