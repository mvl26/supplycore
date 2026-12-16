<script setup>
// F30 R-10 — So sánh tiêu hao thực (F31) với định mức theo khoa, dịch vụ, tháng.
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import LinkAutocomplete from '../components/LinkAutocomplete.vue'
import { fmtNumber, fmtPct } from '../utils'
import MonthInput from '../components/MonthInput.vue'

const router = useRouter()
const toast = useToastStore()
const d = new Date()
const month = ref(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`)
const dept = ref('')
const onlyOver = ref(false)
const data = ref(null)
async function load() {
  try { data.value = await call('supplycore.utils.consumption_norm.r10', { month: month.value, department: dept.value || undefined }) } catch (e) { toast.error(e.message) }
}
const rows = computed(() => (data.value?.rows || []).filter(r => !onlyOver.value || r.exceeded))
const n = (v) => fmtNumber(Math.round((v || 0) * 100) / 100)
watch([month, dept], load)
onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="R-10 Tiêu hao thực so với định mức" icon="bar-chart"
      subtitle="Số ca và tiêu hao lấy từ dữ liệu HIS theo lượt khám; định mức theo phiên bản hiệu lực trong tháng." />
    <!-- UX-V14-08: cảnh báo vượt định mức chỉ gửi khi hết tháng — nói rõ để người xem không tìm cảnh báo của tháng đang chạy -->
    <div class="sc-card p-3 text-sm text-sc-text-muted">
      Dòng tô đỏ vượt dung sai. Cảnh báo gộp theo khoa gửi Trưởng khoa <b>ngày 01 tháng sau</b> cho cả tháng
      (tháng đang chạy chưa có cảnh báo, số liệu còn thay đổi).
    </div>
    <div class="sc-card p-4 flex flex-wrap items-end gap-3">
      <label class="text-xs">Tháng<MonthInput v-model="month" class="block mt-1" /></label>
      <label class="text-xs w-64">Khoa<LinkAutocomplete v-model="dept" link-to="SC Department" class="mt-1" /></label>
      <label class="text-sm flex items-center gap-1"><input v-model="onlyOver" type="checkbox" /> Chỉ dòng vượt định mức</label>
    </div>
    <div v-if="data && !data.available" class="sc-card p-4 text-sm text-amber-800 bg-amber-50">
      Chưa có dữ liệu tiêu hao theo lượt khám từ HIS (F31). Báo cáo sẽ có số liệu khi tích hợp HIS gửi dữ liệu.
    </div>
    <div class="sc-card overflow-x-auto">
      <table class="w-full text-sm">
        <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">Khoa</th><th>Dịch vụ</th><th>Vật tư / nhóm</th>
          <th class="text-right">Số ca</th><th class="text-right">Thực tế</th><th class="text-right">Theo định mức</th>
          <th class="text-right">Thực tế / ca</th><th class="text-right">Định mức / ca</th><th class="text-right pr-3">Chênh</th></tr></thead>
        <tbody>
          <tr v-for="(r, i) in rows" :key="i" class="border-t border-sc-border" :class="r.exceeded ? 'bg-red-50' : ''">
            <td class="p-2">{{ r.department }}</td>
            <td><a v-if="r.norm" class="text-sc-royal hover:underline cursor-pointer" @click="router.push(`/doc/SC Consumption Norm/${r.norm}`)">{{ r.service_name }}</a><span v-else>{{ r.service_name }}</span>
              <span v-if="r.version" class="text-xs text-sc-text-muted"> · PB {{ r.version }}</span></td>
            <td :class="r.outside ? 'text-amber-700' : ''">{{ r.line }}</td>
            <td class="text-right">{{ r.cases }}</td>
            <td class="text-right font-mono">{{ n(r.actual) }}</td>
            <td class="text-right font-mono">{{ n(r.expected) }}</td>
            <td class="text-right font-mono">{{ n(r.per_case) }}</td>
            <td class="text-right font-mono">{{ n(r.norm_per_case) }}</td>
            <td class="text-right font-mono pr-3" :class="r.exceeded ? 'text-red-700 font-semibold' : ''">{{ r.diff_pct === null || r.diff_pct === undefined ? '—' : (r.diff_pct > 0 ? '+' : '') + fmtPct(r.diff_pct) }}</td>
          </tr>
          <tr v-if="!rows.length"><td colspan="9" class="p-6 text-center text-sc-text-muted">Không có số liệu</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
