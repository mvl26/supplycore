<script setup>
// F18 — Bảng tổng hợp dự trù: vật tư × khoa (dự trù / duyệt), đề xuất mua.
import { ref, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { call, getList } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import { fmtNumber, fmtVND } from '../utils'

const router = useRouter()
const route = useRoute()
const toast = useToastStore()
const list = ref([])
const current = ref(route.query.c || '')
const data = ref(null)
async function load() {
  list.value = await getList('SC Forecast Consolidation', { fields: ['name', 'title', 'status'], order_by: 'creation desc', limit: 30 })
  if (!current.value && list.value.length) current.value = list.value[0].name
}
async function loadMatrix() {
  if (!current.value) return
  try { data.value = await call('supplycore.utils.dept_forecast.matrix', { consolidation: current.value }) } catch (e) { toast.error(e.message) }
}
onMounted(async () => { try { await load(); await loadMatrix() } catch (e) { toast.error(e.message) } })
watch(current, () => { router.replace({ query: { c: current.value } }); loadMatrix() })
</script>

<template>
  <div>
    <PageHeader title="Bảng tổng hợp dự trù" icon="bar-chart" subtitle="Số lượng dự trù / duyệt của từng khoa theo vật tư và đề xuất mua.">
      <template #actions>
        <select v-model="current" class="sc-input text-sm min-w-[260px]">
          <option v-for="c in list" :key="c.name" :value="c.name">{{ c.name }} — {{ c.title }} ({{ c.status }})</option>
        </select>
        <button v-if="current" class="sc-btn-secondary text-sm" @click="router.push(`/doc/SC Forecast Consolidation/${current}`)">Mở đợt</button>
      </template>
    </PageHeader>
    <div v-if="data" class="sc-card overflow-x-auto">
      <table class="sc-table w-full text-sm">
        <thead><tr><th>Vật tư</th><th v-for="d in data.departments" :key="d" class="text-right">{{ d }}</th>
          <th class="text-right">Σ duyệt</th><th class="text-right">Tồn kho chính</th><th class="text-right">Đề xuất mua</th><th class="text-right">Thành tiền</th></tr></thead>
        <tbody>
          <tr v-if="!data.lines.length"><td :colspan="data.departments.length + 5" class="text-center py-6 text-sc-text-muted">Chưa tổng hợp</td></tr>
          <tr v-for="l in data.lines" :key="l.item">
            <td class="min-w-[220px]"><span class="font-mono text-xs">{{ l.item }}</span> {{ l.item_name }}</td>
            <td v-for="d in data.departments" :key="d" class="text-right">
              <template v-if="l.cells[d]">{{ fmtNumber(l.cells[d].req) }}<span v-if="l.cells[d].appr !== null && l.cells[d].appr !== undefined && l.cells[d].appr !== l.cells[d].req" class="text-xs text-sc-text-muted"> → {{ fmtNumber(l.cells[d].appr) }}</span></template>
              <span v-else class="text-sc-text-muted">—</span>
            </td>
            <td class="text-right">{{ fmtNumber(l.approved_total) }}</td><td class="text-right">{{ fmtNumber(l.main_stock) }}</td>
            <td class="text-right font-semibold">{{ fmtNumber(l.proposed_qty) }}</td><td class="text-right">{{ fmtVND(l.est_amount) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
