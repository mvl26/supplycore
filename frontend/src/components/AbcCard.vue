<script setup>
// F38 — Thẻ dashboard cho GĐ: phân tích ABC-VEN đã chốt gần nhất.
import { ref, onMounted } from 'vue'
import { call } from '../api'
import { fmtNumber, fmtDate, fmtPct } from '../utils'  // UX-R10-G4-09

const data = ref(null)
onMounted(async () => {
  try { data.value = await call('supplycore.utils.abc_analysis.dashboard_card') } catch { data.value = null }
})
// UX-R6-R6-G4-06: dấu phẩy thập phân kiểu Việt (238,0 tr), không toFixed
const short = (v) => (Math.abs(v) >= 1e9 ? `${(v / 1e9).toLocaleString('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} tỷ` : Math.abs(v) >= 1e6 ? `${(v / 1e6).toLocaleString('vi-VN', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} tr` : fmtNumber(Math.round(v || 0)))
</script>

<template>
  <div v-if="data" class="sc-card p-5 mb-5">
    <div class="flex items-center justify-between mb-3">
      <h3 class="font-semibold text-sc-text">Danh mục theo ABC-VEN — {{ fmtDate(data.from_date) }} đến {{ fmtDate(data.to_date) }}</h3>
      <router-link :to="`/abc-analysis?name=${data.name}&tab=r14`" class="text-xs text-sc-royal hover:underline">Xem ma trận R-14 →</router-link>
    </div>
    <div class="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
      <div><div class="text-xs text-sc-text-muted">Tổng giá trị ({{ data.basis.toLowerCase() }})</div><div class="text-lg font-semibold">{{ short(data.total_value) }}</div></div>
      <div><div class="text-xs text-sc-text-muted">Nhóm A</div><div class="text-lg font-semibold">{{ data.count_a }} mã · {{ fmtPct(data.a_pct, 2) }}</div></div>
      <div><div class="text-xs text-sc-text-muted">AN — giá trị lớn, không thiết yếu</div>
        <div class="text-lg font-semibold" :class="data.an.count ? 'text-amber-700' : ''">{{ data.an.count || 0 }} mã · {{ short(data.an.value || 0) }}</div></div>
      <div><div class="text-xs text-sc-text-muted">Không phát sinh / chưa VEN</div>
        <div class="text-lg font-semibold">{{ data.unused_count }} mã · {{ fmtPct(data.unclassified_ven_pct, 2) }}</div></div>
    </div>
  </div>
</template>
