<script setup>
import { csvSafe } from '../utils.js'
// F32 — Chi phí vật tư theo khoa: R-05 (khoa × tháng × nhóm), R-06 (top 20 vật tư), R-07 (so doanh thu BHYT, cần F31).
import { ref, computed, onMounted, watch } from 'vue'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import LinkAutocomplete from '../components/LinkAutocomplete.vue'
import { fmtNumber, fmtPct, fmtMonth } from '../utils'
import MonthInput from '../components/MonthInput.vue'

const toast = useToastStore()
const ym = (d) => d.toISOString().slice(0, 7)
const now = new Date()
const from = ref(ym(new Date(now.getFullYear(), 0, 15)))
const to = ref(ym(now))
const dept = ref('')
const group = ref('')
const tab = ref('r05')
const r05 = ref({ rows: [], total: 0 })
const r06 = ref([])
const r07 = ref(null)
const open = ref({})
const busy = ref(false)

const money = (v) => (v == null ? '—' : fmtNumber(Math.round(v)))
const pctCls = (p) => (p == null ? 'text-sc-text-muted' : p >= 100 ? 'text-red-700 font-semibold' : p >= 90 ? 'text-amber-700 font-semibold' : '')
const deptTotals = computed(() => {
  const m = {}
  for (const r of r05.value.rows) m[r.department] = (m[r.department] || 0) + r.value
  return Object.entries(m).sort((a, b) => b[1] - a[1])
})

async function load() {
  busy.value = true
  try {
    if (tab.value === 'r05') r05.value = await call('supplycore.utils.dept_cost.r05', { from_month: from.value, to_month: to.value, department: dept.value || undefined, item_group: group.value || undefined })
    else if (tab.value === 'r06') {
      if (!dept.value && deptTotals.value.length) dept.value = deptTotals.value[0][0]
      r06.value = dept.value ? await call('supplycore.utils.dept_cost.r06', { department: dept.value, from_month: from.value, to_month: to.value }) : []
    } else r07.value = await call('supplycore.utils.dept_cost.r07', { from_month: from.value, to_month: to.value, department: dept.value || undefined })
  } catch (e) { toast.error(e.message) }
  busy.value = false
}
function csv() {
  const lines = [['Khoa', 'Tháng', 'Nhóm', 'Giá trị', 'Ngân sách', '% NS', 'Cùng kỳ', '% so cùng kỳ'].join(',')]
  for (const r of r05.value.rows) for (const g of r.groups)
    // UX-R9-G4-05: tháng mm/yyyy, số thập phân dấu phẩy, ngân sách chưa đặt để trống (như màn hình)
    lines.push([r.department, fmtMonth(r.month), g.item_group || '(chưa phân nhóm)', Math.round(g.value), r.budget || '', dec(r.pct_budget),
      r.last_year == null ? '' : Math.round(r.last_year), dec(r.pct_yoy)].map((x) => `"${String(csvSafe(x)).replace(/"/g, '""')}"`).join(','))  // UX-V31-D19-01
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob(['﻿' + lines.join('\n')], { type: 'text/csv' }))
  a.download = `R-05_chi_phi_theo_khoa_${from.value}_${to.value}.csv`
  a.click()
}
const dec = (v) => (v == null ? '' : String(v).replace('.', ','))
// UX-R9-G4-05: Excel cho cả R-05 / R-06 / R-07 (máy chủ kiểm quyền, chặn công thức) — như Báo cáo kho R-01..R-04
const canExcel = computed(() => (tab.value === 'r05' && r05.value.rows.length) || (tab.value === 'r06' && r06.value.length && dept.value)
  || (tab.value === 'r07' && r07.value?.available && r07.value.rows?.length))
