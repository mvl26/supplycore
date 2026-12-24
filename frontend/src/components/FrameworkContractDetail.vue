<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Icon from './Icon.vue'
import PeekLink from './PeekLink.vue'  // UX-LINKPEEK
import { call } from '../api'
import { fmtNumber, fmtVND, fmtVNDShort, fmtDate, fmtDateTime, fmtPct, userFullName } from '../utils'

const props = defineProps({
  doc: { type: Object, required: true },
})

const items = computed(() => Array.isArray(props.doc.items) ? props.doc.items : [])
const router = useRouter()

// UX-V15-05: phụ lục của hợp đồng (mọi trạng thái) và lịch sử giá theo phụ lục
const amendments = ref([])
watch(() => props.doc?.name, async (n) => {
  amendments.value = []
  if (!n) return
  try {
    amendments.value = await call('frappe.client.get_list', { doctype: 'SC Contract Amendment',
      fields: ['name', 'amendment_no', 'amendment_type', 'effective_date', 'status', 'approval_status', 'docstatus'],
      filters: { framework_contract: n }, order_by: 'creation desc', limit_page_length: 100 }) || []
  } catch (e) { amendments.value = [] }
}, { immediate: true })
const rateHistory = computed(() => Array.isArray(props.doc.rate_history) ? props.doc.rate_history : [])
const amendStatus = (a) => a.docstatus === 1 ? 'Đã hiệu lực' : a.docstatus === 2 ? 'Đã hủy' : (a.approval_status || 'Nháp')

const totals = computed(() => {
  const t = { contract_qty: 0, ordered_qty: 0, remaining_qty: 0, total_amount: 0 }
  for (const r of items.value) {
    t.contract_qty += Number(r.contract_qty) || 0
    t.ordered_qty += Number(r.ordered_qty) || 0
    t.remaining_qty += Number(r.remaining_qty) || (Number(r.contract_qty) || 0) - (Number(r.ordered_qty) || 0)
    t.total_amount += Number(r.total_amount) || (Number(r.contract_qty) || 0) * (Number(r.unit_price) || 0)
  }
  return t
})

// FC-OPT-ADD: mua thêm theo % tùy chọn của dòng — tối đa (≈ SL), đã dùng, còn được; dòng không có % → "—"
const optCap = (r) => r.option_cap_qty != null && Number(r.option_cap_qty) > 0 ? Number(r.option_cap_qty)
  : (Number(r.contract_qty) || 0) * (Number(r.option_pct) || 0) / 100
const optUsed = (r) => (Number(r.option_qty_used) || 0) + (Number(r.option_activated_qty) || 0)
// hợp đồng cũ chưa tính lại (option_cap_qty trống) → tính tại chỗ
const optLeft = (r) => Number(r.option_cap_qty) > 0 && props.doc.docstatus === 1 ? Number(r.option_remaining_qty) || 0
  : Math.max(0, optCap(r) - optUsed(r))
const isAdded = (r) => !!Number(r.added_by_amendment)
const option = computed(() => {
  let maxValue = 0, usedValue = 0
  for (const r of items.value) {
    if (isAdded(r) || !Number(r.option_pct)) continue
    maxValue += optCap(r) * (Number(r.unit_price) || 0)
    usedValue += optUsed(r) * (Number(r.unit_price) || 0)
  }
  if (props.doc.option_max_value != null && Number(props.doc.option_max_value) > 0) maxValue = Number(props.doc.option_max_value)
  // UX-R13-G1-02: giá trị đã dùng mua thêm (theo giá lúc đặt) do máy chủ tính — tách khỏi "đã dùng" hạn mức gốc
  if (props.doc.option_used_value != null && props.doc.option_used_value !== '' && props.doc.docstatus === 1) usedValue = Number(props.doc.option_used_value) || 0
  const base = Number(props.doc.total_value) || 0
  return { maxValue, usedValue, pctOfContract: base > 0 ? (maxValue / base) * 100 : 0, rows: items.value.filter(r => Number(r.option_pct) && !isAdded(r)).length }
})
// FC-OPT-ADD: mặt hàng thêm theo phụ lục — ngoài hạn mức giá trị gốc
const added = computed(() => {
  const rows = items.value.filter(isAdded)
  let value = 0, ordered = 0
  for (const r of rows) {
    value += (Number(r.contract_qty) || 0) * (Number(r.unit_price) || 0)
    ordered += (Number(r.ordered_qty) || 0) * (Number(r.unit_price) || 0)
  }
  if (Number(props.doc.amendment_added_value) > 0) {
    value = Number(props.doc.amendment_added_value)
    // UX-R12-G1-04: giá trị bổ sung = đã đặt theo giá đã đặt + SL còn lại × giá hiện hành → "đã đặt" theo giá trên đơn
    let left = 0
    for (const r of rows) left += Math.max(0, (Number(r.contract_qty) || 0) - (Number(r.ordered_qty) || 0)) * (Number(r.unit_price) || 0)
    ordered = Math.max(0, value - left)
  }
  return { rows: rows.length, value, ordered }
})

