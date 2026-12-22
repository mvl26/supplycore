<script setup>
// F15 — So sánh giá trúng thầu qua các kỳ: vật tư, kỳ, nhà thầu, đơn giá, chênh lệch % so với kỳ trước.
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtNumber, fmtVND, fmtDate } from '../utils'

const router = useRouter()
const toast = useToastStore()
const item = ref('')
const rows = ref([])
const loading = ref(false)
async function load() {
  loading.value = true
  try { rows.value = await call('supplycore.utils.award.price_history', { item: item.value || null }) }
  catch (e) { toast.error(e.message) } finally { loading.value = false }
}
onMounted(load)
</script>

<template>
  <div>
    <PageHeader title="So sánh giá trúng thầu qua các kỳ" icon="bar-chart"
      subtitle="Đơn giá trúng thầu của từng vật tư theo quyết định, chênh lệch so với kỳ trước." />
    <div class="sc-card p-4 mb-3 flex flex-wrap items-center gap-2">
      <input v-model="item" class="sc-input text-sm min-w-[240px]" placeholder="Mã vật tư (trống = tất cả)" @keyup.enter="load" />
      <button class="sc-btn-primary text-sm" @click="load"><Icon name="search" :size="14" /> Xem</button>
    </div>
    <div class="sc-card overflow-x-auto">
      <table class="sc-table w-full">
        <thead><tr><th>Vật tư</th><th>Ngày QĐ</th><th>Số QĐ</th><th>Nhà thầu</th><th>Hãng</th><th class="text-right">SL</th>
          <th class="text-right">Đơn giá</th><th class="text-right">Kỳ trước</th><th class="text-right">Chênh lệch</th></tr></thead>
        <tbody>
          <tr v-if="loading"><td colspan="9" class="text-center py-6 text-sc-text-muted">Đang tải…</td></tr>
          <tr v-else-if="!rows.length"><td colspan="9" class="text-center py-6 text-sc-text-muted">Chưa có kết quả trúng thầu</td></tr>
          <tr v-for="(r, i) in rows" :key="i">
            <td><span class="font-mono text-xs">{{ r.item }}</span> {{ r.item_name }}</td><td>{{ fmtDate(r.decision_date) }}</td>
            <td class="text-sc-royal cursor-pointer" @click="router.push(`/doc/SC Award Decision/${r.decision}`)">{{ r.decision_no }}</td>
            <td>{{ r.supplier_name }}</td><td>{{ r.brand }}</td><td class="text-right">{{ fmtNumber(r.qty) }}</td>
            <td class="text-right font-medium">{{ fmtVND(r.rate) }}</td><td class="text-right">{{ r.prev_rate ? fmtVND(r.prev_rate) : '—' }}</td>
            <td class="text-right" :class="r.diff_pct > 0 ? 'text-sc-critical' : r.diff_pct < 0 ? 'text-green-600' : ''">
              {{ r.diff_pct === null || r.diff_pct === undefined ? '—' : (r.diff_pct > 0 ? '+' : '') + Number(r.diff_pct).toLocaleString('vi-VN', { maximumFractionDigits: 2 }) + '%' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
