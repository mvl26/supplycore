<script setup>
import { useAccessStore as _useAccess } from '../stores/access'
// UX-V59-07: nút ghi / tạo chỉ hiện cho vai được lập
const _acc = _useAccess()
const canRecord = computed(() => !_acc.doctypes?.['SC Environment Reading'] || _acc.canDoctype('SC Environment Reading', 'create'))
// F25 — Theo dõi nhiệt độ, độ ẩm: điểm đo, nhập nhanh (QR dán tại tủ mở ?point=…), biểu đồ 30 ngày, sổ tháng PF-23.
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import EnvChart from '../components/EnvChart.vue'
import { fmtDateTime } from '../utils'
import MonthInput from '../components/MonthInput.vue'

const router = useRouter()
const route = useRoute()
const toast = useToastStore()
const points = ref([])
const sel = ref(route.query.point || '')
const rows = ref([])
const f = ref({ temperature: '', humidity: '', action_taken: '' })
// UX-V59-01: nhận dấu phẩy thập phân (5,2 = 5.2); ký tự khác số → không hợp lệ
const num = (v) => {
  const t = String(v ?? '').trim().replace(/\s/g, '').replace(',', '.')
  if (t === '') return null
  return /^-?\d+(\.\d+)?$/.test(t) ? Number(t) : NaN
}
const month = ref(new Date().toISOString().slice(0, 7))
const busy = ref(false)

const cur = computed(() => points.value.find((p) => p.name === sel.value))
const range = (p) => {
  const t = p.temp_min || p.temp_max ? `${p.temp_min}–${p.temp_max} °C` : ''
  const h = p.rh_max ? ` · RH ≤ ${p.rh_max}%` : ''
  return t + h
}
const tRange = computed(() => cur.value && (cur.value.temp_min || cur.value.temp_max) ? [cur.value.temp_min, cur.value.temp_max] : [null, null])
const outNow = computed(() => {
  const p = cur.value; if (!p) return false
  const t = num(f.value.temperature)
  const h = num(f.value.humidity)
  if (t !== null && tRange.value[0] !== null && (t < p.temp_min || t > p.temp_max)) return true
  if (h && ((p.rh_max && h > p.rh_max) || (p.rh_min && h < p.rh_min))) return true
  return false
})
const tempRows = computed(() => rows.value.map((r) => ({ ...r, value: r.temperature })))
const rhRows = computed(() => rows.value.filter((r) => r.humidity).map((r) => ({ ...r, value: r.humidity })))

async function load() {
  try {
    points.value = await call('supplycore.utils.env_monitor.overview')
    if (!sel.value && points.value.length) sel.value = points.value[0].name
  } catch (e) { toast.error(e.message) }
}
async function loadSeries() {
  if (!sel.value) return
  try { rows.value = await call('supplycore.utils.env_monitor.series', { point: sel.value, days: 30 }) } catch (e) { toast.error(e.message) }
}
onMounted(async () => { await load(); loadSeries() })
watch(sel, () => { router.replace({ query: { point: sel.value } }); loadSeries() })

async function save() {
  if (Number.isNaN(num(f.value.temperature)) || Number.isNaN(num(f.value.humidity))) {
    toast.error('Nhiệt độ / độ ẩm chỉ gồm số, dấu phẩy thập phân (vd 5,2)'); return
  }
  busy.value = true
  try {
    await call('frappe.client.insert', { doc: { doctype: 'SC Environment Reading', point: sel.value, source: 'Tay',
      temperature: num(f.value.temperature),
      humidity: num(f.value.humidity), action_taken: f.value.action_taken || null } })
    toast.success(outNow.value ? 'Đã ghi — ngoài ngưỡng, đã mở sự cố' : 'Đã ghi lần đo')
    f.value = { temperature: '', humidity: '', action_taken: '' }
    await load(); loadSeries()
  } catch (e) { toast.error(e.message) } finally { busy.value = false }
}
async function printMonth() {
  try {
    const html = await call('supplycore.utils.env_monitor.monthly_log_html', { point: sel.value, month: month.value })
    const w = window.open('', '_blank'); if (!w) { toast.error('Trình duyệt đang chặn cửa sổ bật lên — cho phép cửa sổ bật lên cho trang này rồi bấm In lại.'); return } w.document.write(html); w.document.close(); setTimeout(() => w.print(), 400)
  } catch (e) { toast.error(e.message) }
}
</script>

