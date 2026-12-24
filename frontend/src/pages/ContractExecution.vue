<script setup>
import { statusLabel } from '../modules'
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
const view = ref('qty')
const vrows = ref([])
async function load() {
  try {
    rows.value = await call('supplycore.utils.po_source.contract_execution')
    vrows.value = await call('supplycore.utils.supplier_recon.contract_value_execution')  // F35 R-09
  } catch (e) { toast.error(e.message) }
}
const vshown = computed(() => vrows.value.filter(r => !q.value || `${r.contract_number} ${r.supplier_name}`.toLowerCase().includes(q.value.toLowerCase())))
onMounted(load)
const shown = computed(() => rows.value.filter(r =>
  (!onlyWarn.value || r.low || (r.days_left !== null && r.days_left < 30)) &&
  (!q.value || `${r.contract_number} ${r.supplier_name} ${r.item_code} ${r.item_name} ${(r.sizes || []).map(s => s.item_code + ' ' + (s.size_label || '')).join(' ')}`.toLowerCase().includes(q.value.toLowerCase()))))
const n = (v) => Number(v || 0).toLocaleString('vi-VN', { maximumFractionDigits: 2 })
// F39: dòng nhiều cỡ — dòng tổng (khối lượng chung) mở ra thấy đã đặt / đã nhận từng cỡ
const open = ref({})
const toggle = (k) => { open.value = { ...open.value, [k]: !open.value[k] } }
</script>