// Validity timeline — % của tổng thời lượng HĐ đã trôi
const validity = computed(() => {
  const from = props.doc.valid_from ? new Date(props.doc.valid_from) : null
  const to = props.doc.valid_to ? new Date(props.doc.valid_to) : null
  if (!from || !to) return null
  const now = new Date()
  const total = to - from
  const elapsed = now - from
  const pct = total > 0 ? Math.max(0, Math.min(100, (elapsed / total) * 100)) : 0
  const daysTotal = Math.round(total / 86400000)
  // HDND-B-14: đếm theo ngày lịch (mốc 0h giờ địa phương), = date_diff(valid_to, hôm nay) ở máy chủ — trước lệch 1 do múi giờ
  const day = (d) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate())
  const [ty, tm, td] = String(props.doc.valid_to).slice(0, 10).split('-').map(Number)
  const daysRemain = Math.round((Date.UTC(ty, tm - 1, td) - day(now)) / 86400000)
  const expired = daysRemain < 0
  const expiringSoon = daysRemain >= 0 && daysRemain <= 30
  return { pct, daysTotal, daysRemain, expired, expiringSoon, from, to }
})

// Tổng giá trị / sử dụng / còn lại
const value = computed(() => {
  const total = Number(props.doc.total_value) || 0
  const used = Number(props.doc.used_value) || 0
  const committed = Number(props.doc.committed_value) || 0
  // UX-R11-G1-01: còn lại = remaining_value đã lưu (0 là hợp lệ, không rơi về total − used); không âm do đổi giá
  const rv = props.doc.remaining_value
  const remaining = Math.max(0, props.doc.docstatus === 1 && rv != null && rv !== '' ? Number(rv) || 0 : (total - used - committed))
  return {
    total, used, committed, remaining,
    usedPct: total > 0 ? (used / total) * 100 : 0,
    committedPct: total > 0 ? (committed / total) * 100 : 0,
    remainingPct: total > 0 ? Math.max(0, (remaining / total) * 100) : 0,
  }
})

// Status / approval pill
const statusMeta = computed(() => {
  const ds = props.doc.docstatus
  const status = props.doc.status
  const stage = props.doc.approval_stage
  if (ds === 2) return { label: 'Đã hủy', cls: 'sc-badge-neutral', icon: 'x-circle' }
  if (ds === 1) {
    if (status === 'Exhausted') return { label: 'Đã hết hạn mức', cls: 'sc-badge-neutral', icon: 'check-circle-2' }
    if (validity.value?.expired) return { label: 'Hết hạn', cls: 'sc-badge-critical', icon: 'alert-circle' }
    if (validity.value?.expiringSoon) return { label: 'Sắp hết hạn', cls: 'sc-badge-warning', icon: 'alert-triangle' }
    return { label: 'Đang hiệu lực', cls: 'sc-badge-success', icon: 'check-circle-2' }
  }
  if (stage === 'Approved') return { label: 'Đã duyệt — chờ kích hoạt', cls: 'sc-badge-info', icon: 'check' }
  if (stage === 'Executive Review') return { label: 'Chờ Lãnh đạo', cls: 'sc-badge-warning', icon: 'clock' }
  if (stage === 'Manager Review') return { label: 'Chờ Quản lý', cls: 'sc-badge-warning', icon: 'clock' }
  if (stage === 'Rejected') return { label: 'Đã từ chối', cls: 'sc-badge-critical', icon: 'x-circle' }
  return { label: 'Bản nháp', cls: 'sc-badge-neutral', icon: 'file' }
})