<template>
  <div>
    <PageHeader title="Nhiệt độ, độ ẩm kho" icon="thermometer"
      subtitle="Ghi tối thiểu 2 lần/ngày theo giờ đo của từng điểm. Ngoài ngưỡng phải ghi hành động; hệ thống mở sự cố và cảnh báo.">
      <template #actions>
        <button class="sc-btn-secondary text-sm" @click="router.push('/list/SC Environment Incident')"><Icon name="siren" :size="14" /> Sự cố</button>
        <button class="sc-btn-secondary text-sm" @click="router.push('/doc/SC Monitoring Point/new')"><Icon name="plus" :size="14" /> Điểm đo</button>
      </template>
    </PageHeader>

    <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3 mb-4">
      <button v-for="p in points" :key="p.name" class="sc-card p-4 text-left transition"
        :class="[sel === p.name ? 'ring-2 ring-sc-primary' : '', p.last_out_of_range ? 'border-l-4 border-red-500' : '']" @click="sel = p.name">
        <div class="flex justify-between items-start">
          <div><div class="font-semibold text-sc-navy">{{ p.point_name }}</div>
            <div class="text-xs text-sc-text-muted">{{ p.warehouse }} · {{ p.point_type }}</div></div>
          <span v-if="p.open_incident" class="sc-badge-critical">Sự cố</span>
        </div>
        <div class="mt-2 text-2xl font-semibold" :class="p.last_out_of_range ? 'text-red-700' : 'text-sc-navy'">
          {{ p.last_reading_time ? `${p.last_temperature} °C` : '—' }}
          <span v-if="p.last_humidity" class="text-sm font-normal text-sc-text-muted">/ {{ p.last_humidity }}%</span>
        </div>
        <div class="text-xs text-sc-text-muted">Ngưỡng {{ range(p) }} · hôm nay {{ p.today_count }} lần
          <span v-if="p.last_out_of_range" class="text-red-700">· ⚠ ngoài ngưỡng</span></div>
      </button>
      <div v-if="!points.length" class="sc-card p-6 text-sm text-sc-text-muted col-span-full text-center">Chưa có điểm đo — tạo điểm đo cho kho, tủ lạnh, tủ âm.</div>
    </div>

    <div v-if="cur" class="grid grid-cols-1 xl:grid-cols-3 gap-4">
      <div class="sc-card p-4">
        <h3 class="font-semibold text-sc-navy mb-3">{{ canRecord ? 'Ghi lần đo' : 'Lần đo' }} — {{ cur.point_name }}</h3>
        <!-- UX-V60-03: vai chỉ xem không có ô nhập -->
        <template v-if="canRecord">
        <div class="grid grid-cols-2 gap-3">
          <label class="text-sm">Nhiệt độ (°C)<input v-model="f.temperature" type="text" inputmode="decimal" placeholder="vd 5,2" class="sc-input w-full text-lg" /></label>
          <label class="text-sm">Độ ẩm (%)<input v-model="f.humidity" type="text" inputmode="decimal" placeholder="vd 55" class="sc-input w-full text-lg" /></label>
        </div>
        <div v-if="outNow" class="mt-3 rounded-lg bg-red-50 text-red-800 text-sm p-2"><Icon name="alert-triangle" :size="14" /> Ngoài ngưỡng {{ range(cur) }} — bắt buộc ghi hành động</div>
        <label class="text-sm block mt-3">Hành động đã làm<textarea v-model="f.action_taken" rows="2" class="sc-input w-full"
          :placeholder="outNow ? 'Ví dụ: đóng cửa tủ, chuyển hàng sang tủ dự phòng, báo kỹ thuật' : ''" /></label>
        <button class="sc-btn-primary w-full mt-3" :disabled="busy || (f.temperature === '' && f.humidity === '') || (outNow && !f.action_taken.trim())" @click="save">Ghi</button>
        </template>
        <p v-else class="text-xs text-sc-text-muted">Vai trò của anh/chị chỉ xem lần đo, không ghi được.</p>
        <div class="mt-4 pt-3 border-t border-sc-border flex items-end gap-2">
          <label class="text-sm flex-1">Sổ theo dõi tháng<MonthInput v-model="month" class="block" /></label>
          <button class="sc-btn-secondary text-sm" @click="printMonth"><Icon name="printer" :size="14" /> In PF-23</button>
        </div>
      </div>
      <div class="sc-card p-4 xl:col-span-2 space-y-4">
        <EnvChart :rows="tempRows" :lo="tRange[0]" :hi="tRange[1]" unit="°C" title="Nhiệt độ 30 ngày" />
        <EnvChart v-if="rhRows.length" :rows="rhRows" :lo="cur.rh_min || null" :hi="cur.rh_max || null" unit="%" title="Độ ẩm 30 ngày" />
        <details class="text-sm"><summary class="cursor-pointer text-sc-primary">Bảng số liệu ({{ rows.length }} lần đo)</summary>
          <table class="sc-table w-full mt-2"><thead><tr><th>Thời điểm</th><th class="text-right">°C</th><th class="text-right">%RH</th><th>Nguồn</th><th>Hành động</th></tr></thead>
            <tbody><tr v-for="r in [...rows].reverse()" :key="r.name" :class="r.out_of_range ? 'bg-red-50' : ''">
              <td>{{ fmtDateTime(r.reading_time) }}</td><td class="text-right">{{ r.temperature }}</td><td class="text-right">{{ r.humidity || '' }}</td>
              <td>{{ r.source }}</td><td>{{ r.action_taken || '' }}</td></tr></tbody></table>
        </details>
      </div>
    </div>
  </div>
</template>
