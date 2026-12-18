<script setup>
// F09 — Phiên họp hội đồng duyệt danh mục: chọn nhiều phiếu "Chờ hội đồng", quyết định một lần, in PF-18.
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call, getList } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtNumber, fmtVND as fmtMoney } from '../utils'

const router = useRouter()
const toast = useToastStore()
const tab = ref('Chờ hội đồng')
const rows = ref([])
const picked = ref([])
const note = ref('')
const loading = ref(false)
const tabs = ['Chờ chuẩn hóa', 'Chờ hội đồng', 'Yêu cầu bổ sung']
async function load() {
  loading.value = true
  picked.value = []
  try {
    rows.value = await getList('SC Item Request', {
      fields: ['name', 'request_type', 'requested_by_dept', 'proposed_name', 'brand', 'model', 'uom', 'est_annual_qty', 'est_price',
               'max_score', 'is_urgent', 'owner'],
      filters: { status: tab.value, docstatus: 0 }, order_by: 'creation asc', limit: 200 })
  } catch (e) { toast.error(e.message) } finally { loading.value = false }
}
onMounted(load)
const allPicked = computed({ get: () => rows.value.length && picked.value.length === rows.value.length,
  set: (v) => { picked.value = v ? rows.value.map(r => r.name) : [] } })
async function decide(decision) {
  if (!picked.value.length) return toast.error('Chọn ít nhất một phiếu')
  try {
    const res = await call('supplycore.utils.item_request.decide_batch', { names: picked.value, decision, note: note.value })
    const bad = Object.entries(res).filter(([, v]) => !['Đã duyệt', 'Từ chối', 'Yêu cầu bổ sung'].includes(v))
    bad.length ? toast.error(bad.map(([k, v]) => `${k}: ${v}`).join('\n')) : toast.success(`Đã ghi quyết định ${picked.value.length} phiếu`)
    load()
  } catch (e) { toast.error(e.message) }
}
async function printList() {
  const html = await call('supplycore.utils.item_request.print_list', { names: picked.value.length ? picked.value : rows.value.map(r => r.name) })
  const w = window.open('', '_blank'); if (!w) { toast.error('Trình duyệt đang chặn cửa sổ bật lên — cho phép cửa sổ bật lên cho trang này rồi bấm In lại.'); return } w.document.write(html); w.document.close(); setTimeout(() => w.print(), 300)
}
</script>

<template>
  <div>
    <PageHeader title="Duyệt danh mục vật tư" icon="check"
      subtitle="Đề nghị mã mới, sửa hoặc ngừng mã. Chuyên viên danh mục chuẩn hóa, hội đồng quyết định nhiều phiếu trong một phiên họp.">
      <template #actions>
        <button class="sc-btn-secondary text-sm" @click="printList"><Icon name="printer" :size="14" /> In PF-18</button>
        <button class="sc-btn-primary text-sm" @click="router.push('/doc/SC Item Request/new')">+ Đề nghị mã</button>
      </template>
    </PageHeader>
    <div class="flex gap-2 mb-3">
      <button v-for="t in tabs" :key="t" class="px-3 py-1.5 rounded-lg text-sm" :class="tab === t ? 'bg-sc-royal text-white' : 'sc-btn-secondary'"
        @click="tab = t; load()">{{ t }}</button>
    </div>
    <div class="sc-card overflow-x-auto">
      <table class="sc-table w-full">
        <thead><tr><th v-if="tab === 'Chờ hội đồng'"><input type="checkbox" v-model="allPicked" /></th><th>Phiếu</th><th>Loại</th><th>Khoa</th>
          <th>Tên đề xuất</th><th>Hãng / model</th><th class="text-right">SL/năm</th><th class="text-right">Giá dự kiến</th><th class="text-right">Trùng</th></tr></thead>
        <tbody>
          <tr v-if="loading"><td colspan="9" class="text-center py-6 text-sc-text-muted">Đang tải…</td></tr>
          <tr v-else-if="!rows.length"><td colspan="9" class="text-center py-6 text-sc-text-muted">Không có phiếu</td></tr>
          <tr v-for="r in rows" :key="r.name">
            <td v-if="tab === 'Chờ hội đồng'"><input type="checkbox" :value="r.name" v-model="picked" /></td>
            <td class="font-mono text-xs text-sc-royal cursor-pointer" @click="router.push(`/doc/SC Item Request/${r.name}`)">{{ r.name }}</td>
            <td>{{ r.request_type }} <span v-if="r.is_urgent" class="sc-badge-critical">Khẩn</span></td>
            <td>{{ r.requested_by_dept }}</td><td class="font-medium">{{ r.proposed_name }}</td>
            <td>{{ [r.brand, r.model].filter(Boolean).join(' / ') }}</td>
            <td class="text-right">{{ fmtNumber(r.est_annual_qty) }} {{ r.uom }}</td><td class="text-right">{{ fmtMoney(r.est_price) }}</td>
            <td class="text-right" :class="r.max_score >= 0.95 ? 'text-sc-critical font-semibold' : r.max_score >= 0.8 ? 'text-amber-600' : ''">
              {{ Math.round((r.max_score || 0) * 100) }}%</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="tab === 'Chờ hội đồng' && rows.length" class="sc-card p-4 mt-3 flex flex-wrap items-center gap-2">
      <input v-model="note" class="sc-input flex-1 min-w-[240px]" placeholder="Ý kiến hội đồng (ghi vào các phiếu đã chọn)" />
      <button class="sc-btn-primary text-sm" @click="decide('Đồng ý')"><Icon name="check" :size="14" /> Đồng ý ({{ picked.length }})</button>
      <button class="sc-btn-secondary text-sm" @click="decide('Bổ sung')">Yêu cầu bổ sung</button>
      <button class="sc-btn-secondary text-sm text-sc-critical" @click="decide('Không đồng ý')">Không đồng ý</button>
    </div>
  </div>
</template>