// UX-R12-G1-05: người / lúc kích hoạt = dòng "Duyệt" (hoặc "Trình duyệt" khi tự duyệt) cuối trong lịch sử duyệt hợp đồng
const activation = computed(() => {
  const d = props.doc
  if (d.docstatus !== 1) return { by: null, at: null }
  const log = (Array.isArray(d.approval_log) ? d.approval_log : []).filter(x => ['Duyệt', 'Trình duyệt'].includes(x.action) && x.at)
  const last = log.length ? log.reduce((a, b) => (String(b.at) >= String(a.at) ? b : a)) : null
  if (last) return { by: last.user, at: last.at }
  return { by: d.executive_approved_by || d.manager_approved_by || d.owner, at: d.executive_approved_at || d.manager_approved_at || null }
})

// Approval timeline — 3 mốc: Manager, Executive, Activate
const approvalSteps = computed(() => {
  const d = props.doc
  return [
    {
      key: 'manager',
      title: 'Quản lý duyệt',
      by: d.manager_approved_by, at: d.manager_approved_at, comment: d.manager_comment,
      done: !!d.manager_approved_at,
    },
    // UX-V15-06: bước Giám đốc chỉ hiện khi quy tắc có bậc này cho hợp đồng (hoặc đã có người duyệt)
    ...((String(d.approval_steps || '').includes('SupplyCore Executive') || d.executive_approved_at) ? [{
      key: 'executive',
      title: 'Giám đốc duyệt',
      by: d.executive_approved_by, at: d.executive_approved_at, comment: d.executive_comment,
      done: !!d.executive_approved_at,
    }] : []),
    {
      key: 'activate',
      title: 'Kích hoạt hợp đồng',
      // UX-R12-G1-05: mốc kích hoạt theo lần duyệt cuối của chính hợp đồng (lịch sử duyệt), không theo người sửa sau cùng
      // (duyệt phụ lục cập nhật hợp đồng → modified_by đổi); mốc phụ lục xem ở khung "Phụ lục hợp đồng"
      ...activation.value,
      done: d.docstatus === 1,
    },
  ]
})

function fmtMoney(v) {
  return fmtVND(v)
}

// UX-V14-09: dưới 1 triệu hiện đủ số (490.000 ₫), không viết tắt "490k ₫"
// UX-R13-G1-07: viết tắt giữ 2 chữ số thập phân ("1,02 tr ₫", trước "1 tr ₫" cho 1.020.000) — số đủ ở tooltip / dòng dưới
function fmtMoneyShort(v) {
  const n = Number(v) || 0
  if (Math.abs(n) < 1_000_000) return fmtVND(n)
  const d = (x) => Number(x.toFixed(2)).toLocaleString('vi-VN', { maximumFractionDigits: 2 })
  return Math.abs(n) >= 1e9 ? d(n / 1e9) + ' tỷ ₫' : d(n / 1e6) + ' tr ₫'
}
const pct = (v) => fmtPct(v)

const hasApprovalData = computed(() => approvalSteps.value.some(s => s.done || s.by))

const fcFiles = computed(() => {
  const out = []
  const d = props.doc || {}
  if (d.attachment) out.push({ url: d.attachment, name: decodeURIComponent(String(d.attachment).split('/').pop()) })
  try {
    for (const x of JSON.parse(d.attachments || '[]') || []) {
      const url = typeof x === 'string' ? x : x?.url
      if (url) out.push({ url, name: x?.name || decodeURIComponent(url.split('/').pop()) })
    }
  } catch (e) {}
  return out
})
</script>

