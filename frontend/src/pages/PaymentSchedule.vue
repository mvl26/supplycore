<script setup>
// UX-R5-G3-04: nêu đúng lý do không chọn được — đề nghị đang mở trước, rồi mới tới giấy báo nợ
function unavailTip(r) {
  const parts = []
  if (r.open_requests?.length) parts.push(`Đang nằm trên đề nghị thanh toán ${r.open_requests.join(', ')}`)
  if (r.credit_applied) parts.push(`Đã cấn trừ bằng giấy báo nợ ${(r.credit_notes || []).join(', ')}`)
  return parts.join('; ') || 'Không còn số tiền để đề nghị'
}
// F34 — Lịch thanh toán: hóa đơn còn nợ theo NCC và hạn; chọn hóa đơn → lập đề nghị thanh toán; xuất ủy nhiệm chi.
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import LinkAutocomplete from '../components/LinkAutocomplete.vue'
import { fmtNumber, fmtDate } from '../utils'

const router = useRouter()
const toast = useToastStore()
const rows = ref([])
const supplier = ref('')
const horizon = ref('all')
const picked = ref({})
const busy = ref(false)
const fund = ref('Nguồn thu sự nghiệp')

const BUCKETS = [
  { k: 'over', l: 'Quá hạn', test: (d) => d < 0, cls: 'text-red-700' },
  { k: 'week', l: 'Trong 7 ngày', test: (d) => d >= 0 && d <= 7, cls: 'text-amber-700' },
  { k: 'month', l: '8 – 30 ngày', test: (d) => d > 7 && d <= 30, cls: '' },
  { k: 'later', l: 'Sau 30 ngày', test: (d) => d > 30, cls: 'text-sc-text-muted' },
]
const bucketOf = (r) => BUCKETS.find((b) => b.test(r.days_left ?? 999))
const shown = computed(() => rows.value.filter((r) => horizon.value === 'all' || bucketOf(r).k === horizon.value))
const totals = computed(() => Object.fromEntries(BUCKETS.map((b) => [b.k, rows.value.filter((r) => bucketOf(r).k === b.k).reduce((s, r) => s + r.outstanding_amount, 0)])))
const groups = computed(() => {
  const m = {}
  for (const r of shown.value) (m[r.supplier] ||= { supplier: r.supplier, name: r.supplier_name, rows: [] }).rows.push(r)
  return Object.values(m)
})
const sel = computed(() => rows.value.filter((r) => picked.value[r.name]))
const selSupplier = computed(() => [...new Set(sel.value.map((r) => r.supplier))])

