<script setup>
// F31 — Hàng chờ tiêu hao từ HIS: lỗi ánh xạ (E1), thiếu tồn (E2); nhập file CSV/Excel khi HIS không có API.
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call, uploadFile } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import { fmtNumber, fmtDate } from '../utils'

const router = useRouter()
const toast = useToastStore()
const data = ref({ rows: [], stats: {} })
const status = ref('')
const sources = ref([])
const source = ref('')
const busy = ref(false)
const importResult = ref(null)

const STATS = [
  { k: 'Đã trừ kho', cls: 'text-green-700' }, { k: 'Lỗi ánh xạ', cls: 'text-red-700' },
  { k: 'Thiếu tồn', cls: 'text-amber-700' }, { k: 'Đã hủy theo HIS', cls: 'text-sc-text-muted' },
]
async function load() {
  try { data.value = await call('supplycore.utils.his_consumption.queue', { status: status.value || undefined }) } catch (e) { toast.error(e.message) }
}
async function retryAll() {
  busy.value = true
  try {
    const r = await call('supplycore.utils.his_consumption.retry_all', { status: status.value || undefined })
    toast.success('Đã xử lý lại: ' + (Object.entries(r).map(([k, v]) => `${k} ${v}`).join(', ') || 'không có bản ghi'))
    await load()
  } catch (e) { toast.error(e.message) } finally { busy.value = false }
}
async function onFile(ev) {
  const file = ev.target.files?.[0]
  if (!file || !source.value) { if (!source.value) toast.error('Chọn nguồn HIS trước'); return }
  busy.value = true
  try {
    const up = await uploadFile(file)
    importResult.value = await call('supplycore.utils.his_consumption.import_file', { file_url: up.file_url, source: source.value })
    // UX-R11-G4-01: toast nêu rõ số dòng trừ kho / bị từ chối
    const r = importResult.value
    const done = r.summary?.['Đã trừ kho'] || 0
    const rej = r.rejected_count || 0
    const msg = `Đã nhập ${r.total} dòng: đã trừ kho ${done}` + (rej ? `, từ chối / chờ xử lý ${rej} (xem bảng bên dưới)` : '')
    if (rej) toast.error(msg); else toast.success(msg)
    await load()
    loadHistory()
  } catch (e) { toast.error(e.message) } finally { busy.value = false; ev.target.value = '' }
}
// UX-R11-G4-01: các lần nhập tệp gần đây, dòng bị từ chối lưu ở nhật ký tích hợp để tra lại
const history = ref([])
const showHistory = ref(false)
async function loadHistory() {
  try { history.value = await call('supplycore.utils.his_consumption.import_history', { limit: 10 }) } catch (e) { history.value = [] }
}
function fmtDateTime(v) {
  if (!v) return ''
  const [d, t] = String(v).split(' ')
  return fmtDate(d) + (t ? ' ' + t.slice(0, 5) : '')
}
const rows = computed(() => data.value.rows || [])
onMounted(async () => {
  load()
  loadHistory()
  try {
    sources.value = await call('supplycore.utils.his_consumption.sources')  // UX-R4-G2-10
    source.value = sources.value.find(s => s.enabled)?.name || sources.value[0]?.name || ''
  } catch (e) { /* không có quyền xem nguồn */ }
})
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Tiêu hao từ HIS" icon="list"
      subtitle="HIS gửi vật tư đã dùng theo mã lượt khám. SupplyCore không nhận họ tên, ngày sinh, số thẻ BHYT, CCCD (từ chối 422). Bản ghi không ánh xạ được hoặc thiếu tồn nằm ở hàng chờ, không trừ kho âm." />
    <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
      <div v-for="s in STATS" :key="s.k" class="sc-card p-4">
        <div class="text-xs text-sc-text-muted">{{ s.k }} (30 ngày)</div>
        <div class="text-2xl font-semibold" :class="s.cls">{{ fmtNumber(data.stats?.[s.k] || 0) }}</div>
      </div>
    </div>
    <div class="sc-card p-4 flex flex-wrap items-end gap-3">
      <label class="text-xs">Trạng thái
        <select v-model="status" class="sc-input block mt-1" @change="load">
          <option value="">Lỗi ánh xạ + Thiếu tồn</option><option>Lỗi ánh xạ</option><option>Thiếu tồn</option>
        </select>
      </label>
      <button class="sc-btn-primary" :disabled="busy || !rows.length" @click="retryAll">Xử lý lại tất cả</button>
      <div class="flex-1"></div>
      <label class="text-xs">Nguồn HIS
        <select v-model="source" class="sc-input block mt-1">
          <option v-for="s in sources" :key="s.name" :value="s.name">{{ s.source_name }}{{ s.enabled ? '' : ' (tắt)' }}</option>
        </select>
      </label>
      <label class="sc-btn-secondary cursor-pointer">Nhập file CSV / Excel
        <input type="file" accept=".csv,.xlsx" class="hidden" :disabled="busy" @change="onFile" />
      </label>
    </div>
    <div v-if="importResult" class="sc-card p-3 text-sm space-y-2">
      <div>
        Nhập {{ importResult.total }} dòng:
        <span v-for="(v, k) in importResult.summary" :key="k" class="ml-2">{{ k }} <b>{{ v }}</b></span>
      </div>
      <div v-if="importResult.rejected?.length" class="overflow-x-auto">
        <div class="text-xs font-semibold text-red-700 mb-1">Dòng chưa trừ kho ({{ importResult.rejected_count }}) — sửa tệp / ánh xạ rồi nhập lại hoặc bấm "Xử lý lại"</div>
        <table class="w-full text-xs">
          <thead><tr class="text-left text-sc-text-muted bg-slate-50">
            <th class="p-1">Dòng</th><th>Mã bản ghi HIS</th><th>Vật tư HIS</th><th>Kho HIS</th><th>Kết quả</th><th>Lý do</th></tr></thead>
          <tbody>
            <tr v-for="r in importResult.rejected" :key="r.row" class="border-t border-sc-border">
              <td class="p-1 font-mono">{{ r.row }}</td>
              <td class="font-mono">{{ r.his_record_id || '—' }}</td>
              <td>{{ r.item_code || '—' }}</td>
              <td>{{ r.warehouse_code || '—' }}</td>
              <td><span class="sc-badge" :class="r.name ? 'sc-badge-warning' : 'sc-badge-critical'">{{ r.status_label || r.status }}</span>
                <a v-if="r.name" class="ml-1 text-sc-royal font-mono" :href="`/supplycore/doc/SC Consumption Record/${r.name}`"
                  @click.prevent="router.push(`/doc/SC Consumption Record/${r.name}`)">{{ r.name }}</a></td>
              <td class="text-sc-text-muted">{{ r.message }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    <div v-if="history.length" class="sc-card p-3 text-sm">
      <button class="text-sc-royal text-xs font-semibold" @click="showHistory = !showHistory">
        {{ showHistory ? '▾' : '▸' }} Các lần nhập tệp gần đây ({{ history.length }})</button>
      <div v-if="showHistory" class="mt-2 space-y-2">
        <div v-for="h in history" :key="h.name" class="border-t border-sc-border pt-2 text-xs">
          <div>{{ fmtDateTime(h.received_at) }} · {{ h.owner_name }} · {{ h.file || h.his_source }} —
            {{ h.record_count }} dòng: đã trừ kho {{ h.ok_count }}, trùng {{ h.duplicate_count }},
            <b :class="h.error_count ? 'text-red-700' : ''">chưa trừ kho {{ h.error_count }}</b></div>
          <ul v-if="h.rejected_lines.length" class="list-disc ml-5 text-sc-text-muted">
            <li v-for="(ln, i) in h.rejected_lines" :key="i">{{ ln }}</li>
          </ul>
        </div>
      </div>
    </div>
    <div class="sc-card overflow-x-auto">
      <table class="w-full text-sm">
        <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50">
          <th class="p-2">Mã</th><th>Thời điểm</th><th>Mã lượt KCB</th><th>Kho (HIS → SC)</th><th>Vật tư (HIS → SC)</th>
          <th class="text-right">SL</th><th>Trạng thái</th><th class="pr-3">Lỗi</th></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.name" class="border-t border-sc-border hover:bg-sc-bg cursor-pointer"
            @click="router.push(`/doc/SC Consumption Record/${r.name}`)">
            <td class="p-2 font-mono text-xs text-sc-royal">{{ r.name }}</td>
            <td>{{ fmtDate(r.consumed_on) }}</td>
            <td class="font-mono text-xs">{{ r.encounter_id }}</td>
            <td class="text-xs">{{ r.his_warehouse }} → <b>{{ r.warehouse || '?' }}</b></td>
            <td class="text-xs">{{ r.his_item_code }} → <b>{{ r.item || '?' }}</b></td>
            <td class="text-right font-mono">{{ fmtNumber(r.qty) }}</td>
            <td><span class="sc-badge" :class="r.status === 'Lỗi ánh xạ' ? 'sc-badge-critical' : 'sc-badge-warning'">{{ r.status }}</span></td>
            <td class="text-xs text-sc-text-muted pr-3">{{ r.error_message }}</td>
          </tr>
          <tr v-if="!rows.length"><td colspan="8" class="p-6 text-center text-sc-text-muted">Không có bản ghi chờ xử lý</td></tr>
        </tbody>
      </table>
    </div>
    <div class="sc-card p-4 text-xs text-sc-text-muted space-y-1">
      <div class="font-semibold text-sc-text">Kết nối API cho HIS</div>
      <div><code>POST /api/method/supplycore.api.his.consumption</code> — header <code>X-SC-Source: &lt;mã nguồn&gt;</code>, <code>X-SC-Token: &lt;token&gt;</code>,
        thân <code>{"records": [{"his_record_id", "encounter_id", "warehouse_code", "item_code", "batch_no", "qty", "consumed_on", "service_code", "department_code", "bhyt_paid", "bhyt_amount"}]}</code>.
        Gửi lại cùng his_record_id trả kết quả cũ.</div>
      <div><code>POST /api/method/supplycore.api.his.consumption_cancel</code> — <code>{"records": [{"his_record_id"}]}</code>: đảo bút toán; kỳ đã khóa ghi vào kỳ hiện tại.</div>
    </div>
  </div>
</template>
