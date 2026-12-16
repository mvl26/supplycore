<script setup>
// F38 — R-13 Bảng ABC + đường Pareto, R-14 Ma trận ABC-VEN (bảng nhiệt, bấm ô ra danh sách), R-15 So sánh hai kỳ.
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { call, getList } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import { fmtNumber, fmtDate, fmtPct } from '../utils'

const router = useRouter()
const route = useRoute()
const toast = useToastStore()
const analyses = ref([])
const sel = ref(route.query.name || '')
const cmpWith = ref('')
const tab = ref(route.query.tab || 'r13')
const r13 = ref(null)
const r14 = ref(null)
const cell = ref(null)
const r15 = ref(null)
const hover = ref(null)
const busy = ref(false)
const basis = ref('Giá trị xuất cho khoa')

const short = (v) => (Math.abs(v) >= 1e9 ? `${(v / 1e9).toFixed(2)} tỷ` : Math.abs(v) >= 1e6 ? `${(v / 1e6).toFixed(1)} tr` : fmtNumber(Math.round(v || 0)))
const ABC_BADGE = { A: 'sc-badge-critical', B: 'sc-badge-warning', C: 'sc-badge-neutral', 'Không phát sinh': 'sc-badge-info' }

async function loadList() {
  analyses.value = await getList('SC ABC Analysis', { fields: ['name', 'from_date', 'to_date', 'basis', 'status', 'docstatus'],
    filters: [['docstatus', '<', 2]], order_by: 'to_date desc, creation desc', limit: 50 })
  if (!sel.value && analyses.value.length) sel.value = analyses.value[0].name
}
async function load() {
  if (!sel.value) return
  cell.value = null
  try {
    if (tab.value === 'r13') r13.value = await call('supplycore.utils.abc_analysis.r13', { name: sel.value })
    if (tab.value === 'r14') r14.value = await call('supplycore.utils.abc_analysis.r14', { name: sel.value })
    if (tab.value === 'r15' && cmpWith.value) r15.value = await call('supplycore.utils.abc_analysis.r15', { name_a: cmpWith.value, name_b: sel.value })
  } catch (e) { toast.error(e.message) }
}
async function create() {
  busy.value = true
  try {
    const r = await call('supplycore.utils.abc_analysis.create', { basis: basis.value })
    toast.success(`Đã tạo ${r.name}: ${r.item_count} mã phát sinh (12 tháng gần nhất)`)
    sel.value = r.name
    await loadList()
  } catch (e) { toast.error(e.message) } finally { busy.value = false }
}
async function openCell(c) {
  try {
    const r = await call('supplycore.utils.abc_analysis.r14', { name: sel.value, abc: c.abc, ven: c.ven })
    cell.value = { ...c, items: r.items }
  } catch (e) { toast.error(e.message) }
}
watch([sel, tab, cmpWith], load)
onMounted(async () => { try { await loadList() } catch (e) { toast.error(e.message) } load() })

// ---- Đường Pareto: một trục %, x = % số mã, y = % giá trị lũy kế ----
const W = 640, H = 300, P = { l: 44, r: 16, t: 14, b: 36 }
const sx = (x) => P.l + (x / 100) * (W - P.l - P.r)
const sy = (y) => H - P.b - (y / 100) * (H - P.t - P.b)
const path = computed(() => {
  const pts = [{ x: 0, y: 0 }, ...(r13.value?.curve || [])]
  return pts.map((p, i) => `${i ? 'L' : 'M'}${sx(p.x).toFixed(1)},${sy(p.y).toFixed(1)}`).join(' ')
})
const splits = computed(() => {
  const c = r13.value?.curve || []
  const lastOf = (k) => { const a = c.filter(p => p.abc === k); return a.length ? a[a.length - 1].x : null }
  return { A: lastOf('A'), B: lastOf('B') }
})
function onMove(ev) {
  const c = r13.value?.curve || []
  if (!c.length) return
  const rect = ev.currentTarget.getBoundingClientRect()
  const x = ((ev.clientX - rect.left) / rect.width) * W
  const pct = Math.max(0, Math.min(100, ((x - P.l) / (W - P.l - P.r)) * 100))
  let best = c[0]
  for (const p of c) if (Math.abs(p.x - pct) < Math.abs(best.x - pct)) best = p
  hover.value = best
}