function excel() {
  const q = new URLSearchParams({ report: tab.value, from_month: from.value })
  if (to.value) q.append('to_month', to.value)
  if (dept.value) q.append('department', dept.value)
  if (tab.value === 'r05' && group.value) q.append('item_group', group.value)
  window.open(`/api/method/supplycore.utils.dept_cost.export_xlsx?${q}`, '_blank')
}
watch(tab, load)
onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Chi phí vật tư theo khoa" icon="bar-chart"
      subtitle="Giá vốn xuất kho. Kho khoa: ghi khi cấp (trừ hàng trả lại trong tháng trả). Tủ trực: theo cấu hình — khi bù hoặc khi tiêu hao." />

    <div class="sc-card p-4 flex flex-wrap items-end gap-3">
      <label class="text-xs">Từ tháng<MonthInput v-model="from" class="block mt-1" /></label>
      <label class="text-xs">Đến tháng<MonthInput v-model="to" class="block mt-1" /></label>
      <label class="text-xs w-64">Khoa<LinkAutocomplete v-model="dept" link-to="SC Department" class="mt-1" /></label>
      <label v-if="tab === 'r05'" class="text-xs w-56">Nhóm vật tư<LinkAutocomplete v-model="group" link-to="SC Item Group" class="mt-1" /></label>
      <button class="sc-btn-primary" :disabled="busy" @click="load"><Icon name="search" :size="14" /> Xem</button>
      <button v-if="canExcel" class="sc-btn-secondary" @click="excel"><Icon name="download" :size="14" /> Excel</button>
      <button v-if="tab === 'r05' && r05.rows.length" class="sc-btn-secondary" @click="csv"><Icon name="download" :size="14" /> CSV</button>
    </div>

    <div class="flex gap-1 border-b border-sc-border">
      <button v-for="t in [['r05', 'R-05 Chi phí theo khoa'], ['r06', 'R-06 Top 20 vật tư'], ['r07', 'R-07 So doanh thu BHYT']]" :key="t[0]"
        class="px-4 py-2 text-sm -mb-px border-b-2" :class="tab === t[0] ? 'border-sc-primary text-sc-primary font-semibold' : 'border-transparent text-sc-text-muted'"
        @click="tab = t[0]">{{ t[1] }}</button>
    </div>

    <div v-if="tab === 'r05'" class="sc-card overflow-x-auto">
      <table class="w-full text-sm">
        <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50">
          <th class="p-2">Khoa</th><th>Tháng</th><th class="text-right">Chi phí</th><th class="text-right">Ngân sách</th>
          <th class="text-right">% ngân sách</th><th class="text-right">Cùng kỳ năm trước</th><th class="text-right pr-3">% so cùng kỳ</th></tr></thead>
        <tbody>
          <template v-for="r in r05.rows" :key="r.department + r.month">
            <tr class="border-t border-sc-border cursor-pointer hover:bg-slate-50" @click="open[r.department + r.month] = !open[r.department + r.month]">
              <td class="p-2"><Icon :name="open[r.department + r.month] ? 'chevron-down' : 'chevron-right'" :size="12" /> {{ r.department }}</td>
              <td class="font-mono">{{ fmtMonth(r.month) }}</td>
              <td class="text-right font-mono">{{ money(r.value) }}</td>
              <td class="text-right font-mono text-sc-text-muted">{{ r.budget ? money(r.budget) : 'chưa đặt' }}</td>
              <td class="text-right font-mono" :class="pctCls(r.pct_budget)">{{ fmtPct(r.pct_budget) }}</td>
              <td class="text-right font-mono text-sc-text-muted">{{ money(r.last_year) }}</td>
              <td class="text-right font-mono pr-3">{{ r.pct_yoy == null ? '—' : (r.pct_yoy > 0 ? '+' : '') + fmtPct(r.pct_yoy) }}</td>
            </tr>
            <tr v-for="g in (open[r.department + r.month] ? r.groups : [])" :key="g.item_group" class="text-xs bg-slate-50/60">
              <td class="pl-8 py-1" colspan="2">{{ g.item_group || '(chưa phân nhóm)' }}</td>
              <td class="text-right font-mono">{{ money(g.value) }}</td><td colspan="4"></td>
            </tr>
          </template>
          <tr v-if="!r05.rows.length"><td colspan="7" class="p-6 text-center text-sc-text-muted">{{ busy ? 'Đang tải…' : 'Không có chi phí trong kỳ' }}</td></tr>
          <tr v-else class="border-t-2 border-sc-border font-semibold"><td class="p-2" colspan="2">Tổng</td><td class="text-right font-mono">{{ money(r05.total) }}</td><td colspan="4"></td></tr>
        </tbody>
      </table>
    </div>

    <div v-else-if="tab === 'r06'" class="sc-card overflow-x-auto">
      <div class="p-3 text-sm text-sc-text-muted">Khoa: <b class="text-sc-text">{{ dept || '—' }}</b></div>
      <table class="w-full text-sm">
        <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">#</th><th>Vật tư</th><th class="text-right">SL</th>
          <th class="text-right">Chi phí</th><th class="w-64 pl-4">Tỷ trọng</th></tr></thead>
        <tbody>
          <tr v-for="(r, i) in r06" :key="r.item" class="border-t border-sc-border">
            <td class="p-2 text-sc-text-muted">{{ i + 1 }}</td>
            <td><span class="font-mono text-xs">{{ r.item }}</span> · {{ r.item_name }}</td>
            <td class="text-right font-mono">{{ fmtNumber(r.qty) }} {{ r.uom }}</td>
            <td class="text-right font-mono">{{ money(r.value) }}</td>
            <td class="pl-4"><div class="flex items-center gap-2"><div class="h-2 rounded bg-teal-700" :style="{ width: `${Math.max(2, r.share * 1.6)}px` }"></div><span class="text-xs font-mono">{{ fmtPct(r.share) }}</span></div></td>
          </tr>
          <tr v-if="!r06.length"><td colspan="5" class="p-6 text-center text-sc-text-muted">Chọn khoa rồi bấm Xem</td></tr>
        </tbody>
      </table>
    </div>

    <div v-else class="sc-card p-4 text-sm">
      <div v-if="r07 && !r07.available" class="flex items-center gap-2 text-sc-text-muted"><Icon name="info" :size="16" /> {{ r07.message }}</div>
      <table v-else-if="r07" class="w-full text-sm">
        <thead><tr class="text-left text-xs text-sc-text-muted"><th>Khoa</th><th class="text-right">Chi phí thực</th><th class="text-right">BHYT thanh toán</th><th class="text-right">Chênh</th></tr></thead>
        <tbody><tr v-for="r in r07.rows" :key="r.department" class="border-t border-sc-border">
          <td class="py-1.5">{{ r.department }}</td><td class="text-right font-mono">{{ money(r.cost) }}</td><td class="text-right font-mono">{{ money(r.bhyt) }}</td>
          <td class="text-right font-mono" :class="r.diff < 0 ? 'text-red-700' : ''">{{ money(r.diff) }}</td></tr></tbody>
      </table>
    </div>
  </div>
</template>
