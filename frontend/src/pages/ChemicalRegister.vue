<script setup>
import DateInput from '../components/DateInput.vue'
// F37 — R-11 Sổ theo dõi hóa chất (nhập, xuất, tồn theo hóa chất, CAS, kho — cùng nguồn với R-02) và R-12 Tồn trữ so với ngưỡng.
import { ref, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import LinkAutocomplete from '../components/LinkAutocomplete.vue'
import { fmtNumber, fmtPct } from '../utils'

const router = useRouter()
const toast = useToastStore()
const tab = ref('r11')
const d = new Date()
const from = ref(`${d.getFullYear()}-01-01`)
const to = ref(d.toISOString().slice(0, 10))
const wh = ref('')
const view = ref('item')
const reg = ref({ rows: [], by_cas: [] })
const thr = ref({ per_warehouse: [], per_cas: [] })
const n = (v) => fmtNumber(Math.round((v || 0) * 1000) / 1000)
const CTRL = { 'Kiểm soát đặc biệt': 'sc-badge-critical', 'Cấm': 'sc-badge-critical', 'Có điều kiện': 'sc-badge-warning', 'Không': 'sc-badge-neutral' }

async function loadReg() {
  try { reg.value = await call('supplycore.utils.chemical.register', { from_date: from.value, to_date: to.value, warehouse: wh.value || undefined }) }
  catch (e) { toast.error(e.message) }
}
async function loadThr() {
  try { thr.value = await call('supplycore.utils.chemical.thresholds') } catch (e) { toast.error(e.message) }
}
watch([from, to, wh], loadReg)
watch(tab, (t) => { if (t === 'r12') loadThr() })
onMounted(loadReg)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Sổ theo dõi hóa chất" icon="flask-conical"
      subtitle="Luật Hóa chất 2025: sổ nhập, xuất, tồn theo hóa chất và số CAS (R-11, cùng nguồn với Nhập xuất tồn R-02); tồn trữ so với tối đa từng kho và ngưỡng phải lập kế hoạch phòng ngừa, ứng phó sự cố (R-12)." />
    <div class="flex gap-2">
      <button :class="tab === 'r11' ? 'sc-btn-primary' : 'sc-btn-secondary'" @click="tab = 'r11'">R-11 Sổ theo dõi</button>
      <button :class="tab === 'r12' ? 'sc-btn-primary' : 'sc-btn-secondary'" @click="tab = 'r12'">R-12 Tồn trữ so với ngưỡng</button>
      <div class="flex-1"></div>
      <button class="sc-btn-secondary" @click="router.push('/list/SC Chemical Incident')">Sự cố hóa chất</button>
      <button class="sc-btn-secondary" @click="router.push('/list/SC Chemical Regulation List')">Danh mục theo văn bản</button>
    </div>

    <template v-if="tab === 'r11'">
      <div class="sc-card p-4 flex flex-wrap items-end gap-3">
        <label class="text-xs">Từ ngày<DateInput v-model="from" input-class="sc-input block mt-1" /></label>
        <label class="text-xs">Đến ngày<DateInput v-model="to" input-class="sc-input block mt-1" /></label>
        <label class="text-xs w-64">Kho<LinkAutocomplete v-model="wh" link-to="SC Warehouse" class="mt-1" /></label>
        <div class="flex-1"></div>
        <label class="text-sm flex items-center gap-1"><input v-model="view" type="radio" value="item" /> Theo hóa chất, kho</label>
        <label class="text-sm flex items-center gap-1"><input v-model="view" type="radio" value="cas" /> Theo số CAS</label>
      </div>
      <div class="sc-card overflow-x-auto">
        <table v-if="view === 'item'" class="w-full text-sm">
          <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50">
            <th class="p-2">Hóa chất</th><th>CAS</th><th>GHS</th><th>Danh mục</th><th>Kho</th>
            <th class="text-right">Đầu kỳ</th><th class="text-right">Nhập</th><th class="text-right">Xuất</th><th class="text-right pr-3">Cuối kỳ</th></tr></thead>
          <tbody>
            <tr v-for="(r, i) in reg.rows" :key="i" class="border-t border-sc-border">
              <td class="p-2"><a class="text-sc-royal hover:underline cursor-pointer" @click="router.push(`/doc/SC Item/${r.item}`)">{{ r.item_name }}</a>
                <span class="text-xs text-sc-text-muted"> · {{ r.uom }}</span></td>
              <td class="font-mono text-xs">{{ r.cas || '—' }}</td>
              <td class="text-xs">{{ r.ghs }}</td>
              <td><span class="sc-badge" :class="CTRL[r.control_list] || 'sc-badge-neutral'">{{ r.control_list || 'Không' }}</span></td>
              <td class="text-xs">{{ r.warehouse }}</td>
              <td class="text-right font-mono">{{ n(r.opening_qty) }}</td><td class="text-right font-mono">{{ n(r.in_qty) }}</td>
              <td class="text-right font-mono">{{ n(r.out_qty) }}</td><td class="text-right font-mono pr-3 font-semibold">{{ n(r.closing_qty) }}</td>
            </tr>
            <tr v-if="!reg.rows.length"><td colspan="9" class="p-6 text-center text-sc-text-muted">Không có phát sinh hóa chất trong kỳ</td></tr>
          </tbody>
        </table>
        <table v-else class="w-full text-sm">
          <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">Số CAS</th><th>Vật tư</th>
            <th class="text-right">Đầu kỳ</th><th class="text-right">Nhập</th><th class="text-right">Xuất</th><th class="text-right pr-3">Cuối kỳ</th>
            <th class="text-right pr-3" title="Chuyển giữa các kho trong bệnh viện — không tính vào nhập / xuất toàn viện">Chuyển nội bộ (nhận / chuyển đi)</th></tr></thead>
          <tbody>
            <tr v-for="c in reg.by_cas" :key="c.cas_no" class="border-t border-sc-border">
              <td class="p-2 font-mono">{{ c.cas_no }}</td><td class="text-xs">{{ c.items.join(', ') }}</td>
              <td class="text-right font-mono">{{ n(c.opening_qty) }}</td><td class="text-right font-mono">{{ n(c.in_qty) }}</td>
              <td class="text-right font-mono">{{ n(c.out_qty) }}</td><td class="text-right font-mono pr-3 font-semibold">{{ n(c.closing_qty) }}</td>
              <td class="text-right font-mono pr-3 text-sc-text-muted">{{ n(c.transfer_in_qty) }} / {{ n(c.transfer_out_qty) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <template v-else>
      <div class="sc-card overflow-x-auto">
        <div class="p-3 font-semibold text-sm border-b border-sc-border">Toàn viện theo CAS — ngưỡng phải lập kế hoạch phòng ngừa, ứng phó sự cố</div>
        <table class="w-full text-sm">
          <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">CAS</th><th>Hóa chất</th><th>Văn bản</th>
            <th class="text-right">Tồn trữ (kg)</th><th class="text-right">Ngưỡng (kg)</th><th class="text-right">Tỷ lệ</th><th class="pl-4 pr-3">Ghi chú</th></tr></thead>
          <tbody>
            <tr v-for="r in thr.per_cas" :key="r.cas_no" class="border-t border-sc-border" :class="r.exceeded ? 'bg-red-50' : ''">
              <td class="p-2 font-mono">{{ r.cas_no }}</td><td>{{ r.chemical_name }}</td><td class="text-xs">{{ r.legal_reference }}</td>
              <td class="text-right font-mono">{{ n(r.total_kg) }}</td><td class="text-right font-mono">{{ n(r.threshold_kg) }}</td>
              <td class="text-right font-mono" :class="r.exceeded ? 'text-red-700 font-semibold' : ''">{{ fmtPct(r.pct) }}</td>
              <td class="text-xs pl-4 pr-3"><span v-if="r.exceeded" class="text-red-700">Phải có kế hoạch ứng phó. </span>
                <span v-if="r.missing_conversion.length" class="text-amber-700">Thiếu quy đổi kg: {{ r.missing_conversion.join(', ') }}</span></td>
            </tr>
            <tr v-if="!thr.per_cas.length"><td colspan="7" class="p-6 text-center text-sc-text-muted">Chưa khai báo ngưỡng theo CAS (Danh mục hóa chất theo văn bản)</td></tr>
          </tbody>
        </table>
      </div>
      <div class="sc-card overflow-x-auto">
        <div class="p-3 font-semibold text-sm border-b border-sc-border">Theo kho — tồn trữ tối đa khai trên danh mục vật tư</div>
        <table class="w-full text-sm">
          <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">Hóa chất</th><th>Kho</th>
            <th class="text-right">Tồn</th><th class="text-right">Tối đa</th><th class="text-right pr-3">Tỷ lệ</th></tr></thead>
          <tbody>
            <tr v-for="(r, i) in thr.per_warehouse" :key="i" class="border-t border-sc-border" :class="r.exceeded ? 'bg-red-50' : ''">
              <td class="p-2">{{ r.item_name }}</td><td class="text-xs">{{ r.warehouse }}</td>
              <td class="text-right font-mono">{{ n(r.qty) }}</td><td class="text-right font-mono">{{ n(r.max_qty) }}</td>
              <td class="text-right font-mono pr-3" :class="r.exceeded ? 'text-red-700 font-semibold' : ''">{{ fmtPct(r.pct) }}</td>
            </tr>
            <tr v-if="!thr.per_warehouse.length"><td colspan="5" class="p-6 text-center text-sc-text-muted">Chưa khai báo tồn trữ tối đa</td></tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>
