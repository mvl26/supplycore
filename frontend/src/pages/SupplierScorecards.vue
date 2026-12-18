<script setup>
import { useAccessStore as _useAccess } from '../stores/access'
// UX-V59-07: nút ghi / tạo chỉ hiện cho vai được lập
const _acc = _useAccess()
const canRecord = computed(() => !_acc.doctypes?.['SC Supplier Scorecard'] || _acc.canDoctype('SC Supplier Scorecard', 'create'))
// F13 — Đánh giá NCC theo kỳ: tạo phiếu nháp cho NCC có giao dịch, theo dõi chấm điểm và xếp hạng.
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { call, getList } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtDate } from '../utils'

const router = useRouter()
const toast = useToastStore()
const now = new Date()
const year = ref(now.getFullYear())
const period = ref(now.getMonth() < 6 ? 'H1' : 'H2')
const range = computed(() => {
  const y = year.value
  return period.value === 'H1' ? [`${y}-01-01`, `${y}-06-30`] : period.value === 'H2' ? [`${y}-07-01`, `${y}-12-31`] : [`${y}-01-01`, `${y}-12-31`]
})
const rows = ref([])
const busy = ref(false)
const GRADE = { A: 'sc-badge-success', B: 'sc-badge-info', C: 'sc-badge-warning', D: 'sc-badge-critical', 'Không đủ dữ liệu': 'sc-badge-neutral' }
const STATUS = { 'Nháp': 'sc-badge-neutral', 'Chờ duyệt': 'sc-badge-warning', 'Đã duyệt': 'sc-badge-success' }
const dist = computed(() => rows.value.reduce((m, r) => ({ ...m, [r.grade || '—']: (m[r.grade || '—'] || 0) + 1 }), {}))

async function load() {
  try {
    rows.value = await getList('SC Supplier Scorecard', {
      fields: ['name', 'supplier', 'supplier_name', 'total_score', 'grade', 'status', 'receipt_count', 'recommendation'],
      filters: [['period_from', '=', range.value[0]], ['period_to', '=', range.value[1]], ['docstatus', '<', 2]],
      order_by: 'total_score desc', limit: 500 })
  } catch (e) { toast.error(e.message) }
}
async function generate() {
  busy.value = true
  try {
    const r = await call('supplycore.utils.scorecard.generate', { period_from: range.value[0], period_to: range.value[1] })
    toast.success(`Đã tạo ${r.created.length} phiếu đánh giá`)
    await load()
  } catch (e) { toast.error(e.message) }
  busy.value = false
}
watch([year, period], load)
onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Đánh giá nhà cung cấp" icon="star"
      subtitle="Giao đúng hẹn 30%, giao đủ 20%, chất lượng 25%, chứng từ 10% tính tự động; phối hợp, hậu mãi 15% chấm tay. A ≥ 85 · B 70–84 · C 50–69 · D < 50.">
      <template #actions>
        <select v-model="period" class="sc-input w-32" aria-label="Kỳ"><option value="H1">6 tháng đầu</option><option value="H2">6 tháng cuối</option><option value="Y">Cả năm</option></select>
        <input v-model.number="year" type="number" class="sc-input w-24" aria-label="Năm" />
        <button v-if="canRecord" class="sc-btn-primary" :disabled="busy" @click="generate"><Icon name="plus" :size="14" /> Tạo phiếu cho NCC có giao dịch</button>
      </template>
    </PageHeader>
    <div class="sc-card overflow-x-auto">
      <div class="px-4 pt-3 flex flex-wrap gap-2 items-center">
        <span class="font-semibold">Kỳ {{ fmtDate(range[0]) }} – {{ fmtDate(range[1]) }}</span>
        <span v-for="(n, g) in dist" :key="g" class="sc-badge" :class="GRADE[g] || 'sc-badge-neutral'">{{ g.length === 1 ? 'Hạng ' + g : g }}: {{ n }}</span>
      </div>
      <table class="w-full text-sm mt-2">
        <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">Phiếu</th><th>NCC</th><th class="text-right">Phiếu nhận</th>
          <th class="text-right">Điểm</th><th class="pl-3">Hạng</th><th>Kiến nghị</th><th>Trạng thái</th></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.name" class="border-t border-sc-border hover:bg-slate-50 cursor-pointer" @click="router.push(`/doc/SC Supplier Scorecard/${r.name}`)">
            <td class="p-2 font-mono text-xs">{{ r.name }}</td><td>{{ r.supplier_name }}</td>
            <td class="text-right">{{ r.receipt_count }}</td>
            <td class="text-right font-mono font-semibold">{{ r.grade === 'Không đủ dữ liệu' ? '—' : Number(r.total_score || 0).toFixed(1) }}</td>
            <td class="pl-3"><span class="sc-badge" :class="GRADE[r.grade]">{{ r.grade }}</span></td>
            <td class="text-xs">{{ r.recommendation }}</td>
            <td><span class="sc-badge" :class="STATUS[r.status]">{{ r.status }}</span></td>
          </tr>
          <tr v-if="!rows.length"><td colspan="7" class="p-6 text-center text-sc-text-muted">Chưa có phiếu đánh giá cho kỳ này</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
