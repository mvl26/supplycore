<script setup>
// F35 — Đối chiếu công nợ NCC: chọn kỳ, lập biên bản hàng loạt, theo dõi xác nhận; R-08 tuổi nợ theo NCC.
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { call, getList } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtNumber, fmtDate } from '../utils'

const router = useRouter()
const toast = useToastStore()
const now = new Date()
const year = ref(now.getFullYear())
const period = ref(`Q${Math.floor(now.getMonth() / 3) + 1}`)
const PERIODS = ['Q1', 'Q2', 'Q3', 'Q4', 'Năm']
const range = computed(() => {
  const y = year.value
  if (period.value === 'Năm') return [`${y}-01-01`, `${y}-12-31`]
  const q = Number(period.value[1])
  const end = new Date(y, q * 3, 0)
  return [`${y}-${String(q * 3 - 2).padStart(2, '0')}-01`, `${y}-${String(q * 3).padStart(2, '0')}-${String(end.getDate()).padStart(2, '0')}`]
})
const recs = ref([])
const aging = ref(null)
const busy = ref(false)
const BADGE = { 'Nháp': 'sc-badge-neutral', 'Đã gửi NCC': 'sc-badge-info', 'NCC đã xác nhận': 'sc-badge-success', 'Có chênh lệch': 'sc-badge-warning', 'Đã chốt': 'sc-badge-success', 'Đã thay thế': 'sc-badge-neutral', 'Đã hủy': 'sc-badge-neutral' }
const counts = computed(() => recs.value.reduce((m, r) => ({ ...m, [r.status]: (m[r.status] || 0) + 1 }), {}))

async function load() {
  const [f, t] = range.value
  try {
    recs.value = await getList('SC Supplier Reconciliation', {
      fields: ['name', 'supplier', 'supplier_name', 'from_date', 'to_date', 'closing', 'supplier_closing', 'difference', 'status', 'supplier_confirm_source'],
      filters: [['from_date', '<=', t], ['to_date', '>=', f], ['docstatus', '<', 2]], order_by: 'supplier_name asc', limit: 500 })
    aging.value = await call('supplycore.m8_accounting.api.financial_reports.ap_aging_report', { as_of_date: t })
  } catch (e) { toast.error(e.message) }
}
async function batch() {
  busy.value = true
  try {
    const r = await call('supplycore.utils.supplier_recon.create_batch', { from_date: range.value[0], to_date: range.value[1] })
    toast.success(`Đã lập ${r.created.length} biên bản${r.skipped.length ? `, bỏ qua ${r.skipped.length} NCC đã có biên bản kỳ này` : ''}`)
    await load()
  } catch (e) { toast.error(e.message) }
  busy.value = false
}
watch([year, period], load)
onMounted(load)
const B = [['current', 'Chưa đến hạn'], ['0_30', '1–30 ngày'], ['31_60', '31–60 ngày'], ['61_90', '61–90 ngày'], ['over_90', '> 90 ngày'], ['unapplied', 'Ứng trước / chưa phân bổ']]  // UX-V31-D20-02
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Đối chiếu công nợ NCC" icon="scale"
      subtitle="Biên bản đối chiếu theo kỳ tính từ sổ cái 331. NCC xác nhận qua link hoặc bản ký scan; chênh lệch phải được giải thích trước khi Kế toán trưởng ký.">
      <template #actions>
        <select v-model="period" class="sc-input w-24" aria-label="Kỳ"><option v-for="p in PERIODS" :key="p">{{ p }}</option></select>
        <input v-model.number="year" type="number" class="sc-input w-24" aria-label="Năm" />
        <button class="sc-btn-primary" :disabled="busy" @click="batch"><Icon name="plus" :size="14" /> Lập biên bản cho mọi NCC có phát sinh</button>
      </template>
    </PageHeader>

    <div class="sc-card overflow-x-auto">
      <div class="px-4 pt-3 flex flex-wrap items-center gap-2">
        <span class="font-semibold">Biên bản kỳ {{ fmtDate(range[0]) }} – {{ fmtDate(range[1]) }}</span>
        <span v-for="(n, s) in counts" :key="s" class="sc-badge" :class="BADGE[s]">{{ s }}: {{ n }}</span>
      </div>
      <table class="w-full text-sm mt-2">
        <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">Biên bản</th><th>NCC</th>
          <th class="text-right">Số dư BV</th><th class="text-right">Số dư NCC</th><th class="text-right">Chênh lệch</th><th class="pl-3">Trạng thái</th></tr></thead>
        <tbody>
          <tr v-for="r in recs" :key="r.name" class="border-t border-sc-border hover:bg-slate-50 cursor-pointer"
            @click="router.push(`/doc/SC Supplier Reconciliation/${r.name}`)">
            <td class="p-2 font-mono text-xs">{{ r.name }}</td><td>{{ r.supplier_name }}</td>
            <td class="text-right font-mono">{{ fmtNumber(Math.round(r.closing)) }}</td>
            <td class="text-right font-mono">{{ r.supplier_confirm_source ? fmtNumber(Math.round(r.supplier_closing)) : '—' }}</td>
            <td class="text-right font-mono" :class="Math.abs(r.difference) > 0.5 ? 'text-amber-700 font-semibold' : 'text-sc-text-muted'">
              {{ r.supplier_confirm_source ? fmtNumber(Math.round(r.difference)) : '—' }}</td>
            <td class="pl-3"><span class="sc-badge" :class="BADGE[r.status]">{{ r.status }}</span></td>
          </tr>
          <tr v-if="!recs.length"><td colspan="6" class="p-6 text-center text-sc-text-muted">Chưa có biên bản cho kỳ này</td></tr>
        </tbody>
      </table>
    </div>

    <div v-if="aging" class="sc-card overflow-x-auto">
      <div class="px-4 pt-3 font-semibold">R-08 Tuổi nợ phải trả tại {{ fmtDate(aging.as_of_date) }} <span class="text-xs font-normal text-sc-text-muted">(số ngày quá hạn thanh toán)</span></div>
      <table class="w-full text-sm mt-2">
        <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">NCC</th>
          <th v-for="[k, l] in B" :key="k" class="text-right">{{ l }}</th><th class="text-right pr-3">Tổng</th></tr></thead>
        <tbody>
          <tr v-for="g in aging.by_supplier" :key="g.supplier" class="border-t border-sc-border">
            <td class="p-2">{{ g.supplier_name || g.supplier }}</td>
            <td v-for="[k] in B" :key="k" class="text-right font-mono" :class="g[k] && k !== 'current' && k !== '0_30' && k !== 'unapplied' ? 'text-red-700' : (g[k] ? '' : 'text-sc-text-muted')">{{ g[k] ? fmtNumber(Math.round(g[k])) : '—' }}</td>
            <td class="text-right font-mono font-semibold pr-3">{{ fmtNumber(Math.round(g.total)) }}</td>
          </tr>
          <tr class="border-t-2 border-sc-border font-semibold">
            <td class="p-2">Tổng</td>
            <td v-for="[k] in B" :key="k" class="text-right font-mono">{{ fmtNumber(Math.round(aging.buckets[k] || 0)) }}</td>
            <td class="text-right font-mono pr-3">{{ fmtNumber(Math.round(aging.total_outstanding)) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
