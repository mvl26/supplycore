<script setup>
// F20 — Báo cáo "Chứng từ nhận hàng còn thiếu": theo phiếu nhận đã nhập kho, hạn bổ sung, quá hạn (lô bị tạm khóa).
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import { fmtDate } from '../utils'

const router = useRouter()
const toast = useToastStore()
const rows = ref([])
const loading = ref(false)
const onlyOverdue = ref(false)

async function load() {
  loading.value = true
  try { rows.value = await call('supplycore.utils.receipt_docs.missing_report', { only_overdue: onlyOverdue.value ? 1 : 0 }) }
  catch (e) { toast.error(e.message) } finally { loading.value = false }
}
onMounted(load)
const nOverdue = computed(() => rows.value.filter(r => r.overdue_days > 0).length)
const nPr = computed(() => new Set(rows.value.map(r => r.purchase_receipt)).size)
</script>

<template>
  <div>
    <PageHeader title="Chứng từ nhận hàng còn thiếu" icon="file-text"
      subtitle="Phiếu đã nhập kho còn chứng từ chưa nhận. Quá hạn bổ sung: lô liên quan tạm khóa, không cấp phát (F20-E2).">
      <template #actions>
        <label class="text-sm flex items-center gap-2"><input v-model="onlyOverdue" type="checkbox" @change="load" /> Chỉ quá hạn</label>
        <button class="sc-btn-secondary text-sm" @click="load"><Icon name="rotate-cw" :size="14" /> Tải lại</button>
      </template>
    </PageHeader>
    <div class="grid grid-cols-3 gap-3 mb-4">
      <div class="sc-card p-4"><div class="text-xs text-sc-text-muted">Chứng từ còn thiếu</div><div class="text-2xl font-bold font-mono">{{ rows.length }}</div></div>
      <div class="sc-card p-4"><div class="text-xs text-sc-text-muted">Phiếu nhận liên quan</div><div class="text-2xl font-bold font-mono">{{ nPr }}</div></div>
      <div class="sc-card p-4"><div class="text-xs text-sc-text-muted">Quá hạn bổ sung</div>
        <div class="text-2xl font-bold font-mono" :class="nOverdue ? 'text-sc-critical' : ''">{{ nOverdue }}</div></div>
    </div>
    <div class="sc-card overflow-x-auto">
      <table class="sc-table w-full">
        <thead><tr><th>Phiếu nhận</th><th>Ngày</th><th>NCC</th><th>Kho</th><th>Chứng từ</th><th>Lô</th><th>Hạn bổ sung</th></tr></thead>
        <tbody>
          <tr v-if="loading"><td colspan="7" class="text-center py-6 text-sc-text-muted">Đang tải…</td></tr>
          <tr v-else-if="!rows.length"><td colspan="7" class="text-center py-6 text-sc-text-muted">Không còn chứng từ thiếu</td></tr>
          <tr v-for="r in rows" :key="r.row" class="cursor-pointer" @click="router.push(`/doc/SC Purchase Receipt/${r.purchase_receipt}`)">
            <td class="font-mono text-xs">{{ r.purchase_receipt }}</td>
            <td>{{ fmtDate(r.posting_date) }}</td>
            <td>{{ r.supplier_name || r.supplier }}</td>
            <td>{{ r.to_warehouse }}</td>
            <td>{{ r.doc_type }} <span v-if="r.is_blocking" class="sc-badge sc-badge-warning ml-1">Bắt buộc</span></td>
            <td class="font-mono text-xs">{{ r.batch_no || '—' }}</td>
            <td :class="r.overdue_days > 0 ? 'text-sc-critical font-semibold' : ''">
              {{ r.due_date ? fmtDate(r.due_date) : '—' }}<span v-if="r.overdue_days > 0"> (quá {{ r.overdue_days }} ngày)</span></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
