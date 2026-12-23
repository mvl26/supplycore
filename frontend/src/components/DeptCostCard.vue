<script setup>
// F32 — Thẻ dashboard: chi phí vật tư tháng này so ngân sách (Trưởng khoa thấy khoa mình).
import { ref, onMounted } from 'vue'
import { call } from '../api'
import { fmtNumber, fmtPct } from '../utils'  // UX-R10-G4-09

const data = ref(null)
onMounted(async () => {
  try { data.value = await call('supplycore.utils.dept_cost.dashboard_card') } catch { data.value = null }
})
// UX-R6-R6-G4-06: dấu phẩy thập phân kiểu Việt (238,0 tr), không toFixed
const short = (v) => (Math.abs(v) >= 1e9 ? `${(v / 1e9).toLocaleString('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} tỷ` : Math.abs(v) >= 1e6 ? `${(v / 1e6).toLocaleString('vi-VN', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} tr` : fmtNumber(v))
const tone = (p) => (p == null ? 'bg-teal-700' : p >= 100 ? 'bg-red-600' : p >= 90 ? 'bg-amber-500' : 'bg-teal-700')
</script>

<template>
  <div v-if="data && data.rows.length" class="sc-card p-5 mb-5">
    <div class="flex items-center justify-between mb-3">
      <h3 class="font-semibold text-sc-text">Chi phí vật tư theo khoa — tháng {{ data.month.slice(5) }}/{{ data.month.slice(0, 4) }}</h3>
      <router-link to="/dept-cost" class="text-xs text-sc-royal hover:underline">Xem R-05 →</router-link>
    </div>
    <div class="space-y-2.5">
      <div v-for="r in data.rows" :key="r.department" class="grid grid-cols-[minmax(0,12rem)_1fr_auto] items-center gap-3 text-sm">
        <span class="truncate" :title="r.department">{{ r.department }}</span>
        <div class="relative h-2.5 rounded bg-slate-100" :title="r.budget ? `${fmtPct(r.pct, 2)} ngân sách` : 'Chưa đặt ngân sách'">
          <div class="absolute inset-y-0 left-0 rounded" :class="tone(r.pct)"
            :style="{ width: `${r.budget ? Math.min(100, r.pct) : Math.min(100, (r.value / data.rows[0].value) * 100)}%` }"></div>
        </div>
        <span class="font-mono text-xs text-right w-44">
          {{ short(r.value) }}<template v-if="r.budget"> / {{ short(r.budget) }} · <b :class="r.pct >= 100 ? 'text-red-700' : r.pct >= 90 ? 'text-amber-700' : ''">{{ fmtPct(r.pct, 2) }}</b></template>
          <span v-else class="text-sc-text-muted"> · chưa đặt NS</span>
        </span>
      </div>
    </div>
  </div>
</template>
