<script setup>
// F21 — Phiếu nhận chờ kiểm nhập: chọn các phiếu cùng NCC → Lập biên bản kiểm nhập (hội đồng gợi ý theo kho, F05).
import { ref, computed, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { call } from '../api'
import { statusLabel } from '../modules'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtDate, fmtNumber } from '../utils'

const router = useRouter()
const route = useRoute()
const toast = useToastStore()
const rows = ref([])
const picked = ref([])
const loading = ref(false)
const making = ref(false)

async function load() {
  loading.value = true
  try {
    rows.value = await call('supplycore.utils.inspection_record.pending_receipts')
    // U-08: đi từ phiếu nhập (?pr=…) → chọn sẵn phiếu đó
    const pr = route.query.pr
    if (pr && rows.value.some(r => r.name === pr) && !picked.value.includes(pr)) picked.value = [pr]
  }
  catch (e) { toast.error(e.message) } finally { loading.value = false }
}
onMounted(load)
const supplierOf = computed(() => rows.value.find(r => r.name === picked.value[0])?.supplier)
function canPick(r) { return !picked.value.length || r.supplier === supplierOf.value }
const missingCouncil = ref('')
async function make() {
  missingCouncil.value = ''
  making.value = true
  try {
    const name = await call('supplycore.utils.inspection_record.make_from_receipts', { receipts: JSON.stringify(picked.value) })
    router.push(`/doc/SC Receiving Inspection Record/${name}`)
  } catch (e) {
    // UX-B03: thiếu hội đồng → báo lỗi lại trên trang kèm lối tạo hội đồng, không chỉ thẻ nổi tự tắt
    if (/hội đồng/i.test(e.message || '')) missingCouncil.value = e.message
    else toast.error(e.message)
  } finally { making.value = false }
}
</script>

<template>
  <div>
    <PageHeader title="Chờ kiểm nhập" icon="check"
      subtitle="Phiếu nhận đã nhập kho Chờ kiểm nhập, chưa có biên bản. TT 22/2011: kiểm nhập trong tối đa 1 tuần.">
      <template #actions>
        <button class="sc-btn-secondary text-sm" @click="load"><Icon name="rotate-cw" :size="14" /> Tải lại</button>
        <button class="sc-btn-primary text-sm" :disabled="!picked.length || making" @click="make">
          <Icon name="file-text" :size="14" /> Lập biên bản ({{ picked.length }})</button>
      </template>
    </PageHeader>
    <div v-if="missingCouncil" role="alert" class="sc-card p-4 mb-4 border-l-4 border-amber-500 bg-amber-50 flex flex-wrap items-center gap-3">
      <Icon name="alert-triangle" :size="18" class="text-amber-700" />
      <div class="flex-1 text-sm text-amber-900">
        <b>{{ missingCouncil }}.</b> Biên bản kiểm nhập lấy thành phần từ quyết định thành lập hội đồng (F05).
        Tạo hội đồng kiểm nhập, trình Giám đốc duyệt, rồi bấm Lập biên bản lại.
      </div>
      <button class="sc-btn-primary text-sm" @click="router.push({ path: '/doc/SC Council/new', query: { council_type: 'Kiểm nhập' } })">
        <Icon name="plus" :size="14" /> Tạo hội đồng kiểm nhập</button>
      <button class="sc-btn-secondary text-sm" @click="missingCouncil = ''">Đóng</button>
    </div>
    <div class="sc-card overflow-x-auto">
      <table class="sc-table w-full">
        <thead><tr><th></th><th>Phiếu nhận</th><th>Ngày nhận</th><th>Số ngày chờ</th><th>NCC</th><th>Kho</th><th class="text-right">SL</th><th>Chứng từ</th></tr></thead>
        <tbody>
          <tr v-if="loading"><td colspan="8" class="text-center py-6 text-sc-text-muted">Đang tải…</td></tr>
          <tr v-else-if="!rows.length"><td colspan="8" class="text-center py-6 text-sc-text-muted">Không có phiếu chờ kiểm nhập</td></tr>
          <tr v-for="r in rows" :key="r.name" :class="{ 'opacity-50': !canPick(r) }">
            <td><input v-model="picked" type="checkbox" :value="r.name" :disabled="!canPick(r) && !picked.includes(r.name)" /></td>
            <td class="font-mono text-xs cursor-pointer text-sc-royal" @click="router.push(`/doc/SC Purchase Receipt/${r.name}`)">{{ r.name }}</td>
            <td>{{ fmtDate(r.posting_date) }}</td>
            <td :class="r.age > 7 ? 'text-sc-critical font-semibold' : ''">{{ r.age }}</td>
            <td>{{ r.supplier_name || r.supplier }}</td>
            <td>{{ r.to_warehouse }}</td>
            <td class="text-right font-mono">{{ r.qty_by_uom || fmtNumber(r.total_qty) }}</td>
            <td><span v-if="r.sc_doc_complete" :class="['sc-badge', r.sc_doc_complete === 'Đủ' ? 'sc-badge-success' : 'sc-badge-warning']">{{ statusLabel(r.sc_doc_complete) }}</span></td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="text-xs text-sc-text-muted mt-2">Chỉ chọn được các phiếu cùng nhà cung cấp trong một biên bản.</p>
  </div>
</template>
