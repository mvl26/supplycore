<script setup>
// F24 — Đề xuất hủy: lô hết hạn / Chờ hủy / Thu hồi còn tồn → chọn → Lập đề nghị hủy (chuyển sang kho Chờ hủy).
// Tab báo cáo "Giá trị hủy theo kỳ, kho, lý do".
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call, getList } from '../api'
import { useToastStore } from '../stores/toast'
import { askConfirm } from '../stores/confirm'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtDate, fmtNumber, fmtVND } from '../utils'

const router = useRouter()
const toast = useToastStore()
const tab = ref('suggest')
const rows = ref([])
const report = ref([])
const picked = ref([])
const loading = ref(false)
const making = ref(false)

async function load() {
  loading.value = true
  try {
    if (tab.value === 'suggest') rows.value = await call('supplycore.utils.disposal.suggestions')
    else report.value = await call('supplycore.utils.disposal.value_report')
  } catch (e) { toast.error(e.message) } finally { loading.value = false }
}
// UX-W01: lô ở kho tạm dùng chung (không thuộc kho chính nào, vd Kho Cách ly QC) → chọn kho chính nhận hàng chờ hủy
const stores = ref([])
const chosenStore = ref('')
onMounted(async () => {
  load()
  try { stores.value = await getList('SC Warehouse', { fields: ['name'], filters: [['sc_is_usable', '=', 1], ['is_group', '=', 0]], limit: 200 }) } catch (e) { /* tùy chọn */ }
})
const needStore = computed(() => picked.value.length > 0 && rows.value.filter(r => picked.value.includes(key(r))).every(r => !r.store))
const key = (r) => `${r.batch_no}|${r.warehouse}`
const storeOf = computed(() => rows.value.find(r => key(r) === picked.value[0])?.store)
const total = computed(() => rows.value.filter(r => picked.value.includes(key(r))).reduce((s, r) => s + (r.amount || 0), 0))
async function make() {
  making.value = true
  try {
    const sel = rows.value.filter(r => picked.value.includes(key(r)))
      .map(r => ({ item: r.item, batch_no: r.batch_no, warehouse: r.warehouse, qty: r.qty }))
    if (needStore.value && !chosenStore.value) { toast.error('Lô đang ở kho dùng chung — chọn "Kho chính đích" trước'); return }
    // UX-V52-04: nêu rõ số lượng / kho sẽ chuyển sang Chờ hủy trước khi làm (không trả về được bằng nút Hủy)
    const pickedRows = rows.value.filter(r => picked.value.includes(key(r)))
    const moving = pickedRows.filter(r => !r.in_to_destroy)  // UX-V53-04: hàng đã ở kho Chờ hủy thì không "chuyển"
    const ok = await askConfirm({ title: moving.length
        ? `Chuyển ${moving.length} lô sang kho Chờ hủy và lập đề nghị hủy?` : `Lập đề nghị hủy cho ${pickedRows.length} lô?`,
      details: pickedRows.map(r => `${r.batch_no || r.item} tại ${r.warehouse}: ${fmtNumber(r.qty)} ${r.uom || ''} (${r.reason})${r.in_to_destroy ? ' — đã ở kho Chờ hủy' : ' — sẽ chuyển sang kho Chờ hủy'}`),
      confirmText: moving.length ? 'Chuyển và lập đề nghị' : 'Lập đề nghị hủy', cancelText: 'Quay lại', danger: !!moving.length })
    if (!ok) return
    const name = await call('supplycore.utils.disposal.make_request', { rows: JSON.stringify(sel), store: needStore.value ? chosenStore.value : undefined })
    router.push(`/doc/SC Disposal Request/${name}`)
  } catch (e) { toast.error(e.message) } finally { making.value = false }
}
function switchTab(t) { tab.value = t; load() }
</script>

