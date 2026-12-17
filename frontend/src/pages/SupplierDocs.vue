<script setup>
// F11 — Hồ sơ NCC: giấy tờ chờ xác minh + sắp hết hạn / đã hết hạn. Người duyệt xác minh hoặc từ chối (có lý do).
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import Modal from '../components/Modal.vue'
import { fmtDate } from '../utils'

const router = useRouter()
const toast = useToastStore()
const rows = ref([])
const days = ref(60)
const filter = ref('all')
const loading = ref(false)
const rejecting = ref(null)
const reason = ref('')

async function load() {
  loading.value = true
  try { rows.value = await call('supplycore.utils.supplier_docs.expiring_report', { days: days.value, include_all: 1 }) }
  catch (e) { toast.error(e.message) } finally { loading.value = false }
}
onMounted(load)
const shown = computed(() => rows.value.filter(r =>
  filter.value === 'all' || (filter.value === 'pending' ? r.verify_status === 'Chờ xác minh' : r.days_left !== null && r.days_left <= days.value)))
const nPending = computed(() => rows.value.filter(r => r.verify_status === 'Chờ xác minh').length)
const nExpiring = computed(() => rows.value.filter(r => r.days_left !== null && r.days_left <= days.value).length)

async function verify(r, status, why) {
  try {
    await call('supplycore.utils.supplier_docs.verify_document', { supplier: r.parent, row: r.name, status, reason: why })
    toast.success(status === 'Đã xác minh' ? 'Đã xác minh' : 'Đã từ chối')
    rejecting.value = null; reason.value = ''
    load()
  } catch (e) { toast.error(e.message) }
}
function dueClass(r) {
  if (r.days_left === null) return ''
  if (r.days_left < 0) return 'text-sc-critical font-semibold'
  if (r.days_left <= 30) return 'text-amber-600 font-medium'
  return ''
}
</script>

<template>
  <div>
    <PageHeader title="Hồ sơ nhà cung cấp" icon="shield"
      subtitle="Giấy tờ chờ xác minh và sắp hết hạn. Người tải giấy tờ lên không tự xác minh được.">
      <template #actions>
        <label class="text-sm flex items-center gap-2">Báo trước
          <input v-model.number="days" type="number" min="0" class="sc-input w-20" @change="load" /> ngày</label>
        <button class="sc-btn-secondary text-sm" @click="load"><Icon name="rotate-cw" :size="14" /> Tải lại</button>
      </template>
    </PageHeader>
    <div class="flex gap-2 mb-4" role="tablist">
      <button v-for="t in [['all', 'Tất cả', rows.length], ['pending', 'Chờ xác minh', nPending], ['expiring', 'Sắp/đã hết hạn', nExpiring]]"
        :key="t[0]" role="tab" :aria-selected="filter === t[0]" class="px-3 py-1.5 rounded-full text-sm border"
        :class="filter === t[0] ? 'bg-sc-royal text-white border-sc-royal' : 'bg-sc-surface border-sc-border hover:bg-sc-bg'"
        @click="filter = t[0]">{{ t[1] }} <b class="ml-1">{{ t[2] }}</b></button>
    </div>
    <div class="sc-card p-0 overflow-hidden">
      <div v-if="!shown.length" class="p-6 text-sm text-sc-text-muted">{{ loading ? 'Đang tải…' : 'Không có giấy tờ nào.' }}</div>
      <table v-else class="sc-table">
        <thead><tr><th>Nhà cung cấp</th><th>Loại giấy tờ</th><th>Số</th><th>Ngày cấp</th><th>Hết hạn</th><th>Xác minh</th><th class="text-right">Thao tác</th></tr></thead>
        <tbody>
          <tr v-for="r in shown" :key="r.name">
            <td><button class="text-left hover:underline" @click="router.push(`/doc/SC%20Supplier/${encodeURIComponent(r.parent)}`)">
              <div class="font-medium">{{ r.supplier_name }}</div><div class="text-xs font-mono text-sc-text-muted">{{ r.parent }}</div></button></td>
            <td>{{ r.doc_type }}</td>
            <td class="font-mono text-xs">{{ r.doc_no }}</td>
            <td>{{ fmtDate(r.issue_date) }}</td>
            <td :class="dueClass(r)">{{ r.expiry_date ? fmtDate(r.expiry_date) : 'Không thời hạn' }}
              <div v-if="r.days_left !== null" class="text-xs">{{ r.days_left < 0 ? `quá ${-r.days_left} ngày` : `còn ${r.days_left} ngày` }}</div></td>
            <td><span class="sc-badge" :class="r.verify_status === 'Đã xác minh' ? 'sc-badge-success' : r.verify_status === 'Từ chối' ? 'sc-badge-critical' : 'sc-badge-warning'">{{ r.verify_status }}</span></td>
            <td class="text-right whitespace-nowrap">
              <a v-if="r.attachment" :href="r.attachment" target="_blank" rel="noopener" class="sc-btn-secondary text-xs mr-1"><Icon name="file-text" :size="13" /> Tệp</a>
              <template v-if="r.verify_status === 'Chờ xác minh' && r.can_verify">
                <button v-if="r.attachment" class="sc-btn-primary text-xs mr-1" @click="verify(r, 'Đã xác minh')"><Icon name="check" :size="13" /> Xác minh</button>
                <span v-else class="text-xs text-sc-text-muted mr-2" title="Không xác minh được khi chưa có bản chụp giấy tờ">Chưa có tệp</span>
                <button class="sc-btn-danger text-xs" @click="rejecting = r">Từ chối</button>
              </template>
              <span v-else-if="r.verify_status === 'Chờ xác minh' && r.verify_block" class="text-xs text-sc-text-muted">{{ r.verify_block }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <Modal :open="!!rejecting" title="Từ chối giấy tờ" @close="rejecting = null">
      <p class="text-sm mb-2">{{ rejecting?.doc_type }} {{ rejecting?.doc_no }} — {{ rejecting?.supplier_name }}</p>
      <textarea v-model="reason" rows="3" class="sc-input w-full" placeholder="Lý do (bắt buộc), sẽ gửi cho người tải lên" />
      <template #footer>
        <button class="sc-btn-secondary text-sm" @click="rejecting = null">Hủy</button>
        <button class="sc-btn-danger text-sm" :disabled="!reason.trim()" @click="verify(rejecting, 'Từ chối', reason)">Từ chối</button>
      </template>
    </Modal>
  </div>
</template>