<template>
  <div>
    <PageHeader title="Tình hình thực hiện hợp đồng" icon="bar-chart"
      subtitle="Số lượng hợp đồng, đã đặt (đơn mua đã duyệt + lệnh giao đã duyệt), đã nhận, còn lại và phần tùy chọn mua thêm.">
      <template #actions>
        <input v-model="q" class="sc-input w-64" placeholder="Tìm số HĐ, NCC, vật tư…" />
        <div class="inline-flex rounded-lg border border-sc-border overflow-hidden text-sm" role="tablist">
          <button :class="view === 'qty' ? 'bg-sc-royal text-white' : ''" class="px-3 py-1.5" @click="view = 'qty'">Theo số lượng</button>
          <button :class="view === 'value' ? 'bg-sc-royal text-white' : ''" class="px-3 py-1.5" @click="view = 'value'">Theo giá trị (R-09)</button>
        </div>
        <label v-if="view === 'qty'" class="text-sm flex items-center gap-1"><input v-model="onlyWarn" type="checkbox" /> Chỉ HĐ cần chú ý</label>
        <button class="sc-btn-secondary text-sm" @click="load"><Icon name="rotate-cw" :size="14" /> Tải lại</button>
      </template>
    </PageHeader>
    <div v-if="view === 'value'" class="sc-card p-0 overflow-x-auto">
      <table class="sc-table">
        <thead><tr><th>Hợp đồng</th><th class="text-right">Giá trị HĐ</th><th class="text-right" title="Mặt hàng thêm bằng phụ lục — ngoài hạn mức gốc">Thêm theo phụ lục</th><th class="text-right">Đã nhận</th><th>% thực hiện</th>
          <th class="text-right">Đã hóa đơn</th><th class="text-right">Đã thanh toán</th><th class="text-right">Còn phải trả</th>
          <th class="text-right">Tạm ứng chưa trừ</th><th class="text-right">Còn lại</th><th>Hết hạn</th></tr></thead>
        <tbody>
          <tr v-for="r in vshown" :key="r.framework_contract">
            <td><button class="text-left hover:underline" @click="router.push(`/doc/Framework%20Contract/${encodeURIComponent(r.framework_contract)}`)">
              <div class="font-medium">{{ r.contract_number || r.framework_contract }}</div><div class="text-xs text-sc-text-muted">{{ r.supplier_name }}</div></button></td>
            <td class="text-right">{{ fmtVND(r.total_value) }}</td>
            <td class="text-right">{{ Number(r.amendment_added_value) ? fmtVND(r.amendment_added_value) : '—' }}</td><!-- FC-OPT-ADD -->
            <td class="text-right">{{ fmtVND(r.received) }}</td>
            <td class="w-32"><div class="h-2 rounded bg-sc-bg overflow-hidden" role="img" :aria-label="`${r.received_pct}% đã nhận`">
              <div class="h-2 bg-sc-royal" :style="{ width: Math.min(100, r.received_pct) + '%' }" /></div>
              <div class="text-xs text-sc-text-muted mt-0.5">{{ r.received_pct }}%</div></td>
            <td class="text-right">{{ fmtVND(r.invoiced) }}</td>
            <td class="text-right">{{ fmtVND(r.paid) }}</td>
            <td class="text-right" :class="r.unpaid > 0.5 ? 'font-semibold' : 'text-sc-text-muted'">{{ fmtVND(r.unpaid) }}</td>
            <td class="text-right">{{ r.advance_open ? fmtVND(r.advance_open) : '—' }}</td>
            <td class="text-right">{{ fmtVND(r.remaining) }}</td>
            <td>{{ fmtDate(r.valid_to) }}
              <!-- UX-V54-03: hợp đồng không còn chạy thì ghi trạng thái -->
              <div v-if="['Terminated', 'Liquidated', 'Expired', 'Exhausted'].includes(r.status)" class="text-xs text-sc-text-muted">{{ statusLabel(r.status) }}</div></td>
          </tr>
          <tr v-if="!vshown.length"><td colspan="11" class="p-6 text-sm text-sc-text-muted">Không có hợp đồng nào.</td></tr>
        </tbody>
      </table>
    </div>
    <div v-else class="sc-card p-0 overflow-x-auto">
      <table class="sc-table">
        <thead><tr><th>Hợp đồng</th><th>Vật tư</th><th class="text-right">SL HĐ</th><th class="text-right">Đã đặt</th>
          <th class="text-right">Đã nhận</th><th class="text-right">Còn lại</th><th class="text-right" title="Mua thêm vượt số lượng hợp đồng theo % tùy chọn: đã dùng / tối đa (còn được)">Mua thêm (tùy chọn)</th>
          <th class="text-right">Đơn giá</th><th>% đã đặt</th><th>Hết hạn</th></tr></thead>
        <tbody>
          <template v-for="r in shown" :key="r.fc_item">
          <tr>
            <td><button class="text-left hover:underline" @click="router.push(`/doc/Framework%20Contract/${encodeURIComponent(r.framework_contract)}`)">
              <div class="font-medium">{{ r.contract_number }}</div><div class="text-xs text-sc-text-muted">{{ r.supplier_name }}</div></button></td>
            <td><div>{{ r.item_name }}</div><div class="text-xs font-mono text-sc-text-muted">{{ r.item_code }}</div>
              <span v-if="r.added_by_amendment" class="sc-badge sc-badge-warning text-[10px] mt-0.5" :title="`Phụ lục ${r.source_amendment || ''} — ngoài hạn mức giá trị gốc`">Thêm theo phụ lục</span>
              <button v-if="r.is_multi_size" class="text-xs text-sc-royal hover:underline mt-0.5" :aria-expanded="!!open[r.fc_item]"
                @click="toggle(r.fc_item)">{{ open[r.fc_item] ? '▾' : '▸' }} {{ r.sizes.length }} cỡ — dùng chung khối lượng</button></td>
            <td class="text-right">{{ n(r.contract_qty) }}</td>
            <td class="text-right">{{ n(r.ordered_qty) }}</td>
            <td class="text-right">{{ n(r.qty_received) }}</td>
            <td class="text-right" :class="r.low ? 'text-sc-critical font-semibold' : ''">{{ n(r.remaining_qty) }}</td>
            <td class="text-right">
              <template v-if="r.option_pct"><div>{{ n(r.option_qty_used) }} / {{ n(r.option_cap ?? (r.contract_qty * r.option_pct / 100)) }}</div>
                <div class="text-xs text-sc-text-muted">{{ n(r.option_pct) }}% ≈ {{ n(r.option_cap_qty) }} {{ r.uom || '' }} · còn {{ n(r.option_remaining_qty) }}</div></template>
              <span v-else>—</span></td>
            <td class="text-right">{{ fmtVND(r.unit_price) }}</td>
            <td class="w-36"><div class="h-2 rounded bg-sc-bg overflow-hidden" role="img" :aria-label="`${r.value_pct}% đã đặt`">
              <div class="h-2 bg-sc-royal" :style="{ width: Math.min(100, r.value_pct) + '%' }" /></div>
              <div class="text-xs text-sc-text-muted mt-0.5">{{ r.value_pct }}%</div></td>
            <td :class="r.days_left !== null && r.days_left < 30 ? 'text-amber-600 font-medium' : ''">{{ fmtDate(r.valid_to) }}
              <div class="text-xs">{{ r.days_left !== null ? (r.days_left < 0 ? 'đã hết hạn' : `còn ${r.days_left} ngày`) : '' }}</div></td>
          </tr>
          <template v-if="r.is_multi_size && open[r.fc_item]">
            <tr v-for="s in r.sizes" :key="r.fc_item + s.item_code" class="bg-sc-bg/40 text-sm">
              <td></td>
              <td class="pl-6"><div>{{ s.size_label ? `Cỡ ${s.size_label}` : 'Mã gốc' }} · {{ s.item_name }}</div>
                <div class="text-xs font-mono text-sc-text-muted">{{ s.item_code }}</div></td>
              <td class="text-right text-sc-text-muted">—</td>
              <td class="text-right">{{ n(s.ordered_qty) }}</td>
              <td class="text-right">{{ n(s.qty_received) }}</td>
              <td colspan="5" class="text-xs text-sc-text-muted">Còn lại tính chung cho cả dòng</td>
            </tr>
          </template>
          </template>
          <tr v-if="!shown.length"><td colspan="10" class="p-6 text-sm text-sc-text-muted">Không có dòng nào.</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
