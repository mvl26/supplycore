<script setup>
import DateInput from '../components/DateInput.vue'
// F27 — Báo cáo kho: R-01 Thẻ kho, R-02 Nhập xuất tồn, R-03 Sử dụng theo khoa, R-04 Tồn theo hạn dùng. In PF-07 / PF-17, Excel.
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { call, getList } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtDate, fmtNumber, fmtVND , todayISO } from '../utils'

const toast = useToastStore()
const tab = ref('movement')
const TABS = [['card', 'R-01 Thẻ kho'], ['movement', 'R-02 Nhập xuất tồn'], ['dept', 'R-03 Sử dụng theo khoa'], ['expiry', 'R-04 Tồn theo hạn dùng']]
const today = todayISO()
const first = today.slice(0, 8) + '01'
const f = reactive({ from_date: first, to_date: today, warehouse: '', item: '', batch: '', item_group: '', by_batch: false,
  merge_temp: false, department: '', days: 180 })
const data = ref(null)
const loading = ref(false)
const warehouses = ref([]), items = ref([]), groups = ref([]), depts = ref([])
const noScope = ref(false)
const noPerm = ref(false)  // UX-V90-05: vai không có quyền xem sổ kho — ẩn nút Xem / Excel / In
const runError = ref('')  // UX-V54-05: lỗi (vd không có quyền) hiện ngay trên trang
// UX-V47-08: kho chính theo chữ cái, kho tạm (… - Đang chuyển / Chờ hủy / Biệt trữ…) ngay dưới kho chính của nó
const whSorted = computed(() => {
  const base = (n) => n.split(' - ')[0]
  return [...warehouses.value]
    .map(w => ({ name: w.name, base: base(w.name), sub: w.name.includes(' - ') }))
    .sort((x, y) => x.base.localeCompare(y.base, 'vi') || (x.sub - y.sub) || x.name.localeCompare(y.name, 'vi'))
    .map(w => ({ name: w.name, label: w.sub ? `  ↳ ${w.name.slice(w.base.length + 3)} (${w.base})` : w.name }))
})

const _route = useRoute()
onMounted(async () => {
  // UX-V46-03: mở thẳng tab từ thẻ Tổng quan (vd ?tab=expiry&days=30)
  const _q = _route.query
  if (['card', 'movement', 'dept', 'expiry'].includes(_q.tab)) tab.value = _q.tab
  if (_q.days) f.days = Number(_q.days) || f.days
  ;[warehouses.value, items.value, groups.value, depts.value] = await Promise.all([
    // UX-V53-07: chỉ kho trong phạm vi của người dùng
    call('supplycore.utils.stock_reports.report_warehouses').then(r => { noScope.value = !!r?.empty; return r?.warehouses || [] }).catch(() => []),
    getList('SC Item', { fields: ['name', 'item_name'], filters: { disabled: 0 }, limit: 500 }).catch(() => []),
    getList('SC Item Group', { fields: ['name'], limit: 200 }).catch(() => []),
    getList('SC Department', { fields: ['name'], limit: 200 }).catch(() => []),
  ])
  run()
})

