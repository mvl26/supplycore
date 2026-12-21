<script setup>
import { useAccessStore as _useAccess } from '../stores/access'
// F14 — Kế hoạch lựa chọn nhà thầu: cây Kế hoạch → Gói → Phần, tiến độ, in PF-19, xuất Excel phần lô.
import { ref, onMounted, watch, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { call, getList } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtNumber, fmtVND, fmtDate } from '../utils'

const router = useRouter()
const route = useRoute()
const toast = useToastStore()
const plans = ref([])
const current = ref(route.query.plan || '')
const tree = ref(null)
const open = ref({})
const pps = ref([])
const pp = ref('')

const STATUS_CLS = { 'Dự kiến': 'sc-badge-neutral', 'Đã phê duyệt KHLCNT': 'sc-badge-info', 'Đã phát hành hồ sơ': 'sc-badge-info',
  'Đang đánh giá': 'sc-badge-warning', 'Có kết quả': 'sc-badge-success', 'Hủy thầu': 'sc-badge-critical' }

async function loadPlans() {
  plans.value = await getList('SC Tender Plan', { fields: ['name', 'plan_name', 'fiscal_year', 'status', 'total_value', 'packages_value'],
    order_by: 'creation desc', limit: 50 })
  if (!current.value && plans.value.length) current.value = plans.value[0].name
  // MVP: không xem được dự trù tổng hợp thì chỉ ẩn ô chọn, không báo lỗi khi mở trang
  try {
    pps.value = await getList('Procurement Plan', { fields: ['name', 'plan_date', 'total_estimated_cost'],
      filters: { docstatus: 1, tender_plan: ['is', 'not set'] }, limit: 50 })
  } catch (e) { pps.value = [] }
}
async function loadTree() {
  if (!current.value) { tree.value = null; return }
  try { tree.value = await call('supplycore.utils.tender.plan_tree', { plan: current.value }) } catch (e) { toast.error(e.message) }
}
onMounted(async () => { try { await loadPlans(); await loadTree() } catch (e) { toast.error(e.message) } })
watch(current, () => { router.replace({ query: { plan: current.value } }); loadTree() })

async function fromPP() {
  if (!pp.value) return toast.error('Chọn kế hoạch mua sắm (dự trù tổng hợp) đã duyệt')
  try {
    const name = await call('supplycore.utils.tender.make_from_procurement_plan', { procurement_plan: pp.value })
    toast.success(`Đã lập ${name}`)
    current.value = name
    await loadPlans()
  } catch (e) { toast.error(e.message) }
}
function printPlan() {
  window.open(`/printview?doctype=SC%20Tender%20Plan&name=${encodeURIComponent(current.value)}&format=PF-19%20K%E1%BA%BF%20ho%E1%BA%A1ch%20l%E1%BB%B1a%20ch%E1%BB%8Dn%20nh%C3%A0%20th%E1%BA%A7u&no_letterhead=1`, '_blank')
}
function exportLots() { window.open(`/api/method/supplycore.utils.tender.export_lots?plan=${encodeURIComponent(current.value)}`, '_blank') }
const pct = (a, b) => b ? Math.min(100, Math.round(100 * a / b)) : 0
const _acc = _useAccess()
const canCreatePlan = computed(() => !_acc.doctypes?.['SC Tender Plan'] || _acc.canDoctype('SC Tender Plan', 'create'))
</script>

