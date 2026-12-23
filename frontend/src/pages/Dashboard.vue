<script setup>
import { csvSafe, fmtShort as _fmtShort, fmtMonth } from '../utils.js'
import { roleLabel } from '../i18n'
import { groupWarehouses } from '../utils'
import { ref, onMounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { call, getList } from '../api'
import { statusLabel } from '../modules'
import KpiCard from '../components/KpiCard.vue'
import DeptCostCard from '../components/DeptCostCard.vue'
import AbcCard from '../components/AbcCard.vue'
import PageHeader from '../components/PageHeader.vue'
import Modal from '../components/Modal.vue'
import Icon from '../components/Icon.vue'
import { useAuthStore } from '../stores/auth'
import { useAccessStore } from '../stores/access'
import { useToastStore } from '../stores/toast'
import { PERSONA_WIDGETS, PERSONA_QUICK_ACTIONS } from '../personas'
import { WORKSPACES, canSeeWorkspace } from '../workspaces'
import { Line } from 'vue-chartjs'
import {
  Chart as ChartJS, Title, Tooltip, Legend, LineElement, PointElement,
  CategoryScale, LinearScale, Filler,
} from 'chart.js'

ChartJS.register(Title, Tooltip, Legend, LineElement, PointElement,
  CategoryScale, LinearScale, Filler)

const router = useRouter()
const toast = useToastStore()
const auth = useAuthStore()
const access = useAccessStore()
const loading = ref(true)
const dashboard = ref(null)
const trend = ref([])
const period = ref('this_month')
const warehouse = ref('')
const department = ref('')
const roleView = ref('')   // '' = follow active persona; non-empty = manual override
const lastRefresh = ref(null)
const whOptions = ref([])
const deptOptions = ref([])
const pdfOpen = ref(false)
const pdfData = ref(null)

// Persona drives default widget set + quick actions. Manual roleView override
// (the dropdown) still wins if set — used for ad-hoc comparison views.
const persona = computed(() => access.activePersona)
// UX-P07: persona "admin" gồm cả Giám đốc — chỉ ghi "Quản trị Hệ thống" khi thật sự có vai trò quản trị
const myRoleLabel = computed(() => (persona.value?.id === 'admin' && !(auth.user.roles || []).includes('System Manager'))
  ? roleLabel(auth.primaryRole) : (persona.value?.name || roleLabel(persona.value?.role)))
const quickActions = computed(() => PERSONA_QUICK_ACTIONS[persona.value?.id] || [])

// Legacy Frappe-role → widget map kept for the manual override dropdown.
const ROLE_WIDGETS = {
  'SupplyCore Executive': ['stock_value','monthly_cost','ap_outstanding','pending_pos',
                            'expiring_soon','low_stock_items','contract_expiring_30d','po_overdue_count'],
  'SupplyCore Manager': ['stock_value','monthly_cost','pending_pos',
                         'expiring_soon','low_stock_items','contract_expiring_30d','po_overdue_count'],
  'SupplyCore Accountant': ['monthly_cost','ap_outstanding','pending_pos'],
  // UX-R9-G4-02: Kế toán trưởng
  'SupplyCore Chief Accountant': ['stock_value','monthly_cost','ap_outstanding','pending_pos','contract_expiring_30d'],
  'SupplyCore Storekeeper': ['stock_value','expiring_soon','low_stock_items'],
  'Pharmacy Officer': ['monthly_cost','expiring_soon'],
}

const visibleKpiKeys = computed(() => {
  // Manual dropdown override wins.
  // UX-R9-G4-02: vai chưa có bộ thẻ riêng ở đây → theo danh sách máy chủ trả (không ẩn hết)
  if (roleView.value) return ROLE_WIDGETS[roleView.value] ? new Set(ROLE_WIDGETS[roleView.value]) : null
  // Default: persona's widget set. null = show all (admin/lan).
  const w = PERSONA_WIDGETS[persona.value?.id]
  if (w === null || w === undefined) return null
  const set = new Set(w)
  // UX-R9-G4-02: Kế toán trưởng (persona "phong") xem thêm giá trị tồn, hợp đồng sắp hết hạn
  if ((auth.user?.roles || []).map(x => x.role || x).includes('SupplyCore Chief Accountant'))
    ROLE_WIDGETS['SupplyCore Chief Accountant'].forEach(k => set.add(k))
  return set
})

// Hero (giao diện Medcons): 4 chỉ số chính; các chỉ số còn lại hiện ở lưới bên dưới
const HERO_KPIS = ['stock_value', 'expiring_soon', 'pending_pos', 'contract_expiring_30d']
const heroKpis = computed(() => HERO_KPIS.filter(showKpi))
// UX-V25-02: ghi đúng vai trò của người dùng (tên tiếng Việt), không lấy tên "persona" gần đúng
const ROLE_ORDER = ['SupplyCore Executive', 'SupplyCore Manager', 'SupplyCore Chief Accountant', 'SupplyCore Accountant',
  'SupplyCore Purchaser', 'SupplyCore Tender Officer', 'SupplyCore Storekeeper', 'Warehouse Officer', 'QC Officer',
  'Pharmacy Officer', 'BHYT Officer', 'SupplyCore Chemical Safety', 'SupplyCore Item Master', 'SupplyCore Auditor',
  'SupplyCore Council Member', 'SupplyCore Ward Staff', 'Department Requester', 'SupplyCore User']
const myRoleText = computed(() => {
  const rs = (auth.user?.roles || []).map(x => x.role || x)
  if (rs.includes('System Manager') || auth.user?.name === 'Administrator') return 'Quản trị hệ thống'
  const mine = ROLE_ORDER.filter(r => rs.includes(r))
  return mine.length ? mine.slice(0, 2).map(roleLabel).join(', ') : 'Điều hành chung'
})
const ROLE_VIEW_LABEL = { 'SupplyCore Executive': 'Xem đầy đủ (Giám đốc)', 'SupplyCore Manager': 'Vai trò Quản lý',
  'SupplyCore Accountant': 'Vai trò Kế toán', 'SupplyCore Chief Accountant': 'Vai trò Kế toán trưởng',
  'SupplyCore Purchaser': 'Vai trò Mua sắm', 'SupplyCore Auditor': 'Vai trò Kiểm soát nội bộ',
  'Warehouse Officer': 'Vai trò Nhân viên kho', 'SupplyCore Tender Officer': 'Vai trò Đấu thầu',
  'SupplyCore Storekeeper': 'Vai trò Thủ kho', 'Pharmacy Officer': 'Vai trò Dược sĩ' }
const roleOptions = computed(() => (dashboard.value?.role_options || []).map(v => ({ v, t: ROLE_VIEW_LABEL[v] || v })))
const greeting = computed(() => {
  const h = new Date().getHours()
  // UX-P07: dùng họ tên đầy đủ (bỏ phần trong ngoặc) — lấy chữ cuối làm "(UX)", "trưởng" với tài khoản chức danh
  const name = (auth.user.full_name || auth.user.name || '').replace(/\([^)]*\)/g, '').trim()
  // UX-V20-07: 11:13 vẫn là buổi sáng (sáng đến 11:59, trưa 12–13, chiều 13–18)
  return `${h < 12 ? 'Chào buổi sáng' : h < 13 ? 'Chào buổi trưa' : h < 18 ? 'Chào buổi chiều' : 'Chào buổi tối'}${name ? ', ' + name : ''}`
})
const today = new Date().toLocaleDateString('vi-VN', { weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric' })
const workspaces = computed(() => WORKSPACES.filter(w => canSeeWorkspace(access, w)))

function showKpi(key) {
  // UX-V30-02: máy chủ chỉ trả chỉ số vai trò được xem — chỉ số không có trong dữ liệu thì ẩn
  if (dashboard.value?.kpis && !(key in dashboard.value.kpis)) return false
  if (!visibleKpiKeys.value) return true
  return visibleKpiKeys.value.has(key)
}

async function load(force = 0) {
  loading.value = true
  try {
    dashboard.value = await call('supplycore.api.kpi.get_executive_dashboard', {
      period: period.value,
      warehouse: warehouse.value || null,
      department: department.value || null,
      force_refresh: force,
    })
    trend.value = await call('supplycore.api.kpi.get_monthly_cost_trend', { months: 12 })
    lastRefresh.value = new Date().toLocaleTimeString('vi-VN')
  } catch (e) {
    toast.error(`Lỗi: ${e.message}`)
  } finally {
    loading.value = false
  }
}

async function loadOptions() {
  const [whs, depts] = await Promise.all([
    // UX-R3-G2-09: vai không có quyền đọc danh mục (vd tài khoản tích hợp) — không gọi, tránh lỗi 403
    access.canDoctype('SC Warehouse') ? getList('SC Warehouse', { fields: ['name', 'sc_is_usable', 'sc_parent_store', 'sc_warehouse_role'], filters: { is_group: 0, disabled: 0 }, limit: 300 }).catch(() => []) : Promise.resolve([]),
    access.canDoctype('SC Department') ? getList('SC Department', { fields: ['name'], filters: { disabled: 0 }, limit: 100 }).catch(() => []) : Promise.resolve([]),
  ])
  whOptions.value = groupWarehouses(whs)
  deptOptions.value = depts
  // Default behaviour: follow active persona — leave roleView empty.
}

async function exportPdfData() {
  try {
    pdfData.value = await call('supplycore.api.kpi.get_dashboard_snapshot_pdf_data', {
      period: period.value, warehouse: warehouse.value || null,
    })
    pdfOpen.value = true
  } catch (e) {
    toast.error(`Lỗi xuất PDF: ${e.message}`)
  }
}

function printSnapshot() {
  window.print()
}

onMounted(async () => {
  await loadOptions()
  load(1)
})

const fmtVND = (v) => new Intl.NumberFormat('vi-VN', {
  style: 'currency', currency: 'VND', maximumFractionDigits: 0,
}).format(Number(v) || 0)

// UX-R6-R6-G4-06: dùng hàm rút gọn chung (dấu phẩy thập phân kiểu Việt: 144,4 tr) thay bản riêng dùng toFixed
const fmtShort = _fmtShort

const chartData = computed(() => ({
  labels: trend.value.map(r => fmtMonth(r.month)),  // UX-R10-G4-09: trục tháng mm/yyyy
  datasets: [{
    label: 'Chi phí mua (VND)',
    data: trend.value.map(r => r.cost),
    borderColor: '#0b7468',
    backgroundColor: 'rgba(11, 116, 104, 0.1)',
    fill: true, tension: 0.3,
    pointRadius: 4, pointBackgroundColor: '#333e48',
  }],
}))

const chartOptions = {
  responsive: true, maintainAspectRatio: false,
  plugins: { legend: { display: false }, tooltip: {
    callbacks: { label: (ctx) => fmtVND(ctx.parsed.y) },
  }},
  scales: { y: { beginAtZero: true, ticks: { callback: (v) => fmtShort(v) } } },
}

const severityColor = (sev) => ({
  Critical: 'sc-badge-critical', Warning: 'sc-badge-warning', Info: 'sc-badge-info',
}[sev] || 'sc-badge-neutral')

// Internal navigation routes for drill-down
// UX-V46-03: mở danh sách lọc đúng điều kiện của thẻ (số bản ghi = số trên thẻ)
const _d = (n) => { const x = new Date(); x.setDate(x.getDate() + n); return x.toISOString().slice(0, 10) }
const _lst = (dt, f, fl) => `/list/${dt}?f=${encodeURIComponent(JSON.stringify(f))}&fl=${encodeURIComponent(fl)}`
const OPEN_PO = ['Approved', 'Sent to Supplier', 'Partially Received']
const drillTo = {
  stock_value: '/stock-balance',
  monthly_cost: '/list/SC Purchase Invoice',
  // UX-R10-G4-03: cùng điều kiện máy chủ (≠ 0, gồm giấy báo nợ / có dư âm) — cộng ra đúng số thẻ = số dư 331
  ap_outstanding: _lst('SC Purchase Invoice', [['docstatus', '=', 1], ['outstanding_amount', '!=', 0]], 'hóa đơn / giấy báo còn dư công nợ'),
  pending_pos: _lst('SC Purchase Order', [['docstatus', '=', 1], ['status', 'in', OPEN_PO]], 'đơn mua đang chờ giao'),
  expiring_soon: '/stock-reports?tab=expiry&days=30',
  low_stock_items: _lst('SC Alert', [['resolved', '=', 0], ['alert_type', '=', 'low_stock']], 'vật tư dưới tồn an toàn'),
  contract_expiring_30d: _lst('Framework Contract', [['status', '=', 'Active'], ['valid_to', 'between', [_d(0), _d(30)]]], 'hợp đồng hết hạn trong 30 ngày'),
  po_overdue_count: _lst('SC Purchase Order', [['docstatus', '=', 1], ['status', 'in', OPEN_PO], ['schedule_date', '<', _d(0)]], 'đơn mua quá hạn giao'),
}

// UX-V31-D23-04: chi phí mua lọc đúng kỳ đang xem; tồn thấp mở đúng danh sách vật tư đã đếm (tính trực tiếp)
function gotoDrill(key) {
  const d = dashboard.value || {}
  if (key === 'monthly_cost' && d.period?.from) {
    return router.push(_lst('SC Purchase Invoice', [['docstatus', '=', 1], ['invoice_date', 'between', [d.period.from, d.period.to]]], 'hóa đơn mua trong kỳ'))
  }
  if (key === 'low_stock_items' && Array.isArray(d.low_stock_item_codes)) {
    return router.push(_lst('SC Item', [['name', 'in', d.low_stock_item_codes.length ? d.low_stock_item_codes : ['__none__']]], 'vật tư dưới tồn an toàn'))
  }
  // UX-R10-G4-03: ưu tiên đường dẫn máy chủ trả (cùng điều kiện tính thẻ)
  const srv = d.drill_down?.[key]
  if (typeof srv === 'string' && srv.startsWith('/supplycore/')) return router.push(srv.slice('/supplycore'.length))
  router.push(drillTo[key] || '/')
}

// UX-R10-G4-02: nhãn tiếng Việt cho bản PDF tổng quan (máy chủ cũng trả kpi_labels)
const KPI_LABELS = {
  stock_value: 'Giá trị tồn kho (VND)', monthly_cost: 'Chi phí mua kỳ này (VND)', ap_outstanding: 'Công nợ NCC (VND)',
  pending_pos: 'Đơn mua đang chờ', expiring_soon: 'Lô hết hạn trong 30 ngày', low_stock_items: 'Vật tư dưới tồn an toàn',
  contract_expiring_30d: 'Hợp đồng hết hạn trong 30 ngày', po_overdue_count: 'PO quá hạn giao',
}
const kpiLabel = (k) => pdfData.value?.kpi_labels?.[k] || KPI_LABELS[k] || k

// FEAT-002: Export CSV cho widget "Top vật tư tiêu thụ" + "Xu hướng chi phí"
function exportCsv(filename, rows, columns) {
  const header = columns.map(c => `"${c.label}"`).join(',')
  const body = rows.map(r => columns.map(c => {
    const v = r[c.key]
    if (v == null) return ''
    const s = String(csvSafe(v)).replace(/"/g, '""')  // UX-V31-D19-01
    return /[",\n]/.test(s) ? `"${s}"` : s
  }).join(',')).join('\n')
  const blob = new Blob(['﻿' + header + '\n' + body], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = filename
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function exportTopItems() {
  exportCsv(`top_items_${new Date().toISOString().slice(0,10)}.csv`,
    dashboard.value?.top_items || [],
    [
      { key: 'item_code', label: 'Mã VT' },
      { key: 'item_name', label: 'Tên VT' },
      { key: 'qty_used', label: 'Số lượng' },
      { key: 'cost',     label: 'Chi phí (VND)' },
    ])
}

function exportTrend() {
  exportCsv(`cost_trend_${new Date().toISOString().slice(0,10)}.csv`,
    (trend.value || []).map(r => ({ ...r, month: fmtMonth(r.month) })),  // UX-R10-G4-09
    [
      { key: 'month', label: 'Tháng' },
      { key: 'cost',  label: 'Chi phí (VND)' },
    ])
}
</script>

<template>
  <section class="sc-hero mb-5">
    <div class="flex flex-wrap items-start gap-3">
      <!-- U-07: lời chào chiếm cả hàng, bộ lọc xuống dưới (trừ màn hình rất rộng) — không bị bóp từng chữ một dòng -->
      <div class="min-w-[16rem] basis-full 2xl:basis-auto flex-1">
        <h1 class="truncate">{{ greeting }}</h1>
        <p class="mt-1 first-letter:uppercase">{{ today }} · {{ myRoleText }}
          <template v-if="lastRefresh"> · cập nhật {{ lastRefresh }}{{ dashboard?.cached ? ' (cache 5 phút)' : '' }}</template>
        </p>
      </div>
      <div class="sc-hero-filters flex flex-wrap items-center gap-2">
      <select v-if="roleOptions.length > 1" v-model="roleView" @change="load(1)"
        class="sc-input max-w-[220px] text-sm" title="Lọc widget theo vai trò">
        <option value="">Theo vai trò của tôi ({{ myRoleLabel }})</option>
        <!-- UX-V30-02: chỉ các vai trò tài khoản đang có (máy chủ cũng chặn) -->
        <option v-for="r in roleOptions" :key="r.v" :value="r.v">{{ r.t }}</option>
      </select>
      <select v-model="warehouse" @change="load(1)"
        class="sc-input max-w-[160px] text-sm" title="Lọc theo kho">
        <option value="">— Tất cả kho —</option>
        <option v-for="w in whOptions" :key="w.name" :value="w.name">{{ w.label || w.name }}</option>
      </select>
      <select v-model="department" @change="load(1)"
        class="sc-input max-w-[160px] text-sm" title="Lọc theo khoa phòng">
        <option value="">— Tất cả khoa —</option>
        <option v-for="d in deptOptions" :key="d.name" :value="d.name">{{ d.name }}</option>
      </select>
      <select v-model="period" @change="load(1)" class="sc-input max-w-[140px] text-sm">
        <option value="today">Hôm nay</option>
        <option value="this_week">Tuần này</option>
        <option value="this_month">Tháng này</option>
        <option value="this_quarter">Quý này</option>
        <option value="this_year">Năm nay</option>
      </select>
      <button @click="load(1)" class="sc-btn-secondary text-sm" title="Tải lại (bỏ cache)">
        <Icon name="rotate-cw" :size="15" />
      </button>
      <button @click="exportPdfData" class="sc-btn-secondary text-sm">
        <Icon name="download" :size="15" /> Tải PDF tổng quan
      </button>
          </div>
    </div>
    <div v-if="dashboard" class="grid grid-cols-2 lg:grid-cols-4 gap-3 mt-4">
      <button v-if="showKpi('stock_value')" class="sc-kpi text-left mint" @click="gotoDrill('stock_value')">
        <div class="v">{{ fmtShort(dashboard.kpis.stock_value) }}</div><div class="l">Giá trị tồn kho (VND)</div>
      </button>
      <button v-if="showKpi('expiring_soon')" class="sc-kpi text-left" :class="{ warn: dashboard.kpis.expiring_soon > 0 }" @click="gotoDrill('expiring_soon')">
        <div class="v">{{ dashboard.kpis.expiring_soon }}</div><div class="l">Lô hết hạn trong 30 ngày</div>
      </button>
      <button v-if="showKpi('pending_pos')" class="sc-kpi text-left" @click="gotoDrill('pending_pos')">
        <div class="v">{{ dashboard.kpis.pending_pos }}</div><div class="l">Đơn mua đang chờ</div>
      </button>
      <button v-if="showKpi('contract_expiring_30d')" class="sc-kpi text-left" :class="{ warn: dashboard.kpis.contract_expiring_30d > 0 }" @click="gotoDrill('contract_expiring_30d')">
        <div class="v">{{ dashboard.kpis.contract_expiring_30d }}</div><div class="l">Hợp đồng hết hạn trong 30 ngày</div>
      </button>
    </div>
  </section>

  <div v-if="loading && !dashboard" class="text-center py-20 text-sc-text-muted">Đang tải...</div>
  <template v-else-if="dashboard">
    <!-- Persona quick actions (hidden for admin / empty list) -->
    <div v-if="quickActions.length" class="flex flex-wrap gap-2 mb-4">
      <button v-for="(qa, idx) in quickActions" :key="idx"
        @click="router.push(qa.to)"
        class="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-[13px] font-semibold
               border transition-all duration-150 shadow-sc-xs hover:shadow-sc"
        :class="{
          'bg-sc-navy text-white border-sc-navy hover:bg-sc-navy-deep': qa.variant === 'primary',
          'bg-emerald-600 text-white border-emerald-600 hover:bg-emerald-700': qa.variant === 'success',
          'bg-amber-500 text-white border-amber-500 hover:bg-amber-600': qa.variant === 'warning',
          'bg-red-600 text-white border-red-600 hover:bg-red-700': qa.variant === 'danger',
          'bg-sc-surface text-sc-navy border-sc-border hover:bg-sc-royal-50':
            !qa.variant || qa.variant === 'ghost',
        }">
        <Icon :name="qa.icon" :size="15" />
        {{ qa.label }}
      </button>
    </div>

    <!-- Phân hệ nghiệp vụ -->
    <section v-if="workspaces.length" class="mb-5">
      <h2 class="sc-h2">Phân hệ</h2>
      <div class="sc-mod-grid">
        <router-link v-for="w in workspaces" :key="w.id" :to="`/ws/${w.id}`" class="sc-mod">
          <span class="sc-mod-ico"><Icon :name="w.icon" :size="20" /></span>
          <span class="min-w-0">
            <b class="block text-[14px] truncate">{{ w.title }}</b>
            <small class="block text-[12px] text-sc-text-muted leading-snug line-clamp-2">{{ w.desc }}</small>
          </span>
        </router-link>
      </div>
    </section>

    <div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-5 sc-stagger empty:hidden">
      <KpiCard v-if="showKpi('monthly_cost')" label="Chi phí mua kỳ này"
        :value="fmtShort(dashboard.kpis.monthly_cost)" unit="VND" icon="banknote"
        @click="gotoDrill('monthly_cost')" class="cursor-pointer" />
      <KpiCard v-if="showKpi('ap_outstanding')" label="Công nợ NCC"
        :value="fmtShort(dashboard.kpis.ap_outstanding)" unit="VND" icon="receipt" variant="warning"
        @click="gotoDrill('ap_outstanding')" class="cursor-pointer" />

      <KpiCard v-if="showKpi('low_stock_items')" label="Vật tư dưới tồn an toàn"
        :value="dashboard.kpis.low_stock_items" unit="vật tư" icon="trending-down" variant="warning"
        @click="gotoDrill('low_stock_items')" class="cursor-pointer" />
      <KpiCard v-if="showKpi('po_overdue_count')" label="PO quá hạn giao"
        :value="dashboard.kpis.po_overdue_count" unit="đơn" icon="alert-triangle"
        :variant="dashboard.kpis.po_overdue_count > 0 ? 'critical' : 'default'"
        @click="gotoDrill('po_overdue_count')" class="cursor-pointer" />
    </div>

    <DeptCostCard />
    <AbcCard />

    <div class="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-5">
      <!-- UX-V32-02: vai không xem chi phí thì máy chủ trả rỗng — ẩn cả khung -->
      <div v-if="!dashboard?.kpis || 'monthly_cost' in dashboard.kpis" class="lg:col-span-2 sc-card p-5">
        <div class="flex items-center justify-between mb-3">
          <h3 class="font-semibold text-sc-text">Xu hướng chi phí 12 tháng</h3>
          <button v-if="trend.length" @click="exportTrend"
            class="text-xs text-sc-royal hover:underline" title="Xuất dữ liệu chart sang CSV">
            ⬇ CSV
          </button>
        </div>
        <div class="h-72">
          <Line v-if="trend.length" :data="chartData" :options="chartOptions" />
          <div v-else class="text-center py-20 text-sc-text-muted">Chưa có dữ liệu</div>
        </div>
      </div>

      <div class="sc-card p-5">
        <div class="flex items-center justify-between mb-3">
          <h3 class="font-semibold text-sc-text">Cảnh báo đang mở</h3>
          <router-link to="/alerts" class="text-xs text-sc-royal hover:underline">Tất cả →</router-link>
        </div>
        <div v-if="dashboard.open_alerts_total === 0"
          class="flex flex-col items-center gap-2 text-sm text-sc-text-muted text-center py-10">
          <span class="h-10 w-10 rounded-full bg-emerald-50 text-sc-success flex items-center justify-center">
            <Icon name="check" :size="20" />
          </span>
          Không có cảnh báo đang mở
        </div>
        <div v-else>
          <div class="text-4xl font-bold text-sc-text mb-3">{{ dashboard.open_alerts_total }}</div>
          <div class="space-y-2">
            <div v-for="(c, sev) in dashboard.open_alerts" :key="sev"
              class="flex items-center justify-between text-sm">
              <span :class="['sc-badge', severityColor(sev)]">{{ statusLabel(sev) }}</span>
              <span class="font-mono">{{ c }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- UX-R10-G4-08: vai máy chủ không trả Top 10 (top_items_visible = false) thì ẩn cả khung, không hiện "Chưa có dữ liệu" -->
    <div v-if="dashboard.top_items_visible !== false" class="sc-card p-5">
      <div class="flex items-center justify-between mb-3">
        <h3 class="font-semibold text-sc-text">Top 10 vật tư tiêu thụ</h3>
        <div class="flex items-center gap-3">
          <button v-if="dashboard.top_items.length" @click="exportTopItems"
            class="text-xs text-sc-royal hover:underline" title="Xuất bảng sang CSV">
            ⬇ CSV
          </button>
          <router-link v-if="access.canModule ? access.canModule('m4') : true" to="/m4" class="text-xs text-sc-royal hover:underline">Xem kho →</router-link>
        </div>
      </div>
      <!-- UX-V20-07: bảng rộng cuộn ngang trong khung, không làm tràn trang trên điện thoại -->
      <div v-if="dashboard.top_items.length" class="overflow-x-auto">
      <table class="sc-table">
        <thead><tr>
          <th class="w-10">#</th><th>Mã VT</th><th>Tên</th>
          <th class="text-right">SL</th><th class="text-right">Chi phí (VND)</th>
        </tr></thead>
        <tbody>
          <tr v-for="(item, idx) in dashboard.top_items" :key="item.item_code"
            @click="router.push(`/doc/SC Item/${encodeURIComponent(item.item_code)}`)"
            class="cursor-pointer">
            <td class="text-sc-text-muted">{{ idx + 1 }}</td>
            <td class="font-mono text-xs">{{ item.item_code }}</td>
            <td>{{ item.item_name }}</td>
            <td class="text-right font-mono">{{ fmtShort(item.qty_used) }}</td>
            <td class="text-right font-mono" :title="fmtVND(item.cost)">{{ fmtVND(item.cost) }}</td>
          </tr>
        </tbody>
      </table>
      </div>
      <div v-else class="text-center py-10 text-sc-text-muted">Chưa có dữ liệu</div>
    </div>
  </template>

  <!-- PDF snapshot dialog (window.print() để export PDF qua trình duyệt) -->
  <Modal :open="pdfOpen" :title="pdfData ? pdfData.title : 'Tổng quan (PDF)'" size="lg"
    @close="pdfOpen = false">
    <div v-if="pdfData" class="space-y-4 text-sm print:p-6">
      <div class="text-xs text-sc-text-muted border-b pb-2 print:text-sm">
        Tạo lúc: {{ pdfData.generated_at }} · Bởi: {{ pdfData.generated_by_name || pdfData.generated_by }} ·
        Kỳ: <strong>{{ pdfData.period.label }}</strong> ({{ pdfData.period.from }} – {{ pdfData.period.to }})
        <span v-if="pdfData.filters.warehouse"> · Kho: {{ pdfData.filters.warehouse }}</span>
      </div>
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div v-for="(v, k) in pdfData.kpis" :key="k" class="border rounded p-3">
          <div class="text-xs text-sc-text-muted">{{ kpiLabel(k) }}</div>
          <div class="text-lg font-bold font-mono">{{ fmtShort(v) }}</div>
        </div>
      </div>
      <div v-if="pdfData.top_items?.length">
        <div class="font-semibold mb-1">Top vật tư tiêu thụ</div>
        <table class="text-xs w-full">
          <thead class="bg-sc-bg">
            <tr><th class="p-1 text-left">Mã</th><th class="p-1 text-left">Tên</th>
                <th class="p-1 text-right">SL</th><th class="p-1 text-right">Chi phí</th></tr>
          </thead>
          <tbody>
            <tr v-for="t in pdfData.top_items" :key="t.item_code" class="border-t">
              <td class="p-1 font-mono">{{ t.item_code }}</td>
              <td class="p-1">{{ t.item_name }}</td>
              <td class="p-1 text-right font-mono">{{ fmtShort(t.qty_used) }}</td>
              <td class="p-1 text-right font-mono" :title="fmtVND(t.cost)">{{ fmtVND(t.cost) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    <template #footer>
      <button @click="pdfOpen = false" class="sc-btn-secondary text-sm">Đóng</button>
      <button @click="printSnapshot" class="sc-btn-primary text-sm">
        <Icon name="printer" :size="15" /> In / Xuất PDF
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.sc-hero-filters :deep(.sc-input) { background: #2a343d; border-color: #55626d; color: #fff; }
.sc-hero-filters :deep(.sc-btn-secondary) { background: transparent; border-color: #55626d; color: #fff; }
.sc-hero-filters :deep(.sc-btn-secondary:hover) { background: #2a343d; }
html.dark .sc-hero-filters :deep(.sc-input) { background: rgb(var(--c-bg)); border-color: rgb(var(--c-border)); }
.sc-kpi { transition: background-color .15s; }
.sc-kpi:hover { background: rgba(255, 255, 255, .12); }
.sc-kpi:focus-visible { outline: 2px solid #34d9c3; outline-offset: 2px; }
.sc-mod-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 10px; }
.sc-mod {
  display: flex; gap: 12px; align-items: flex-start; padding: 14px; border-radius: 12px;
  border: 1px solid rgb(var(--c-border)); background: rgb(var(--c-surface)); color: rgb(var(--c-text));
  transition: border-color .15s, box-shadow .15s;
}
.sc-mod:hover { border-color: rgb(var(--c-royal) / .5); box-shadow: 0 2px 10px rgba(20, 30, 40, .06); }
.sc-mod:focus-visible { outline: 2px solid rgb(var(--c-royal)); outline-offset: 2px; }
.sc-mod-ico { width: 38px; height: 38px; border-radius: 10px; display: grid; place-items: center; background: rgb(var(--c-royal-50)); color: rgb(var(--c-royal)); flex: none; }
html.dark .sc-mod-ico { color: rgb(var(--c-royal-light)); }
</style>