function args() {
  const a = { from_date: f.from_date, to_date: f.to_date, warehouse: f.warehouse || undefined, merge_temp: f.merge_temp ? 1 : 0 }
  if (tab.value === 'card') Object.assign(a, { item: f.item, batch: f.batch || undefined })
  if (tab.value === 'movement') Object.assign(a, { item_group: f.item_group || undefined, by_batch: f.by_batch ? 1 : 0 })
  return a
}
async function run() {
  if (noPerm.value) return  // UX-V91: đã biết không có quyền — không gọi lại API mỗi lần đổi thẻ
  if (tab.value === 'card' && !f.item) { data.value = null; return }
  loading.value = true; runError.value = ""
  try {
    const m = 'supplycore.utils.stock_reports.'
    if (tab.value === 'card') data.value = await call(m + 'stock_card', args())
    else if (tab.value === 'movement') data.value = await call(m + 'stock_movement', args())
    else if (tab.value === 'dept') data.value = await call(m + 'department_usage',
      { from_date: f.from_date, to_date: f.to_date, department: f.department || undefined, item_group: f.item_group || undefined })
    else data.value = await call(m + 'stock_by_expiry', { days: f.days, warehouse: f.warehouse || undefined })
  } catch (e) { if (/không được xem sổ kho/.test(e.message || '')) noPerm.value = true; else toast.error(e.message); runError.value = e.message } finally { loading.value = false }
}
function switchTab(t) { tab.value = t; data.value = null; run() }
const report = computed(() => ({ card: 'stock_card', movement: 'stock_movement', dept: 'department_usage', expiry: 'stock_by_expiry' })[tab.value])
async function printIt() {
  try {
    const html = await call('supplycore.utils.stock_reports.print_html', { report: report.value, ...args() })
    const w = window.open('', '_blank'); if (!w) { toast.error('Trình duyệt đang chặn cửa sổ bật lên — cho phép cửa sổ bật lên cho trang này rồi bấm In lại.'); return } w.document.write(html); w.document.close(); setTimeout(() => w.print(), 400)
  } catch (e) { toast.error(e.message) }
}
function excel() {
  // UX-V34-04: thẻ kho cần chọn vật tư trước
  if (tab.value === 'card' && !f.item) { toast.error('Chọn vật tư trước khi xuất thẻ kho'); return }
  const q = new URLSearchParams({ report: report.value })
  const a = tab.value === 'dept' ? { from_date: f.from_date, to_date: f.to_date, department: f.department, item_group: f.item_group }
    : tab.value === 'expiry' ? { days: f.days, warehouse: f.warehouse } : args()
  Object.entries(a).forEach(([k, v]) => v !== undefined && v !== '' && q.append(k, v))
  window.open(`/api/method/supplycore.utils.stock_reports.export_xlsx?${q}`, '_blank')
}
const totals = computed(() => {
  if (tab.value !== 'movement' || !Array.isArray(data.value)) return null
  const s = (k) => data.value.reduce((a, r) => a + (r[k] || 0), 0)
  // UX-V13-04: đối chiếu theo sổ kho; cột Tồn cuối khác số sổ đúng bằng chênh lệch định giá ở dòng đã hết hàng
  const lo = s('ledger_opening_value'), lc = s('ledger_closing_value'), cv = s('closing_value')
  return { ov: lo, iv: s('in_value'), xv: s('out_value'), lc, cv, gap: cv - lc }
})
</script>

