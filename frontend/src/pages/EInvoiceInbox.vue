<script setup>
// F33 — Nhận hóa đơn điện tử XML: tải một hoặc nhiều tệp, tự khớp NCC / phiếu nhận, tạo hóa đơn mua nháp khi khớp.
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call, uploadFile } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtNumber, fmtDate } from '../utils'

const router = useRouter()
const toast = useToastStore()
const results = ref([])
// UX-R4-G4-09: chứng thư chưa xác minh CA → không ghi "Hợp lệ" như trang chi tiết
const caPending = (r) => r.signature_valid && (r.signature_note || '').includes('Chưa xác minh CA')
const sigLabel = (r) => (caPending(r) ? 'Hợp lệ (chưa xác minh CA)' : r.signature_valid ? 'Hợp lệ' : 'Cần kiểm tra')
const sigClass = (r) => (caPending(r) ? 'text-amber-700' : r.signature_valid ? 'text-teal-800' : 'text-red-700')
const recent = ref([])
const busy = ref(false)
const drag = ref(false)
const BADGE = { 'Mới': 'sc-badge-neutral', 'Đã khớp': 'sc-badge-info', 'Chênh lệch': 'sc-badge-warning', 'Đã tạo hóa đơn': 'sc-badge-success', 'Từ chối': 'sc-badge-critical' }

async function loadRecent() {
  try {
    recent.value = await call('frappe.client.get_list', { doctype: 'SC E-Invoice Inbox', order_by: 'creation desc', limit_page_length: 20,
      fields: ['name', 'seller_name', 'invoice_series', 'invoice_no', 'invoice_date', 'total', 'status', 'purchase_invoice', 'signature_valid', 'signature_note'] })
  } catch (e) { toast.error(e.message) }
}
async function handle(files) {
  busy.value = true
  for (const f of files) {
    if (!/\.xml$/i.test(f.name)) { results.value.unshift({ file: f.name, error: 'Không phải tệp XML' }); continue }
    try {
      const up = await uploadFile(f, { isPrivate: true })
      const r = await call('supplycore.utils.einvoice.import_file', { file_url: up.file_url })
      results.value.unshift({ file: f.name, ...r })
    } catch (e) { results.value.unshift({ file: f.name, error: e.message }) }
  }
  busy.value = false
  loadRecent()
}
const onDrop = (e) => { drag.value = false; handle([...e.dataTransfer.files]) }
onMounted(loadRecent)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Hóa đơn điện tử đầu vào" icon="receipt"
      subtitle="Tải XML hóa đơn (định dạng cơ quan thuế). Hệ thống kiểm trùng, chữ ký số, khớp NCC theo MST và phiếu nhận chưa lập hóa đơn; khớp đủ thì tạo hóa đơn mua nháp.">
      <template #actions>
        <button class="sc-btn-secondary" @click="router.push('/list/SC E-Invoice Inbox')"><Icon name="list" :size="14" /> Tất cả</button>
        <button class="sc-btn-secondary" @click="router.push('/list/SC Supplier Item Alias')"><Icon name="link" :size="14" /> Ánh xạ tên hàng NCC</button>
      </template>
    </PageHeader>

    <label class="sc-card p-8 flex flex-col items-center justify-center gap-2 border-2 border-dashed cursor-pointer transition"
      :class="drag ? 'border-sc-primary bg-teal-50' : 'border-sc-border'"
      @dragover.prevent="drag = true" @dragleave="drag = false" @drop.prevent="onDrop">
      <Icon name="upload" :size="28" class="text-sc-primary" />
      <div class="font-medium">{{ busy ? 'Đang xử lý…' : 'Kéo thả hoặc bấm để chọn tệp XML hóa đơn' }}</div>
      <div class="text-xs text-sc-text-muted">Chọn được nhiều tệp. XML gốc được lưu nguyên trạng, không sửa, không xóa.</div>
      <input type="file" accept=".xml,text/xml" multiple class="hidden" :disabled="busy" @change="(e) => handle([...e.target.files])" />
    </label>

    <div v-if="results.length" class="sc-card p-4">
      <h3 class="font-semibold mb-2">Kết quả lần tải này</h3>
      <div v-for="(r, i) in results" :key="i" class="border-t border-sc-border py-2 text-sm flex flex-wrap items-start gap-3">
        <span class="font-mono text-xs w-48 truncate" :title="r.file">{{ r.file }}</span>
        <template v-if="r.error"><span class="sc-badge sc-badge-critical">Lỗi</span><span class="text-red-700">{{ r.error }}</span></template>
        <template v-else>
          <span class="sc-badge" :class="BADGE[r.status]">{{ r.status }}</span>
          <a class="text-sc-royal hover:underline" @click="router.push(`/doc/SC E-Invoice Inbox/${r.name}`)">{{ r.name }}</a>
          <a v-if="r.purchase_invoice" class="text-sc-royal hover:underline" @click="router.push(`/doc/SC Purchase Invoice/${r.purchase_invoice}`)">→ {{ r.purchase_invoice }}</a>
          <pre v-if="r.issues" class="w-full text-xs whitespace-pre-wrap text-amber-800 bg-amber-50 rounded p-2">{{ r.issues }}</pre>
        </template>
      </div>
    </div>

    <div class="sc-card overflow-x-auto">
      <table class="w-full text-sm">
        <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">Mã</th><th>Người bán</th><th>Ký hiệu / số</th>
          <th>Ngày</th><th class="text-right pr-4">Tổng</th><th>Chữ ký</th><th>Trạng thái</th><th>Hóa đơn mua</th></tr></thead>
        <tbody>
          <tr v-for="r in recent" :key="r.name" class="border-t border-sc-border hover:bg-slate-50 cursor-pointer" @click="router.push(`/doc/SC E-Invoice Inbox/${r.name}`)">
            <td class="p-2 font-mono text-xs">{{ r.name }}</td><td>{{ r.seller_name }}</td><td class="font-mono text-xs">{{ r.invoice_series }}/{{ r.invoice_no }}</td>
            <td>{{ fmtDate(r.invoice_date) }}</td><td class="text-right font-mono pr-4">{{ fmtNumber(r.total) }}</td>
            <td><span :class="sigClass(r)">{{ sigLabel(r) }}</span></td>
            <td><span class="sc-badge" :class="BADGE[r.status]">{{ r.status }}</span></td>
            <td class="font-mono text-xs">{{ r.purchase_invoice || '—' }}</td>
          </tr>
          <tr v-if="!recent.length"><td colspan="8" class="p-6 text-center text-sc-text-muted">Chưa có hóa đơn điện tử</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