<template>
  <div class="space-y-4">
    <!-- ============================================================ -->
    <!-- HERO PANEL — supplier identity + validity timeline             -->
    <!-- ============================================================ -->
    <div class="sc-card overflow-hidden">
      <div class="relative px-6 pt-6 pb-5
                  bg-gradient-to-br from-[#F8FAFD] via-white to-[#EEF4FB]
                  border-b border-sc-border">
        <!-- Decorative chevron rail -->
        <div class="absolute right-0 top-0 bottom-0 w-1.5 bg-gradient-to-b
                    from-sc-navy via-sc-royal to-sc-royal-light opacity-90"></div>

        <div class="grid grid-cols-1 lg:grid-cols-[1fr,auto] gap-4 lg:gap-8 items-start">
          <!-- Supplier identity -->
          <div class="min-w-0">
            <div class="flex items-center gap-3 mb-2 text-xs">
              <span class="inline-flex items-center gap-1 text-sc-text-muted uppercase tracking-wider">
                <Icon name="file-text" :size="12" /> Hợp đồng khung
              </span>
              <span class="text-sc-border">·</span>
              <span class="font-mono text-sc-navy">{{ doc.contract_number || doc.name }}</span>
            </div>
            <div class="flex items-start gap-4">
              <div class="flex-shrink-0 w-12 h-12 rounded-xl bg-sc-navy
                          flex items-center justify-center text-white shadow-sc-sm">
                <Icon name="building-2" :size="22" />
              </div>
              <div class="min-w-0 flex-1">
                <h1 class="text-xl font-semibold text-sc-navy leading-tight truncate">
                  {{ doc.supplier_name || doc.supplier || '—' }}
                </h1>
                <div class="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-sc-text-muted">
                  <PeekLink v-if="doc.supplier" doctype="SC Supplier" :name="doc.supplier" class="font-mono text-xs" />
                  <span v-if="doc.contract_date" class="inline-flex items-center gap-1.5">
                    <Icon name="calendar" :size="13" /> Ký {{ fmtDate(doc.contract_date) }}
                  </span>
                  <span v-if="doc.payment_terms" class="inline-flex items-center gap-1.5">
                    <Icon name="credit-card" :size="13" /> {{ doc.payment_terms }}
                  </span>
                </div>
              </div>
            </div>
          </div>

          <!-- Status pill -->
          <div class="flex flex-col items-start lg:items-end gap-2 pl-16 lg:pl-0">
            <span :class="['sc-badge', statusMeta.cls, 'gap-1.5']">
              <Icon :name="statusMeta.icon" :size="13" />
              {{ statusMeta.label }}
            </span>
            <div v-if="validity" class="text-xs text-sc-text-muted">
              <template v-if="validity.expired">
                Đã quá hạn {{ Math.abs(validity.daysRemain) }} ngày
              </template>
              <template v-else>
                Còn <span class="font-semibold text-sc-navy">{{ validity.daysRemain }}</span> ngày
              </template>
            </div>
          </div>
        </div>
      </div>

      <!-- Validity timeline strip -->
      <div v-if="validity" class="px-6 py-5">
        <div class="flex items-baseline justify-between text-xs mb-2">
          <div class="font-mono text-sc-text">{{ fmtDate(doc.valid_from) }}</div>
          <div class="text-sc-text-muted">
            {{ Math.round(validity.pct) }}% thời lượng · tổng {{ validity.daysTotal }} ngày
          </div>
          <div class="font-mono text-sc-text">{{ fmtDate(doc.valid_to) }}</div>
        </div>
        <div class="relative h-2 rounded-full bg-sc-border/70 overflow-hidden">
          <div class="absolute inset-y-0 left-0 rounded-full transition-all duration-500"
            :class="validity.expired ? 'bg-sc-critical'
                   : validity.expiringSoon ? 'bg-sc-warning'
                   : 'bg-gradient-to-r from-sc-royal to-sc-royal-light'"
            :style="{ width: validity.pct + '%' }"></div>
          <!-- Today marker -->
          <div v-if="!validity.expired && validity.pct < 100"
            class="absolute top-1/2 -translate-y-1/2 w-0.5 h-4 bg-sc-navy rounded"
            :style="{ left: validity.pct + '%' }"
            title="Hôm nay"></div>
        </div>
      </div>
    </div>

    <!-- ============================================================ -->
    <!-- VALUE TILES — financial commitment breakdown                   -->
    <!-- ============================================================ -->
    <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
      <div class="sc-card p-4">
        <div class="flex items-center gap-2 text-xs uppercase tracking-wider text-sc-text-muted mb-2">
          <Icon name="wallet" :size="13" />
          <span>Tổng giá trị</span>
        </div>
        <div class="font-mono text-xl font-semibold text-sc-navy leading-none" :title="fmtMoney(value.total)">
          {{ fmtMoneyShort(value.total) }}
        </div>
        <div class="text-xs text-sc-text-muted mt-1 font-mono">{{ fmtMoney(value.total) }}</div>
      </div>

      <div class="sc-card p-4">
        <div class="flex items-center gap-2 text-xs uppercase tracking-wider text-sc-text-muted mb-2">
          <Icon name="shopping-cart" :size="13" />
          <span>Đã sử dụng (PO)</span>
        </div>
        <div class="font-mono text-xl font-semibold text-sc-text leading-none" :title="fmtMoney(value.used)">
          {{ fmtMoneyShort(value.used) }}
        </div>
        <!-- UX-R13-G1-02: % hạn mức gốc (không gồm phần mua thêm theo % tùy chọn — xem thẻ "Mua thêm") -->
        <div class="text-xs text-sc-text-muted mt-1">{{ fmtMoney(value.used) }} · đã dùng {{ pct(value.usedPct) }} hạn mức gốc</div>
      </div>

      <div class="sc-card p-4">
        <div class="flex items-center gap-2 text-xs uppercase tracking-wider text-sc-text-muted mb-2">
          <Icon name="hourglass" :size="13" />
          <span>Đã gọi hàng, chưa lên đơn</span>
        </div>
        <div class="font-mono text-xl font-semibold text-sc-text leading-none" :title="fmtMoney(value.committed)">
          {{ fmtMoneyShort(value.committed) }}
        </div>
        <div class="text-xs text-sc-text-muted mt-1">{{ pct(value.committedPct) }} — lệnh gọi hàng chưa lập đơn mua</div>
      </div>

      <div class="sc-card p-4 ring-1 ring-emerald-200/70 bg-emerald-50/30">
        <div class="flex items-center gap-2 text-xs uppercase tracking-wider text-emerald-800/80 mb-2">
          <Icon name="check-circle-2" :size="13" />
          <span>Còn lại khả dụng</span>
        </div>
        <div class="font-mono text-xl font-semibold text-emerald-700 leading-none" :title="fmtMoney(value.remaining)">
          {{ fmtMoneyShort(value.remaining) }}
        </div>
        <div class="text-xs text-emerald-700/70 mt-1">{{ fmtMoney(value.remaining) }} · {{ pct(value.remainingPct) }} hạn mức gốc còn dùng</div>
      </div>
    </div>

    <!-- FC-OPT-ADD: mua thêm tối đa theo % tùy chọn + giá trị bổ sung theo phụ lục (ngoài hạn mức gốc) -->
    <div v-if="option.rows || added.rows" class="grid grid-cols-1 lg:grid-cols-2 gap-3">
      <div class="sc-card p-4">
        <div class="flex items-center gap-2 text-xs uppercase tracking-wider text-sc-text-muted mb-2">
          <Icon name="plus" :size="13" />
          <span>Mua thêm tối đa (tùy chọn %)</span>
        </div>
        <template v-if="option.rows">
          <div class="font-mono text-xl font-semibold text-sc-navy leading-none" :title="fmtMoney(option.maxValue)">{{ fmtMoneyShort(option.maxValue) }}</div>
          <div class="text-xs text-sc-text-muted mt-1">
            ≈ {{ pct(option.pctOfContract) }} giá trị hợp đồng · {{ option.rows }} dòng có tùy chọn ·
            đã dùng mua thêm {{ fmtMoney(option.usedValue) }} / tối đa {{ fmtMoney(option.maxValue) }}
          </div>
        </template>
        <div v-else class="text-sm text-sc-text-muted">— Hợp đồng không có dòng nào được mua thêm vượt số lượng.</div>
      </div>
      <div v-if="added.rows" class="sc-card p-4 ring-1 ring-amber-200/70 bg-amber-50/30">
        <div class="flex items-center gap-2 text-xs uppercase tracking-wider text-amber-800/80 mb-2">
          <Icon name="package-plus" :size="13" />
          <span>Giá trị bổ sung theo phụ lục</span>
        </div>
        <div class="font-mono text-xl font-semibold text-amber-800 leading-none" :title="fmtMoney(added.value)">{{ fmtMoneyShort(added.value) }}</div>
        <div class="text-xs text-amber-800/70 mt-1 font-mono">{{ fmtMoney(added.value) }}</div>
        <div class="text-xs text-amber-800/70 mt-1">
          {{ added.rows }} mặt hàng thêm bằng phụ lục — ngoài hạn mức giá trị gốc · đã đặt {{ fmtMoney(added.ordered) }}
        </div>
      </div>
    </div>

    <!-- Spend bar — visual breakdown of used / committed / remaining -->
    <div v-if="value.total > 0" class="sc-card p-4">
      <div class="flex items-baseline justify-between mb-2">
        <h3 class="font-semibold text-sc-navy text-sm flex items-center gap-2">
          <Icon name="bar-chart-3" :size="15" /> Phân bổ giá trị hợp đồng
        </h3>
        <span class="text-xs text-sc-text-muted font-mono">{{ fmtMoney(value.total) }}</span>
      </div>
      <div class="flex h-3 rounded-full overflow-hidden bg-sc-border/60">
        <div class="bg-sc-navy transition-all" :style="{ width: value.usedPct + '%' }"
          :title="`Đã sử dụng ${pct(value.usedPct)}`"></div>
        <div class="bg-sc-royal-light transition-all" :style="{ width: value.committedPct + '%' }"
          :title="`Đã gọi hàng, chưa lên đơn ${pct(value.committedPct)}`"></div>
        <div class="bg-emerald-400 transition-all" :style="{ width: value.remainingPct + '%' }"
          :title="`Còn lại ${pct(value.remainingPct)}`"></div>
      </div>
      <div class="flex flex-wrap gap-x-5 gap-y-1 mt-2 text-xs">
        <span class="inline-flex items-center gap-1.5">
          <span class="inline-block w-2.5 h-2.5 rounded-sm bg-sc-navy"></span>
          <span class="text-sc-text-muted">Đã sử dụng</span>
        </span>
        <span class="inline-flex items-center gap-1.5">
          <span class="inline-block w-2.5 h-2.5 rounded-sm bg-sc-royal-light"></span>
          <span class="text-sc-text-muted">Đã gọi hàng, chưa lên đơn</span>
        </span>
        <span class="inline-flex items-center gap-1.5">
          <span class="inline-block w-2.5 h-2.5 rounded-sm bg-emerald-400"></span>
          <span class="text-sc-text-muted">Còn lại</span>
        </span>
      </div>
    </div>

    <!-- ============================================================ -->
    <!-- DETAILS — terms (left) + approval timeline (right)             -->
    <!-- ============================================================ -->
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-3">
      <div class="sc-card p-5">
        <h3 class="font-semibold text-sc-navy text-sm mb-3 flex items-center gap-2">
          <Icon name="file-signature" :size="15" /> Điều khoản hợp đồng
        </h3>
        <dl class="space-y-3 text-sm">
          <div class="flex gap-3">
            <dt class="w-32 text-sc-text-muted flex-shrink-0">Thanh toán</dt>
            <dd class="text-sc-text font-medium">{{ doc.payment_terms || '—' }}</dd>
          </div>
          <div class="flex gap-3">
            <dt class="w-32 text-sc-text-muted flex-shrink-0">Giao hàng</dt>
            <dd class="text-sc-text whitespace-pre-line">{{ doc.delivery_terms || '—' }}</dd>
          </div>
          <div class="flex gap-3">
            <dt class="w-32 text-sc-text-muted flex-shrink-0">Tệp đính kèm</dt>
            <dd>
              <!-- UX-V43-03: tệp đơn (attachment) và danh sách tệp (attachments — bản scan hợp đồng) -->
              <a v-for="(fl, k) in fcFiles" :key="k" :href="fl.url" target="_blank" rel="noopener"
                class="flex items-center gap-1.5 text-sc-royal hover:text-sc-navy hover:underline">
                <Icon name="paperclip" :size="14" /> {{ fl.name }}
              </a>
              <span v-if="!fcFiles.length" class="text-sc-text-muted">—</span>
            </dd>
          </div>
          <div class="flex gap-3">
            <dt class="w-32 text-sc-text-muted flex-shrink-0">Người tạo</dt>
            <dd class="text-sc-text">{{ doc.owner ? userFullName(doc.owner) : '—' }}</dd>
          </div>
          <div v-if="doc.remarks" class="flex gap-3">
            <dt class="w-32 text-sc-text-muted flex-shrink-0">Ghi chú</dt>
            <dd class="text-sc-text whitespace-pre-line">{{ doc.remarks }}</dd>
          </div>
        </dl>
      </div>

      <div class="sc-card p-5">
        <h3 class="font-semibold text-sc-navy text-sm mb-4 flex items-center gap-2">
          <Icon name="badge-check" :size="15" /> Quy trình phê duyệt
        </h3>
        <ol v-if="hasApprovalData || doc.docstatus !== 0" class="relative space-y-4">
          <li v-for="(s, i) in approvalSteps" :key="s.key" class="relative pl-8">
            <!-- Connector line -->
            <span v-if="i < approvalSteps.length - 1"
              class="absolute left-[10px] top-6 bottom-[-1rem] w-px"
              :class="s.done ? 'bg-emerald-300' : 'bg-sc-border'"></span>
            <!-- Step marker -->
            <span class="absolute left-0 top-0.5 inline-flex items-center justify-center
                         w-5 h-5 rounded-full ring-2 ring-white"
              :class="s.done ? 'bg-emerald-500 text-white' : 'bg-sc-border text-sc-text-muted'">
              <Icon v-if="s.done" name="check" :size="12" />
              <span v-else class="w-1.5 h-1.5 rounded-full bg-white"></span>
            </span>
            <div class="text-sm font-medium" :class="s.done ? 'text-sc-text' : 'text-sc-text-muted'">
              {{ s.title }}
            </div>
            <div v-if="s.done" class="mt-0.5 text-xs text-sc-text-muted">
              <span class="font-medium text-sc-text">{{ s.by ? userFullName(s.by) : '—' }}</span>
              <span v-if="s.at"> · {{ fmtDateTime(s.at) }}</span>
            </div>
            <div v-if="s.comment" class="mt-1.5 text-xs text-sc-text bg-sc-bg rounded-md px-2.5 py-1.5 border-l-2 border-sc-royal">
              <Icon name="message-square" :size="11" class="inline mr-1" />{{ s.comment }}
            </div>
          </li>
        </ol>
        <div v-else class="text-sm text-sc-text-muted py-3">
          Chưa có hoạt động phê duyệt.
        </div>
      </div>
    </div>

    <!-- ============================================================ -->
    <!-- ITEMS TABLE — with totals footer                               -->
    <!-- ============================================================ -->
    <div class="sc-card overflow-hidden">
      <div class="flex items-baseline justify-between px-5 pt-5 pb-3">
        <h3 class="font-semibold text-sc-navy text-sm flex items-center gap-2">
          <Icon name="package" :size="15" /> Danh mục vật tư
          <span class="text-sc-text-muted font-normal">({{ items.length }} dòng)</span>
        </h3>
        <div v-if="items.length" class="text-xs text-sc-text-muted">
          Đã đặt
          <span class="font-mono font-semibold text-sc-navy">
            {{ fmtPct(totals.contract_qty > 0 ? (totals.ordered_qty / totals.contract_qty) * 100 : 0) }}
          </span>
          / hợp đồng
        </div>
      </div>

      <div v-if="!items.length" class="px-5 pb-5 text-sm text-sc-text-muted">
        Hợp đồng chưa có dòng vật tư nào.
      </div>

      <div v-else class="overflow-x-auto">
        <table class="sc-table">
          <thead>
            <tr>
              <th class="w-10 text-center">#</th>
              <th>Mã VT</th>
              <th>Tên vật tư</th>
              <th>Tên thương mại · hãng · nước</th>
              <th class="text-center">ĐVT</th>
              <th class="text-right">SL HĐ</th>
              <th class="text-right">Đã đặt</th>
              <th class="text-right">Còn lại</th>
              <th class="text-right" title="Tùy chọn mua thêm vượt số lượng hợp đồng (FC-OPT-ADD)">Mua thêm tối đa</th>
              <th class="text-right">Đơn giá</th>
              <th class="text-right">Thành tiền</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, idx) in items" :key="idx">
              <td class="text-center text-sc-text-muted font-mono">{{ idx + 1 }}</td>
              <td class="font-mono text-sc-navy"><PeekLink v-if="row.item_code" doctype="SC Item" :name="row.item_code" /><template v-else>—</template></td>
              <td class="max-w-[260px] truncate" :title="row.item_name">{{ row.item_name || '—' }}</td>
              <td class="text-xs">{{ [row.trade_name, row.brand, row.origin].filter(Boolean).join(' · ') || '—' }}<span v-if="isAdded(row)" class="block mt-0.5"><span class="sc-badge sc-badge-warning text-[10px]" :title="row.source_amendment ? `Phụ lục ${row.source_amendment} — ngoài hạn mức giá trị gốc` : ''">Thêm theo phụ lục</span></span></td>
              <td class="text-center text-sc-text-muted">{{ row.uom || '—' }}</td>
              <td class="text-right font-mono">{{ fmtNumber(row.contract_qty) }}</td>
              <td class="text-right font-mono">{{ fmtNumber(row.ordered_qty || 0) }}</td>
              <td class="text-right font-mono"
                :class="(row.remaining_qty ?? (row.contract_qty - (row.ordered_qty || 0))) <= 0
                  ? 'text-sc-text-muted' : 'text-sc-navy font-semibold'">
                {{ fmtNumber(row.remaining_qty ?? ((row.contract_qty || 0) - (row.ordered_qty || 0))) }}
              </td>
              <td class="text-right text-xs whitespace-nowrap">
                <template v-if="Number(row.option_pct)">
                  <div class="font-mono text-sc-navy">{{ fmtPct(row.option_pct, 0) }} ≈ {{ fmtNumber(optCap(row)) }} {{ row.uom || '' }}</div>
                  <div class="text-sc-text-muted">đã dùng {{ fmtNumber(optUsed(row)) }} · còn <span class="font-semibold text-sc-text">{{ fmtNumber(optLeft(row)) }}</span></div>
                </template>
                <span v-else class="text-sc-text-muted">—</span>
              </td>
              <td class="text-right font-mono">{{ fmtMoney(row.unit_price) }}</td>
              <td class="text-right font-mono font-semibold text-sc-navy">
                {{ fmtMoney(row.total_amount || (row.contract_qty || 0) * (row.unit_price || 0)) }}
              </td>
            </tr>
          </tbody>
          <tfoot>
            <tr class="bg-sc-bg border-t-2 border-sc-navy/20">
              <td colspan="5" class="px-4 py-2.5 font-semibold text-sc-navy">
                <span class="inline-flex items-center gap-2">
                  <Icon name="sigma" :size="14" />
                  TỔNG <span class="text-sc-text-muted font-normal">({{ items.length }} dòng)</span>
                </span>
              </td>
              <td class="px-4 py-2.5 text-right font-mono font-semibold text-sc-navy">{{ fmtNumber(totals.contract_qty) }}</td>
              <td class="px-4 py-2.5 text-right font-mono font-semibold text-sc-navy">{{ fmtNumber(totals.ordered_qty) }}</td>
              <td class="px-4 py-2.5 text-right font-mono font-semibold text-sc-navy">{{ fmtNumber(totals.remaining_qty) }}</td>
              <td class="px-4 py-2.5 text-right text-xs text-sc-text-muted whitespace-nowrap">{{ option.rows ? fmtMoneyShort(option.maxValue) : '—' }}</td>
              <td class="px-4 py-2.5"></td>
              <td class="px-4 py-2.5 text-right font-mono font-semibold text-sc-navy">{{ fmtMoney(totals.total_amount) }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>

    <!-- UX-V15-05: Phụ lục hợp đồng + Lịch sử giá -->
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <div class="sc-card p-5">
        <h3 class="font-semibold text-sc-navy mb-3 flex items-center gap-2"><Icon name="file-text" :size="15" /> Phụ lục hợp đồng ({{ amendments.length }})</h3>
        <p v-if="!amendments.length" class="text-sm text-sc-text-muted">Chưa có phụ lục — bấm "Lập phụ lục" ở trên.</p>
        <table v-else class="w-full text-sm">
          <thead><tr class="text-left text-xs text-sc-text-muted"><th class="py-1">Số phụ lục</th><th>Loại</th><th>Hiệu lực từ</th><th>Trạng thái</th></tr></thead>
          <tbody>
            <tr v-for="a in amendments" :key="a.name" class="border-t border-sc-border cursor-pointer hover:bg-sc-bg"
              @click="router.push(`/doc/SC Contract Amendment/${a.name}`)">
              <td class="py-1.5 text-sc-royal">{{ a.amendment_no || a.name }}</td><td>{{ a.amendment_type }}</td>
              <td>{{ fmtDate(a.effective_date) }}</td><td>{{ amendStatus(a) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="sc-card p-5">
        <h3 class="font-semibold text-sc-navy mb-3 flex items-center gap-2"><Icon name="clock" :size="15" /> Lịch sử giá</h3>
        <p v-if="!rateHistory.length" class="text-sm text-sc-text-muted">Chưa đổi giá — đơn giá theo hợp đồng gốc.</p>
        <table v-else class="w-full text-sm">
          <thead><tr class="text-left text-xs text-sc-text-muted"><th class="py-1">Vật tư</th><th class="text-right">Đơn giá</th><th>Từ ngày</th><th>Đến ngày</th><th>Phụ lục</th></tr></thead>
          <tbody>
            <tr v-for="(r, i) in rateHistory" :key="i" class="border-t border-sc-border">
              <td class="py-1.5"><PeekLink doctype="SC Item" :name="r.item_code" /></td><td class="text-right font-mono">{{ fmtMoney(r.rate) }}</td>
              <td>{{ fmtDate(r.valid_from) }}</td><td>{{ r.valid_to ? fmtDate(r.valid_to) : '—' }}</td><td>{{ r.amendment || 'Gốc' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