// ---- Bảng nhiệt: một sắc xanh, nhạt → đậm theo % giá trị ----
const RAMP = ['#f4f7fb', '#cce3fd', '#9dc8f7', '#6aabf1', '#338ced', '#2370cd', '#1757ac', '#0e3d7e']
function heat(pct) {
  if (!pct) return { background: RAMP[0], color: '#475569' }
  const i = Math.min(RAMP.length - 1, 1 + Math.floor((pct / 60) * (RAMP.length - 2)))
  return { background: RAMP[i], color: i >= 5 ? '#ffffff' : '#0f172a' }
}
const grid = computed(() => {
  const cells = r14.value?.matrix?.cells || []
  return ['A', 'B', 'C'].map(a => ({ abc: a, cells: ['V', 'E', 'N', 'Chưa phân loại'].map(v => cells.find(c => c.abc === a && c.ven === v)) }))
})
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Phân tích ABC, ABC-VEN" icon="bar-chart"
      subtitle="ABC theo giá trị sử dụng trong kỳ (giá vốn thực từng giao dịch), ghép phân loại VEN thành ma trận làm căn cứ rà soát danh mục, dự trù, đàm phán giá. Phòng Vật tư chốt kỳ để cập nhật nhóm ABC trên danh mục." />
    <div class="sc-card p-4 flex flex-wrap items-end gap-3">
      <label class="text-xs">Phân tích
        <select v-model="sel" class="sc-input block mt-1 min-w-[22rem]">
          <option v-for="a in analyses" :key="a.name" :value="a.name">{{ a.name }} · {{ fmtDate(a.from_date) }}–{{ fmtDate(a.to_date) }} · {{ a.basis }} · {{ a.status }}</option>
        </select>
      </label>
      <button v-if="sel" class="sc-btn-secondary" @click="router.push(`/doc/SC ABC Analysis/${sel}`)">Mở phiếu</button>
      <div class="flex-1"></div>
      <label class="text-xs">Cơ sở giá trị
        <select v-model="basis" class="sc-input block mt-1"><option>Giá trị xuất cho khoa</option><option>Giá trị tiêu hao HIS</option><option>Giá trị mua</option></select>
      </label>
      <button class="sc-btn-primary" :disabled="busy" @click="create">Phân tích mới (12 tháng)</button>
    </div>
    <div class="flex gap-2">
      <button v-for="t in [['r13', 'R-13 Bảng ABC'], ['r14', 'R-14 Ma trận ABC-VEN'], ['r15', 'R-15 So sánh hai kỳ']]" :key="t[0]"
        :class="tab === t[0] ? 'sc-btn-primary' : 'sc-btn-secondary'" @click="tab = t[0]">{{ t[1] }}</button>
    </div>
    <div v-if="!analyses.length" class="sc-card p-6 text-center text-sc-text-muted">Chưa có phân tích — bấm "Phân tích mới".</div>

    <!-- R-13 -->
    <template v-if="tab === 'r13' && r13">
      <div class="grid grid-cols-2 md:grid-cols-5 gap-3">
        <div class="sc-card p-4"><div class="text-xs text-sc-text-muted">Tổng giá trị</div><div class="text-xl font-semibold">{{ short(r13.total_value) }}</div></div>
        <div v-for="k in ['A', 'B', 'C', 'Không phát sinh']" :key="k" class="sc-card p-4">
          <div class="text-xs text-sc-text-muted">{{ k === 'Không phát sinh' ? 'Không phát sinh' : 'Nhóm ' + k }}</div>
          <div class="text-xl font-semibold">{{ r13.counts[k] }} <span class="text-xs font-normal text-sc-text-muted">mã</span></div>
        </div>
      </div>
      <div v-if="r13.unclassified_ven_pct" class="sc-card p-3 text-sm bg-amber-50 text-amber-800">
        {{ fmtPct(r13.unclassified_ven_pct) }} giá trị thuộc vật tư chưa phân loại VEN — đề nghị Hội đồng rà soát VEN (F10).
      </div>
      <div class="sc-card p-4">
        <div class="text-sm font-semibold mb-1">Đường Pareto — % giá trị lũy kế theo % số mã</div>
        <div class="text-xs text-sc-text-muted mb-2">Ngưỡng A {{ r13.threshold_a }}% · B {{ r13.threshold_b }}% lũy kế</div>
        <div class="relative">
          <svg :viewBox="`0 0 ${W} ${H}`" class="w-full max-w-3xl" role="img" aria-label="Đường Pareto giá trị lũy kế" @mousemove="onMove" @mouseleave="hover = null">
            <g v-for="g in [0, 25, 50, 75, 100]" :key="g">
              <line :x1="P.l" :x2="W - P.r" :y1="sy(g)" :y2="sy(g)" stroke="#e5e7eb" />
              <text :x="P.l - 6" :y="sy(g) + 4" text-anchor="end" font-size="11" fill="#64748b">{{ g }}%</text>
              <text :x="sx(g)" :y="H - P.b + 16" text-anchor="middle" font-size="11" fill="#64748b">{{ g }}%</text>
            </g>
            <text :x="(W + P.l) / 2" :y="H - 4" text-anchor="middle" font-size="11" fill="#64748b">% số mã (xếp giảm dần theo giá trị)</text>
            <line v-for="th in [r13.threshold_a, r13.threshold_b]" :key="th" :x1="P.l" :x2="W - P.r" :y1="sy(th)" :y2="sy(th)" stroke="#94a3b8" stroke-dasharray="4 4" />
            <g v-for="(xv, k) in splits" :key="k">
              <line v-if="xv !== null" :x1="sx(xv)" :x2="sx(xv)" :y1="sy(0)" :y2="sy(100)" stroke="#cbd5e1" />
            </g>
            <text v-if="splits.A !== null" :x="sx(splits.A / 2)" :y="sy(4)" text-anchor="middle" font-size="12" font-weight="600" fill="#334155">A</text>
            <text v-if="splits.B !== null && splits.A !== null" :x="sx((splits.A + splits.B) / 2)" :y="sy(4)" text-anchor="middle" font-size="12" font-weight="600" fill="#334155">B</text>
            <text v-if="splits.B !== null" :x="sx((splits.B + 100) / 2)" :y="sy(4)" text-anchor="middle" font-size="12" font-weight="600" fill="#334155">C</text>
            <path :d="path" fill="none" stroke="#2370cd" stroke-width="2" stroke-linejoin="round" />
            <g v-if="hover">
              <line :x1="sx(hover.x)" :x2="sx(hover.x)" :y1="sy(0)" :y2="sy(100)" stroke="#94a3b8" />
              <circle :cx="sx(hover.x)" :cy="sy(hover.y)" r="5" fill="#2370cd" stroke="#fff" stroke-width="2" />
            </g>
          </svg>
          <div v-if="hover" class="absolute top-2 right-2 sc-card px-3 py-2 text-xs shadow">
            <div class="font-semibold">{{ hover.item }}</div>
            <div>Nhóm {{ hover.abc }} · {{ hover.x }}% số mã · {{ hover.y }}% giá trị lũy kế</div>
          </div>
        </div>
      </div>
      <div class="sc-card overflow-x-auto">
        <table class="w-full text-sm">
          <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">#</th><th>Vật tư</th><th class="text-right">SL</th>
            <th class="text-right">Giá trị</th><th class="text-right">%</th><th class="text-right">% lũy kế</th><th class="pl-4">ABC</th><th>VEN</th></tr></thead>
          <tbody>
            <tr v-for="l in r13.lines" :key="l.item" class="border-t border-sc-border">
              <td class="p-2 text-sc-text-muted">{{ l.rank }}</td>
              <td><a class="text-sc-royal hover:underline cursor-pointer" @click="router.push(`/doc/SC Item/${l.item}`)">{{ l.item_name || l.item }}</a></td>
              <td class="text-right font-mono">{{ fmtNumber(l.qty) }}</td><td class="text-right font-mono">{{ fmtNumber(Math.round(l.value)) }}</td>
              <td class="text-right font-mono">{{ fmtPct(l.pct) }}</td><td class="text-right font-mono">{{ fmtPct(l.cum_pct) }}</td>
              <td class="pl-4"><span class="sc-badge" :class="ABC_BADGE[l.abc_class]">{{ l.abc_class }}</span></td><td>{{ l.ven_class }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <details v-if="r13.unused.length" class="sc-card p-4">
        <summary class="cursor-pointer text-sm font-semibold">Không phát sinh trong kỳ ({{ r13.unused.length }} mã) — xem xét ngừng sử dụng qua đề nghị mã (F09)</summary>
        <table class="w-full text-sm mt-2">
          <thead><tr class="text-left text-xs text-sc-text-muted"><th class="p-1">Vật tư</th><th>VEN</th><th class="text-right">Tồn hiện tại</th></tr></thead>
          <tbody><tr v-for="u in r13.unused" :key="u.item" class="border-t border-sc-border">
            <td class="p-1">{{ u.item_name }}</td><td>{{ u.ven_class }}</td><td class="text-right font-mono">{{ fmtNumber(u.stock_qty) }}</td></tr></tbody>
        </table>
      </details>
    </template>

    <!-- R-14 -->
    <template v-if="tab === 'r14' && r14">
      <div class="sc-card p-4">
        <div class="text-sm font-semibold mb-3">Ma trận ABC × VEN — số mã, giá trị, % tổng giá trị (bấm ô để xem danh sách)</div>
        <table class="text-sm border-separate" style="border-spacing: 2px">
          <thead><tr><th></th><th v-for="v in ['V sống còn', 'E thiết yếu', 'N không thiết yếu', 'Chưa phân loại']" :key="v" class="px-3 py-1 text-xs text-sc-text-muted font-medium">{{ v }}</th></tr></thead>
          <tbody>
            <tr v-for="row in grid" :key="row.abc">
              <th class="pr-3 text-left">{{ row.abc }}</th>
              <td v-for="c in row.cells" :key="c.ven" class="w-40 h-20 rounded cursor-pointer align-middle text-center hover:ring-2 hover:ring-sc-royal"
                :style="heat(c.pct)" :title="`${c.abc}${c.ven === 'Chưa phân loại' ? ' · chưa phân loại VEN' : c.ven}: ${c.count} mã`" @click="openCell(c)">
                <div class="text-lg font-semibold">{{ c.count }} <span class="text-xs font-normal">mã</span></div>
                <div class="text-xs">{{ short(c.value) }} · {{ fmtPct(c.pct) }}</div>
              </td>
            </tr>
          </tbody>
        </table>
        <div class="text-xs text-sc-text-muted mt-2">Màu đậm = tỷ trọng giá trị lớn. Ưu tiên kiểm soát nhóm AN (giá trị lớn, không thiết yếu): xem xét loại bỏ hoặc thay thế.</div>
      </div>
      <div v-if="cell" class="sc-card overflow-x-auto">
        <div class="p-3 text-sm font-semibold border-b border-sc-border">Ô {{ cell.abc }} · {{ cell.ven }} — {{ cell.items.length }} mã</div>
        <table class="w-full text-sm">
          <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">#</th><th>Vật tư</th><th class="text-right">Giá trị</th><th class="text-right pr-3">%</th></tr></thead>
          <tbody><tr v-for="l in cell.items" :key="l.item" class="border-t border-sc-border">
            <td class="p-2 text-sc-text-muted">{{ l.rank }}</td>
            <td><a class="text-sc-royal hover:underline cursor-pointer" @click="router.push(`/doc/SC Item/${l.item}`)">{{ l.item_name || l.item }}</a></td>
            <td class="text-right font-mono">{{ fmtNumber(Math.round(l.value)) }}</td><td class="text-right font-mono pr-3">{{ l.pct }}</td></tr>
            <tr v-if="!cell.items.length"><td colspan="4" class="p-4 text-center text-sc-text-muted">Không có vật tư</td></tr>
          </tbody>
        </table>
      </div>
    </template>

    <!-- R-15 -->
    <template v-if="tab === 'r15'">
      <div class="sc-card p-4 flex flex-wrap items-end gap-3">
        <label class="text-xs">So với kỳ trước
          <select v-model="cmpWith" class="sc-input block mt-1 min-w-[22rem]">
            <option value="">— chọn phân tích —</option>
            <option v-for="a in analyses.filter(x => x.name !== sel)" :key="a.name" :value="a.name">{{ a.name }} · {{ fmtDate(a.from_date) }}–{{ fmtDate(a.to_date) }} · {{ a.basis }}</option>
          </select>
        </label>
      </div>
      <div v-if="r15" class="sc-card overflow-x-auto">
        <div class="p-3 text-sm border-b border-sc-border flex flex-wrap gap-2">
          <span class="font-semibold">{{ r15.rows.length }} mã đổi nhóm:</span>
          <span v-for="(n, k) in r15.moves" :key="k" class="sc-badge sc-badge-neutral">{{ k }}: {{ n }}</span>
        </div>
        <table class="w-full text-sm">
          <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">Vật tư</th><th>VEN</th><th>Kỳ trước</th><th>Kỳ này</th>
            <th class="text-right">Giá trị trước</th><th class="text-right pr-3">Giá trị nay</th></tr></thead>
          <tbody><tr v-for="r in r15.rows" :key="r.item" class="border-t border-sc-border">
            <td class="p-2">{{ r.item_name || r.item }}</td><td>{{ r.ven_class }}</td>
            <td><span class="sc-badge" :class="ABC_BADGE[r.old] || 'sc-badge-neutral'">{{ r.old }}</span></td>
            <td><span class="sc-badge" :class="ABC_BADGE[r.new] || 'sc-badge-neutral'">{{ r.new }}</span></td>
            <td class="text-right font-mono">{{ fmtNumber(Math.round(r.old_value)) }}</td><td class="text-right font-mono pr-3">{{ fmtNumber(Math.round(r.new_value)) }}</td></tr>
            <tr v-if="!r15.rows.length"><td colspan="6" class="p-4 text-center text-sc-text-muted">Không có mã đổi nhóm</td></tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>
