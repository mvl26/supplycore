<script setup>
// F17 — Tình hình thực hiện hợp đồng: theo HĐ, vật tư — số lượng HĐ, đã đặt, đã nhận, còn lại, % , hết hạn.
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtDate, fmtVND } from '../utils'

const router = useRouter()
const toast = useToastStore()
const rows = ref([])
const q = ref('')
const onlyWarn = ref(false)
async function load() {
  try { rows.value = await call('supplycore.utils.po_source.contract_execution') } catch (e) { toast.error(e.message) }
}
onMounted(load)
const shown = computed(() => rows.value.filter(r =>
  (!onlyWarn.value || r.low || (r.days_left !== null && r.days_left < 30)) &&
  (!q.value || `${r.contract_number} ${r.supplier_name} ${r.item_code} ${r.item_name}`.toLowerCase().includes(q.value.toLowerCase()))))
const n = (v) => Number(v || 0).toLocaleString('vi-VN', { maximumFractionDigits: 2 })
</script>

<template>
  <div>
    <PageHeader title="Tình hình thực hiện hợp đồng" icon="bar-chart"
      subtitle="Số lượng hợp đồng, đã đặt (PO đã gửi + lệnh giao đã duyệt), đã nhận, còn lại và phần tùy chọn mua thêm.">
      <template #actions>
        <input v-model="q" class="sc-input w-64" placeholder="Tìm số HĐ, NCC, vật tư…" />
        <label class="text-sm flex items-center gap-1"><input v-model="onlyWarn" type="checkbox" /> Chỉ HĐ cần chú ý</label>
        <button class="sc-btn-secondary text-sm" @click="load"><Icon name="rotate-cw" :size="14" /> Tải lại</button>
      </template>
    </PageHeader>
    <div class="sc-card p-0 overflow-x-auto">
      <table class="sc-table">
        <thead><tr><th>Hợp đồng</th><th>Vật tư</th><th class="text-right">SL HĐ</th><th class="text-right">Đã đặt</th>
          <th class="text-right">Đã nhận</th><th class="text-right">Còn lại</th><th class="text-right">Tùy chọn đã dùng</th>
          <th class="text-right">Đơn giá</th><th>% đã đặt</th><th>Hết hạn</th></tr></thead>
        <tbody>
          <tr v-for="r in shown" :key="r.fc_item">
            <td><button class="text-left hover:underline" @click="router.push(`/doc/Framework%20Contract/${encodeURIComponent(r.framework_contract)}`)">
              <div class="font-medium">{{ r.contract_number }}</div><div class="text-xs text-sc-text-muted">{{ r.supplier_name }}</div></button></td>
            <td><div>{{ r.item_name }}</div><div class="text-xs font-mono text-sc-text-muted">{{ r.item_code }}</div></td>
            <td class="text-right">{{ n(r.contract_qty) }}</td>
            <td class="text-right">{{ n(r.ordered_qty) }}</td>
            <td class="text-right">{{ n(r.qty_received) }}</td>
            <td class="text-right" :class="r.low ? 'text-sc-critical font-semibold' : ''">{{ n(r.remaining_qty) }}</td>
            <td class="text-right">{{ r.option_pct ? `${n(r.option_qty_used)} / ${n(r.contract_qty * r.option_pct / 100)}` : '—' }}</td>
            <td class="text-right">{{ fmtVND(r.unit_price) }}</td>
            <td class="w-36"><div class="h-2 rounded bg-sc-bg overflow-hidden" role="img" :aria-label="`${r.value_pct}% đã đặt`">
              <div class="h-2 bg-sc-royal" :style="{ width: Math.min(100, r.value_pct) + '%' }" /></div>
              <div class="text-xs text-sc-text-muted mt-0.5">{{ r.value_pct }}%</div></td>
            <td :class="r.days_left !== null && r.days_left < 30 ? 'text-amber-600 font-medium' : ''">{{ fmtDate(r.valid_to) }}
              <div class="text-xs">{{ r.days_left !== null ? (r.days_left < 0 ? 'đã hết hạn' : `còn ${r.days_left} ngày`) : '' }}</div></td>
          </tr>
          <tr v-if="!shown.length"><td colspan="10" class="p-6 text-sm text-sc-text-muted">Không có dòng nào.</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