<template>
  <div>
    <PageHeader title="Hủy vật tư, hóa chất" icon="alert-triangle"
      subtitle="Lô hết hạn, chờ hủy, bị thu hồi còn tồn. Lập đề nghị: hàng chuyển sang kho Chờ hủy, trình Trưởng phòng VT thẩm định, GĐ duyệt theo ngưỡng.">
      <template #actions>
        <button class="sc-btn-secondary text-sm" @click="load"><Icon name="rotate-cw" :size="14" /> Tải lại</button>
        <button v-if="tab === 'suggest'" class="sc-btn-primary text-sm" :disabled="!picked.length || making" @click="make">
          <Icon name="file-text" :size="14" /> Lập đề nghị hủy ({{ picked.length }} lô · {{ fmtVND(total) }})</button>
      </template>
    </PageHeader>
    <div class="flex gap-2 mb-4" role="tablist">
      <button v-for="t in [['suggest', 'Đề xuất hủy'], ['report', 'Giá trị hủy theo kỳ']]" :key="t[0]" role="tab"
        :aria-selected="tab === t[0]" class="px-3 py-1.5 rounded-full text-sm border"
        :class="tab === t[0] ? 'bg-sc-royal text-white border-sc-royal' : 'bg-white'" @click="switchTab(t[0])">{{ t[1] }}</button>
    </div>
    <div v-if="tab === 'suggest' && needStore" class="sc-card p-4 mb-4 border-l-4 border-amber-500 text-sm flex flex-wrap items-end gap-3">
      <div class="flex-1 min-w-[260px]">Lô đã chọn đang ở kho tạm dùng chung, không thuộc kho chính nào. Chọn kho chính sẽ nhận hàng
        vào kho con Chờ hủy của nó.</div>
      <label>Kho chính đích
        <select v-model="chosenStore" class="sc-input block min-w-[220px]"><option value="">— chọn —</option>
          <option v-for="w in stores" :key="w.name" :value="w.name">{{ w.name }}</option></select></label>
    </div>
    <div v-if="tab === 'suggest'" class="sc-card overflow-x-auto">
      <table class="sc-table w-full">
        <thead><tr><th></th><th>Vật tư</th><th>Lô</th><th>Hạn dùng</th><th>Trạng thái</th><th>Kho</th><th class="text-right">SL</th><th class="text-right">Giá trị</th><th></th></tr></thead>
        <tbody>
          <tr v-if="loading"><td colspan="9" class="text-center py-6 text-sc-text-muted">Đang tải…</td></tr>
          <tr v-else-if="!rows.length"><td colspan="9" class="text-center py-6 text-sc-text-muted">Không có lô cần hủy</td></tr>
          <tr v-for="r in rows" :key="key(r)" :class="{ 'opacity-50': r.in_request || (storeOf && r.store !== storeOf) }">
            <td><input v-model="picked" type="checkbox" :value="key(r)"
              :disabled="r.in_request || (!!storeOf && r.store !== storeOf && !picked.includes(key(r)))" /></td>
            <td>{{ r.item_name }}<div class="text-xs font-mono text-sc-text-muted">{{ r.item }}</div></td>
            <td class="font-mono text-xs">{{ r.batch_no }}</td>
            <td :class="r.days_expired > 0 ? 'text-sc-critical font-semibold' : ''">{{ fmtDate(r.expiry_date) }}</td>
            <td><span class="sc-badge sc-badge-warning">{{ r.reason }}</span></td>
            <td>{{ r.warehouse }}</td>
            <td class="text-right font-mono">{{ fmtNumber(r.qty) }} {{ r.uom }}</td>
            <td class="text-right font-mono">{{ fmtVND(r.amount) }}</td>
            <td><span v-if="r.in_request" class="text-xs text-sc-text-muted">Đã có đề nghị</span></td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-else class="sc-card overflow-x-auto">
      <table class="sc-table w-full">
        <thead><tr><th>Kỳ</th><th>Kho</th><th>Lý do</th><th class="text-right">Số đề nghị</th><th class="text-right">Giá trị hủy</th></tr></thead>
        <tbody>
          <tr v-if="!report.length"><td colspan="5" class="text-center py-6 text-sc-text-muted">Chưa có đề nghị hủy đã thực hiện</td></tr>
          <tr v-for="(r, i) in report" :key="i"><td>{{ r.period }}</td><td>{{ r.store }}</td><td>{{ r.reason_type }}</td>
            <td class="text-right">{{ r.requests }}</td><td class="text-right font-mono">{{ fmtVND(r.amount) }}</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