<template>
  <div>
    <PageHeader title="Báo cáo kho" icon="bar-chart" subtitle="Tính trực tiếp từ sổ kho, giá trị theo giá vốn bình quân. Kho tạm hiển thị riêng (có thể gộp vào kho chính).">
      <template #actions>
        <button v-if="['card', 'movement'].includes(tab) && !noPerm" class="sc-btn-secondary text-sm" :disabled="tab === 'card' && !f.item" :title="tab === 'card' && !f.item ? 'Chọn vật tư trước' : ''" @click="printIt"><Icon name="printer" :size="14" /> In {{ tab === 'card' ? 'PF-07' : 'PF-17' }}</button>
        <button v-if="!noPerm" class="sc-btn-secondary text-sm" :disabled="tab === 'card' && !f.item" :title="tab === 'card' && !f.item ? 'Chọn vật tư trước' : ''" @click="excel"><Icon name="download" :size="14" /> Excel</button>
      </template>
    </PageHeader>
    <div v-if="runError" class="sc-card p-3 mb-3 text-sm bg-red-50 border-red-200" role="alert">{{ runError }}</div>
    <div v-if="noScope" class="sc-card p-3 mb-3 text-sm bg-amber-50 border-amber-200">
      Tài khoản chưa được gán kho / khoa nên báo cáo không có số liệu. Liên hệ quản trị viên để gán phạm vi.</div>
    <div class="flex gap-2 mb-3 flex-wrap" role="tablist">
      <button v-for="t in TABS" :key="t[0]" role="tab" :aria-selected="tab === t[0]" class="px-3 py-1.5 rounded-full text-sm border"
        :class="tab === t[0] ? 'bg-sc-royal text-white border-sc-royal' : 'bg-white'" @click="switchTab(t[0])">{{ t[1] }}</button>
    </div>
    <div v-if="!noPerm" class="sc-card p-4 mb-4 grid grid-cols-2 md:grid-cols-6 gap-3 items-end text-sm">
      <label v-if="tab !== 'expiry'">Từ ngày<DateInput v-model="f.from_date" input-class="sc-input" /></label>
      <label v-if="tab !== 'expiry'">Đến ngày<DateInput v-model="f.to_date" input-class="sc-input" /></label>
      <label v-if="tab !== 'dept'">Kho<select v-model="f.warehouse" class="sc-input"><option value="">Tất cả</option>
        <option v-for="w in whSorted" :key="w.name" :value="w.name">{{ w.label }}</option></select></label>
      <label v-if="tab === 'card'" class="md:col-span-2">Vật tư<select v-model="f.item" class="sc-input"><option value="">— Chọn —</option>
        <option v-for="i in items" :key="i.name" :value="i.name">{{ i.name }} — {{ i.item_name }}</option></select></label>
      <label v-if="tab === 'card'">Lô<input v-model="f.batch" class="sc-input" placeholder="Mã lô" /></label>
      <label v-if="['movement', 'dept'].includes(tab)">Nhóm hàng<select v-model="f.item_group" class="sc-input"><option value="">Tất cả</option>
        <option v-for="g in groups" :key="g.name" :value="g.name">{{ g.name }}</option></select></label>
      <label v-if="tab === 'dept'">Khoa<select v-model="f.department" class="sc-input"><option value="">Tất cả</option>
        <option v-for="d in depts" :key="d.name" :value="d.name">{{ d.name }}</option></select></label>
      <label v-if="tab === 'expiry'">Còn hạn ≤ (ngày)<input v-model.number="f.days" type="number" class="sc-input" /></label>
      <label v-if="tab === 'movement'" class="flex items-center gap-2"><input v-model="f.by_batch" type="checkbox" /> Theo lô</label>
      <label v-if="['card', 'movement'].includes(tab)" class="flex items-center gap-2"><input v-model="f.merge_temp" type="checkbox" /> Gộp kho tạm</label>
      <button v-if="!noPerm" class="sc-btn-primary" @click="run"><Icon name="search" :size="14" /> Xem</button>
    </div>

    <div v-if="loading" class="text-center py-8 text-sc-text-muted">Đang tải…</div>
    <template v-else-if="tab === 'card'">
      <div v-if="!data" class="text-center py-8 text-sc-text-muted">Chọn vật tư để xem thẻ kho</div>
      <div v-else class="sc-card overflow-x-auto">
        <div class="p-3 text-sm"><b>{{ data.item }} — {{ data.item_name }}</b> ({{ data.uom }}) · Tồn đầu {{ fmtNumber(data.opening_qty) }} ·
          Nhập {{ fmtNumber(data.in_qty) }} · Xuất {{ fmtNumber(data.out_qty) }} · Tồn cuối <b>{{ fmtNumber(data.closing_qty) }}</b> ({{ fmtVND(data.closing_value) }})</div>
        <table class="sc-table w-full text-sm">
          <thead><tr><th>Ngày</th><th>Loại</th><th>Chứng từ</th><th>Kho</th><th>Lô</th><th v-if="data.rows.some(r => r.bins)">Ô kệ</th><th>Diễn giải</th><th class="text-right">Nhập</th><th class="text-right">Xuất</th><th class="text-right">Tồn</th><th class="text-right">Đơn giá</th></tr></thead>
          <tbody><tr v-for="(r, i) in data.rows" :key="i">
            <td>{{ fmtDate(r.date) }}</td><td>{{ r.type }}</td><td class="font-mono text-xs">{{ r.voucher_no }}</td><td>{{ r.warehouse }}</td>
            <td class="font-mono text-xs">{{ r.batch || '' }}</td><!-- UX-R12-G2-06: ô kệ của dòng (gộp theo dòng chứng từ) -->
            <td v-if="data.rows.some(x => x.bins)" class="text-xs">{{ r.bins || '' }}</td><td>{{ r.description }}</td>
            <td class="text-right">{{ r.in_qty ? fmtNumber(r.in_qty) : '' }}</td><td class="text-right">{{ r.out_qty ? fmtNumber(r.out_qty) : '' }}</td>
            <td class="text-right font-semibold">{{ fmtNumber(r.balance_qty) }}</td><td class="text-right">{{ fmtVND(r.rate) }}</td></tr></tbody>
        </table>
      </div>
    </template>
    <div v-else-if="tab === 'movement'" class="sc-card overflow-x-auto">
      <table class="sc-table w-full text-sm">
        <thead><tr><th>Vật tư</th><th>Kho</th><th v-if="f.by_batch">Lô</th><th class="text-right">Tồn đầu</th><th class="text-right">Nhập mua</th><th class="text-right">Nhập chuyển</th>
          <th class="text-right">Nhập khác</th><th class="text-right">Cấp phát</th><th class="text-right">Xuất chuyển</th><th class="text-right">Hủy</th><th class="text-right">Xuất khác</th>
          <th class="text-right">Tồn cuối</th><th class="text-right">Giá trị cuối</th></tr></thead>
        <tbody>
          <tr v-for="(r, i) in data || []" :key="i">
            <td>{{ r.item_name }}<div class="text-xs font-mono text-sc-text-muted">{{ r.item }} · {{ r.uom }}</div></td>
            <td>{{ r.warehouse }} <span v-if="r.warehouse_role !== 'Bình thường' && !f.merge_temp" class="sc-badge sc-badge-warning">{{ r.warehouse_role }}</span></td>
            <td v-if="f.by_batch" class="font-mono text-xs">{{ r.batch }}</td>
            <td class="text-right">{{ fmtNumber(r.opening_qty) }}</td><td class="text-right">{{ fmtNumber(r.in_purchase_qty) }}</td>
            <td class="text-right">{{ fmtNumber(r.in_transfer_qty) }}</td><td class="text-right">{{ fmtNumber(r.in_other_qty) }}</td>
            <td class="text-right">{{ fmtNumber(r.out_issue_qty) }}</td><td class="text-right">{{ fmtNumber(r.out_transfer_qty) }}</td>
            <td class="text-right">{{ fmtNumber(r.out_disposal_qty) }}</td><td class="text-right">{{ fmtNumber(r.out_other_qty) }}</td>
            <td class="text-right font-semibold">{{ fmtNumber(r.closing_qty) }}</td><td class="text-right">{{ fmtVND(r.closing_value) }}
              <div v-if="r.value_gap" class="text-xs text-amber-700" title="Hết hàng nhưng phần xuất được tính theo đơn giá khác đơn giá nhập (xuất âm hoặc chứng từ ghi lùi ngày)">
                chênh lệch định giá {{ fmtVND(r.value_gap) }}</div></td></tr>
          <tr v-if="totals" class="font-semibold"><td :colspan="f.by_batch ? 3 : 2">Theo sổ kho: đầu {{ fmtVND(totals.ov) }} + nhập {{ fmtVND(totals.iv) }} − xuất {{ fmtVND(totals.xv) }} = cuối {{ fmtVND(totals.lc) }}
              <div v-if="Math.abs(totals.gap) >= 1" class="text-xs font-normal text-amber-700">Cộng cột Tồn cuối: {{ fmtVND(totals.cv) }} — khác số sổ {{ fmtVND(totals.gap) }} là chênh lệch định giá ở các dòng đã hết hàng (cần điều chỉnh giá vốn)</div></td>
            <td colspan="9"></td><td class="text-right">{{ fmtVND(totals.cv) }}</td></tr>
        </tbody>
      </table>
    </div>
    <div v-else-if="tab === 'dept'" class="sc-card overflow-x-auto">
      <table class="sc-table w-full text-sm">
        <thead><tr><th>Khoa</th><th>Vật tư</th><th class="text-right">SL nhận</th><th class="text-right">SL tiêu hao</th><th class="text-right">Giá trị tiêu hao</th></tr></thead>
        <tbody><tr v-for="(r, i) in data || []" :key="i"><td>{{ r.department }}</td><td>{{ r.item_name }} <span class="text-xs text-sc-text-muted">{{ r.item }}</span></td>
          <td class="text-right">{{ fmtNumber(r.received_qty) }}</td><td class="text-right">{{ fmtNumber(r.consumed_qty) }}</td><td class="text-right">{{ fmtVND(r.consumed_value) }}</td></tr></tbody>
      </table>
    </div>
    <div v-else class="sc-card overflow-x-auto">
      <table class="sc-table w-full text-sm">
        <thead><tr><th>Vật tư</th><th>Lô</th><th>Hạn dùng</th><th class="text-right">Còn (ngày)</th><th>Trạng thái</th><th>Kho</th><th class="text-right">Tồn</th><th class="text-right">Giá trị</th></tr></thead>
        <tbody><tr v-if="Array.isArray(data) && !data.length"><td colspan="8" class="text-center text-sc-text-muted py-6">Không có lô nào còn hạn ≤ {{ f.days }} ngày{{ f.warehouse ? ' ở kho đã chọn' : '' }} — tăng số ngày ở bộ lọc để xem thêm.</td></tr>
          <tr v-for="(r, i) in data || []" :key="i">
          <td>{{ r.item_name }}</td><td class="font-mono text-xs">{{ r.batch }}</td><td>{{ fmtDate(r.expiry_date) }}</td>
          <td class="text-right" :class="r.days_left < 0 ? 'text-sc-critical font-semibold' : r.days_left < 90 ? 'text-amber-600' : ''">{{ r.days_left }}</td>
          <td>{{ r.sc_batch_status }}</td><td>{{ r.warehouse }}</td><td class="text-right">{{ fmtNumber(r.qty) }}</td><td class="text-right">{{ fmtVND(r.value) }}</td></tr></tbody>
      </table>
    </div>
  </div>
</template>