async function load() {
  busy.value = true
  try { rows.value = await call('supplycore.utils.payment_request.schedule', { supplier: supplier.value || undefined }) || [] } catch (e) { toast.error(e.message) }
  picked.value = {}
  busy.value = false
}
async function create() {
  if (selSupplier.value.length !== 1) return toast.error('Chọn hóa đơn của cùng một nhà cung cấp')
  try {
    const name = await call('supplycore.utils.payment_request.create_request', { supplier: selSupplier.value[0], invoices: JSON.stringify(sel.value.map((r) => r.name)), funding_source: fund.value })
    toast.success(`Đã lập đề nghị thanh toán ${name} (${sel.value.length} hóa đơn) — kiểm tra rồi trình duyệt`)  // UX-R4-G3-08
    router.push(`/doc/SC Payment Request/${name}`)
  } catch (e) { toast.error(e.message) }
}
onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Lịch thanh toán" icon="calendar"
      subtitle="Hóa đơn còn nợ theo nhà cung cấp và hạn thanh toán. Hóa đơn còn chênh lệch, thiếu chứng từ hoặc NCC chưa có hoặc chưa xác nhận tài khoản ngân hàng không chọn được.">
      <template #actions>
        <button class="sc-btn-secondary" @click="router.push('/list/SC Payment Request')"><Icon name="list" :size="14" /> Đề nghị thanh toán</button>
      </template>
    </PageHeader>

    <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
      <button v-for="b in BUCKETS" :key="b.k" class="sc-card p-4 text-left" :class="horizon === b.k ? 'ring-2 ring-sc-primary' : ''"
        @click="horizon = horizon === b.k ? 'all' : b.k">
        <div class="text-xs text-sc-text-muted">{{ b.l }}</div>
        <div class="text-xl font-bold font-mono" :class="b.cls">{{ fmtNumber(Math.round(totals[b.k] || 0)) }}</div>
        <div class="text-[11px] text-sc-text-muted">đồng còn nợ</div>
      </button>
    </div>

    <div class="sc-card p-4 flex flex-wrap items-end gap-3">
      <label class="text-xs w-72">Nhà cung cấp<LinkAutocomplete v-model="supplier" link-to="SC Supplier" class="mt-1" /></label>
      <button class="sc-btn-secondary" @click="load"><Icon name="search" :size="14" /> Lọc</button>
      <div class="ml-auto flex items-end gap-2">
        <label class="text-xs">Nguồn kinh phí
          <select v-model="fund" class="sc-input block mt-1"><option>NSNN</option><option>Quỹ BHYT</option><option>Nguồn thu sự nghiệp</option><option>Khác</option></select></label>
        <button class="sc-btn-primary" :disabled="!sel.length" @click="create"><Icon name="plus" :size="14" /> Lập đề nghị ({{ sel.length }})</button>
      </div>
    </div>

    <div v-for="g in groups" :key="g.supplier" class="sc-card overflow-x-auto">
      <div class="px-4 pt-3 font-semibold">{{ g.name }} <span class="font-mono text-xs text-sc-text-muted">{{ g.supplier }}</span></div>
      <table class="w-full text-sm mt-2">
        <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2 w-8"></th><th>Hóa đơn</th><th>Ngày</th><th>Hạn</th>
          <th class="text-right">Còn nợ</th><th class="text-right">Đã đề nghị</th><th class="text-right pr-3">Còn đề nghị được</th><th>Ghi chú</th></tr></thead>
        <tbody>
          <tr v-for="r in g.rows" :key="r.name" class="border-t border-sc-border" :class="r.blockers.length ? 'opacity-70' : ''">
            <td class="p-2"><input type="checkbox" v-model="picked[r.name]" :disabled="!!r.blockers.length || (r.available <= 0 && !r.credit_applied)" :aria-label="`Chọn ${r.name}`"
              :title="r.blockers.length ? r.blockers.join('; ') : r.available <= 0 ? unavailTip(r) : ''" /></td>
            <td><a class="text-sc-royal hover:underline" @click="router.push(`/doc/SC Purchase Invoice/${r.name}`)">{{ r.supplier_invoice_no || r.name }}</a></td>
            <td>{{ fmtDate(r.invoice_date) }}</td>
            <td :class="bucketOf(r).cls">{{ fmtDate(r.due_date) }} <span class="text-[11px]">({{ r.days_left < 0 ? `quá ${-r.days_left} ngày` : `còn ${r.days_left} ngày` }})</span></td>
            <td class="text-right font-mono">{{ fmtNumber(Math.round(r.outstanding_amount)) }}</td>
            <td class="text-right font-mono text-sc-text-muted">{{ r.requested ? fmtNumber(Math.round(r.requested)) : '—' }}</td>
            <td class="text-right font-mono pr-3">{{ fmtNumber(Math.round(r.available)) }}
              <div v-if="r.credit_applied" class="text-[11px] text-sc-text-muted font-sans" :title="(r.credit_notes || []).join(', ')">
                đã trừ giấy báo nợ {{ fmtNumber(Math.round(r.credit_applied)) }}
                <!-- HDND-XS-03: giấy báo nợ nào cấn vào hóa đơn này (theo hóa đơn gốc / cùng hợp đồng) -->
                <span v-if="(r.credit_notes || []).length">({{ r.credit_notes.join(', ') }})</span></div></td>
            <td class="text-xs">
              <span v-if="r.blockers.length" class="text-red-700">{{ r.blockers.join('; ') }}</span>
              <!-- UX-P04: vì sao ô chọn bị khóa -->
              <span v-else-if="r.available <= 0 && r.open_requests?.length" class="text-sc-text-muted">Đã đề nghị đủ —
                <a v-for="(n, i) in r.open_requests" :key="n" class="text-sc-royal hover:underline" @click="router.push(`/doc/SC Payment Request/${n}`)">{{ n }}{{ i < r.open_requests.length - 1 ? ', ' : '' }}</a></span>
              <span v-else-if="r.open_requests?.length" class="text-sc-text-muted">Đang đề nghị một phần: {{ r.open_requests.join(', ') }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="!busy && !groups.length" class="sc-card p-6 text-center text-sm text-sc-text-muted">Không có hóa đơn còn nợ</div>
  </div>
</template>