<template>
  <div>
    <PageHeader title="Kế hoạch lựa chọn nhà thầu" icon="file-text"
      subtitle="Kế hoạch → gói thầu → phần lô. Giá dự toán phải có căn cứ; tổng giá gói không vượt kế hoạch.">
      <template #actions>
        <select v-model="current" class="sc-input text-sm min-w-[260px]">
          <option v-for="p in plans" :key="p.name" :value="p.name">{{ p.name }} — {{ p.plan_name }}</option>
        </select>
        <button v-if="current" class="sc-btn-secondary text-sm" @click="printPlan"><Icon name="printer" :size="14" /> PF-19</button>
        <button v-if="current" class="sc-btn-secondary text-sm" @click="exportLots"><Icon name="download" :size="14" /> Excel phần lô</button>
      </template>
    </PageHeader>

    <div v-if="canCreatePlan" class="sc-card p-4 mb-3 flex flex-wrap items-center gap-2"><!-- UX-V69-12: chỉ người được lập kế hoạch -->
      <span class="text-sm text-sc-text-muted">Lập kế hoạch thầu từ Kế hoạch mua sắm (dự trù tổng hợp) đã duyệt:</span>
      <select v-model="pp" class="sc-input text-sm min-w-[260px]">
        <option value="">— Chọn dự trù —</option>
        <option v-for="p in pps" :key="p.name" :value="p.name">{{ p.name }} ({{ fmtDate(p.plan_date) }}, {{ fmtVND(p.total_estimated_cost) }})</option>
      </select>
      <button class="sc-btn-primary text-sm" @click="fromPP">Lập kế hoạch</button>
      <button class="sc-btn-secondary text-sm" @click="router.push('/doc/SC Tender Plan/new')">+ Kế hoạch trống</button>
    </div>

    <div v-if="tree" class="sc-card p-4">
      <div class="flex flex-wrap items-center gap-4 mb-3">
        <div class="font-semibold text-sc-royal cursor-pointer" @click="router.push(`/doc/SC Tender Plan/${tree.plan.name}`)">
          {{ tree.plan.plan_name }}</div>
        <span class="sc-badge-info">{{ tree.plan.status }}</span>
        <span class="text-sm">Nguồn vốn: {{ tree.plan.funding_source }}</span>
        <span class="text-sm">QĐ: {{ tree.plan.decision_no || '—' }}</span>
        <div class="flex-1 min-w-[240px]">
          <div class="text-xs text-sc-text-muted">Tổng giá gói {{ fmtVND(tree.plan.packages_value) }} / kế hoạch {{ fmtVND(tree.plan.total_value) }}</div>
          <div class="h-2 bg-gray-100 rounded"><div class="h-2 rounded bg-sc-royal" :style="{ width: pct(tree.plan.packages_value, tree.plan.total_value) + '%' }"></div></div>
        </div>
      </div>
      <div v-if="!tree.packages.length" class="text-sm text-sc-text-muted py-4">Chưa có gói thầu.</div>
      <div v-for="p in tree.packages" :key="p.name" class="border border-sc-border rounded-lg mb-2">
        <div class="flex flex-wrap items-center gap-3 px-3 py-2 cursor-pointer" @click="open[p.name] = !open[p.name]">
          <Icon :name="open[p.name] ? 'chevron-down' : 'chevron-right'" :size="14" />
          <span class="font-mono text-xs">{{ p.package_code }}</span>
          <span class="font-medium flex-1">{{ p.package_name }}</span>
          <span class="text-xs text-sc-text-muted">{{ p.selection_method }}</span>
          <span class="text-sm">{{ p.lots.length }} phần</span>
          <span class="text-sm font-semibold">{{ fmtVND(p.package_value) }}</span>
          <span :class="STATUS_CLS[p.status] || 'sc-badge-neutral'">{{ p.status }}</span>
          <button class="sc-btn-secondary text-xs" @click.stop="router.push(`/doc/SC Tender Package/${p.name}`)">Mở</button>
        </div>
        <div v-if="open[p.name]" class="px-3 pb-3">
          <table class="sc-table w-full text-sm">
            <thead><tr><th>Phần</th><th>Vật tư</th><th>ĐVT</th><th class="text-right">SL</th><th class="text-right">Đơn giá</th>
              <th class="text-right">Thành tiền</th><th>Căn cứ giá</th><th>Trạng thái</th></tr></thead>
            <tbody>
              <tr v-for="l in p.lots" :key="l.name" :class="l.lot_status === 'Hủy' ? 'opacity-50 line-through' : ''">
                <td>{{ l.lot_no }}</td><td>{{ l.item_name || l.lot_name }}</td><td>{{ l.uom }}</td>
                <td class="text-right">{{ fmtNumber(l.qty) }}</td><td class="text-right">{{ fmtVND(l.est_rate) }}</td>
                <td class="text-right">{{ fmtVND(l.est_amount) }}</td>
                <td :class="!l.price_basis ? 'text-sc-critical font-medium' : ''">{{ l.price_basis || 'Thiếu căn cứ' }} {{ l.price_ref || '' }}</td>
                <td>{{ l.lot_status }}</td>
              </tr>
            </tbody>
          </table>
          <div class="flex flex-wrap gap-2 mt-2">
            <div v-for="m in p.milestones" :key="m.name" class="text-xs px-2 py-1 rounded border"
              :class="m.actual_date ? 'border-green-300 bg-green-50' : 'border-sc-border'">
              {{ m.milestone }}: {{ m.actual_date ? fmtDate(m.actual_date) : (m.planned_date ? 'dự kiến ' + fmtDate(m.planned_date) : '—') }}
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
