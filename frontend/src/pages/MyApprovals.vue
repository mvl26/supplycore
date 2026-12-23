<script setup>
import { roleLabel } from '../i18n'
// F03 — "Chờ tôi duyệt": chứng từ đang ở bậc mà người xem được duyệt (kể cả ủy quyền).
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { approval as api } from '../api'
import { useAccessStore } from '../stores/access'
import { useToastStore } from '../stores/toast'
import { useApprovalStore } from '../stores/approval'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import Modal from '../components/Modal.vue'
import { fmtVND, fmtDateTime, fmtDate } from '../utils'
import { askConfirm } from '../stores/confirm'

const router = useRouter()
const toast = useToastStore()
const badge = useApprovalStore()

const rows = ref([])
const doctypes = ref([])
const loading = ref(true)
const fDoctype = ref('')
const fWarehouse = ref('')
const fOverdue = ref(false)

async function load() {
  loading.value = true
  try {
    const r = await api.myPending()
    rows.value = r.rows || []
    doctypes.value = r.doctypes || []
    badge.set(rows.value.length, rows.value.filter(x => x.overdue).length)
  } catch (e) { toast.error(e.message) } finally { loading.value = false }
}
onMounted(load)

const warehouses = computed(() => [...new Set(rows.value.map(r => r.warehouse).filter(Boolean))].sort())
const countBy = computed(() => rows.value.reduce((m, r) => ((m[r.doctype] = (m[r.doctype] || 0) + 1), m), {}))
const shown = computed(() => rows.value.filter(r =>
  (!fDoctype.value || r.doctype === fDoctype.value) &&
  (!fWarehouse.value || r.warehouse === fWarehouse.value) &&
  (!fOverdue.value || r.overdue)))

const open = (r) => router.push(`/doc/${encodeURIComponent(r.doctype)}/${encodeURIComponent(r.name)}`)
// UX-V32-09: chỉ hiện khi xem được danh sách ủy quyền
const _acc = useAccessStore()
const canDelegate = computed(() => _acc.canDoctype('SC Approval Delegation', 'read'))
// UX-V31-D9-06: "Đã duyệt mà vẫn nháp" — cho Trưởng phòng VT / Kế toán trưởng; danh sách đúng phải rỗng
const canStuck = computed(() => (_acc.roles || []).some(r => ['SupplyCore Manager', 'SupplyCore Chief Accountant', 'System Manager'].includes(r)))
const stuck = ref(null)
async function loadStuck() {
  try { stuck.value = (await api.approvedButDraft()).rows || [] } catch (e) { toast.error(e.message) }
}
onMounted(() => { if (canStuck.value) loadStuck() })
// UX-R6-R6-G3-01 (Q12): chứng từ lùi ngày quá giới hạn chờ Kế toán trưởng ghi sổ kèm lý do
const isKTT = computed(() => (_acc.roles || []).some(r => ['SupplyCore Chief Accountant', 'System Manager'].includes(r)))
const bdRows = ref(null)
const bdBusy = ref('')
async function loadBackdate() {
  try { bdRows.value = (await api.backdateQueue()).rows || [] } catch (e) { toast.error(e.message) }
}
onMounted(() => { if (isKTT.value) loadBackdate() })
// UX-R7-G3-02: KTT xem nội dung chứng từ (chỉ đọc) trước khi ghi sổ — qua endpoint của hàng chờ, không cần DocPerm đọc
const bdView = ref(null)
const bdViewLoading = ref('')
async function viewBackdate(r) {
  bdViewLoading.value = r.doctype + r.name
  try { bdView.value = await api.backdatePreview(r.doctype, r.name) } catch (e) { toast.error(e.message) } finally { bdViewLoading.value = '' }
}
function fmtCell(v, ft) {
  if (v === null || v === undefined || v === '') return '—'
  if (ft === 'Currency') return fmtVND(v)
  if (ft === 'Date') return fmtDate(v)
  if (ft === 'Float' || ft === 'Int') return Number(v).toLocaleString('vi-VN', { maximumFractionDigits: 3 })
  return v
}
async function postBackdate(r) {
  const res = await askConfirm({ title: `Ghi sổ lùi ngày ${r.name}?`,
    message: `${r.label}: ngày chứng từ ${fmtDate(r.posting_date)} lùi ${r.days ?? '?'} ngày so với ngày lập ${fmtDate(r.created_on)} (giới hạn ${r.limit ?? 3} ngày). Lý do được lưu thành bình luận trên chứng từ.`,
    confirmText: 'Ghi sổ', reasonLabel: 'Lý do ghi lùi ngày', reasonPlaceholder: 'Ví dụ: chứng từ giấy về muộn, nhập bù theo ngày thực tế…' })
  if (!res) return
  bdBusy.value = r.doctype + r.name
  try {
    await api.backdatePost(r.doctype, r.name, res.reason)
    toast.success(`Đã ghi sổ ${r.name} theo ngày ${fmtDate(r.posting_date)}`)
    await loadBackdate()
    if (canStuck.value) loadStuck()
  } catch (e) { toast.error(e.message) } finally { bdBusy.value = '' }
}
// UX-R9-G3-03: KTT trả lại người lập (kèm lý do) — đóng việc, mở khóa để người lập sửa / xóa
async function returnBackdate(r) {
  const res = await askConfirm({ title: `Trả lại ${r.name} cho người lập?`,
    message: `${r.label} ${r.name} rời hàng chờ ghi sổ lùi ngày, người lập (${r.owner_name}) được sửa lại${r.approval_status ? ' và trình duyệt lại từ bậc 1' : ''}. Lý do được lưu thành bình luận và báo cho người lập.`,
    confirmText: 'Trả lại', danger: true, reasonLabel: 'Lý do trả lại', reasonPlaceholder: 'Ví dụ: sai ngày chứng từ, cần sửa số tiền…' })
  if (!res) return
  bdBusy.value = r.doctype + r.name
  try {
    await api.backdateReturn(r.doctype, r.name, res.reason)
    toast.success(`Đã trả lại ${r.name} cho người lập`)
    await loadBackdate()
  } catch (e) { toast.error(e.message) } finally { bdBusy.value = '' }
}
</script>

<template>
  <div>
    <PageHeader title="Chờ tôi duyệt" subtitle="Chứng từ đang chờ anh/chị duyệt ở bậc hiện tại">
      <template #actions>
        <router-link v-if="canDelegate" to="/list/SC%20Approval%20Delegation" class="sc-btn-secondary text-sm">
          <Icon name="users" :size="14" /> Ủy quyền duyệt
        </router-link>
        <button class="sc-btn-secondary text-sm" @click="load"><Icon name="refresh-ccw" :size="14" /> Tải lại</button>
      </template>
    </PageHeader>

    <div class="flex flex-wrap gap-2 items-center mb-4">
      <button class="sc-chip" :class="{ on: !fDoctype }" @click="fDoctype = ''">Tất cả <b>{{ rows.length }}</b></button>
      <!-- U-12: chỉ hiện loại chứng từ đang có việc chờ duyệt -->
      <button v-for="d in doctypes.filter(x => countBy[x.doctype] || fDoctype === x.doctype)" :key="d.doctype" class="sc-chip" :class="{ on: fDoctype === d.doctype }"
        @click="fDoctype = d.doctype">
        {{ d.label }} <b v-if="countBy[d.doctype]">{{ countBy[d.doctype] }}</b>
      </button>
      <select v-if="warehouses.length" v-model="fWarehouse" class="sc-input w-auto text-sm" aria-label="Kho">
        <option value="">— Mọi kho —</option>
        <option v-for="w in warehouses" :key="w" :value="w">{{ w }}</option>
      </select>
      <label class="flex items-center gap-2 text-sm ml-1">
        <input v-model="fOverdue" type="checkbox" /> Chỉ quá hạn
      </label>
    </div>

    <div class="sc-card overflow-x-auto">
      <table class="w-full text-sm">
        <thead class="bg-sc-bg">
          <tr class="text-left text-xs text-sc-text-muted">
            <th class="px-4 py-2">Chứng từ</th>
            <th class="px-4 py-2">Đối tượng</th>
            <th class="px-4 py-2 text-right">Số tiền</th>
            <th class="px-4 py-2">Người lập</th>
            <th class="px-4 py-2">Bậc</th>
            <th class="px-4 py-2">Chờ từ</th>
            <th class="px-4 py-2">Hạn</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="loading"><td colspan="7" class="px-4 py-8 text-center text-sc-text-muted">Đang tải…</td></tr>
          <tr v-else-if="!shown.length">
            <td colspan="7" class="px-4 py-10 text-center text-sc-text-muted">
              <Icon name="check-circle" :size="22" class="inline mb-1" /><br />Không có chứng từ nào chờ anh/chị duyệt.
            </td>
          </tr>
          <tr v-for="r in shown" :key="r.doctype + r.name" class="border-t border-sc-border hover:bg-sc-bg cursor-pointer"
            tabindex="0" @click="open(r)" @keydown.enter="open(r)">
            <td class="px-4 py-2">
              <div class="font-medium text-sc-royal">{{ r.name }}</div>
              <div class="text-xs text-sc-text-muted">{{ r.label }}</div>
            </td>
            <td class="px-4 py-2">{{ r.party || '—' }}<div v-if="r.warehouse" class="text-xs text-sc-text-muted">{{ r.warehouse }}</div></td>
            <td class="px-4 py-2 text-right whitespace-nowrap">{{ r.amount != null ? fmtVND(r.amount) : '—' }}</td>
            <td class="px-4 py-2">{{ r.owner_name }}</td>
            <td class="px-4 py-2 whitespace-nowrap">
              {{ r.step_no }}/{{ r.steps_total }} · {{ roleLabel(r.role) }}
              <div v-if="r.on_behalf_of" class="text-xs text-sc-text-muted">thay {{ r.on_behalf_of }}</div>
            </td>
            <td class="px-4 py-2 whitespace-nowrap text-xs">{{ fmtDateTime(r.step_started_at) }}</td>
            <td class="px-4 py-2 whitespace-nowrap">
              <span v-if="r.overdue" class="sc-pill r">Quá hạn</span>
              <span v-else class="text-xs text-sc-text-muted">{{ fmtDateTime(r.due_at) }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="isKTT" class="sc-card overflow-x-auto mt-6">
      <div class="flex items-center justify-between px-4 py-3 border-b border-sc-border">
        <div>
          <div class="font-semibold">Chờ Kế toán trưởng ghi sổ lùi ngày</div>
          <div class="text-xs text-sc-text-muted">Chứng từ có ngày lùi quá giới hạn so với ngày lập — chỉ Kế toán trưởng ghi sổ, bắt buộc nhập lý do.</div>
        </div>
        <button class="sc-btn-secondary text-sm" @click="loadBackdate"><Icon name="refresh-ccw" :size="14" /> Tải lại</button>
      </div>
      <table class="w-full text-sm">
        <thead class="bg-sc-bg">
          <tr class="text-left text-xs text-sc-text-muted">
            <th class="px-4 py-2">Chứng từ</th><th class="px-4 py-2">Ngày chứng từ</th><th class="px-4 py-2">Ngày lập</th>
            <th class="px-4 py-2 text-right">Số tiền</th><th class="px-4 py-2">Người lập</th><th class="px-4 py-2"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="bdRows === null"><td colspan="6" class="px-4 py-6 text-center text-sc-text-muted">Đang tải…</td></tr>
          <tr v-else-if="!bdRows.length"><td colspan="6" class="px-4 py-6 text-center text-sc-text-muted">Không có chứng từ nào.</td></tr>
          <tr v-for="r in bdRows || []" :key="'b' + r.doctype + r.name" class="border-t border-sc-border">
            <td class="px-4 py-2"><div class="font-medium">{{ r.name }}</div><div class="text-xs text-sc-text-muted">{{ r.label }}</div></td>
            <td class="px-4 py-2 whitespace-nowrap">{{ fmtDate(r.posting_date) }}<div v-if="r.days" class="text-xs text-sc-text-muted">lùi {{ r.days }} ngày</div></td>
            <td class="px-4 py-2 whitespace-nowrap">{{ fmtDate(r.created_on) }}</td>
            <td class="px-4 py-2 text-right whitespace-nowrap">{{ r.amount != null ? fmtVND(r.amount) : '—' }}</td>
            <td class="px-4 py-2">{{ r.owner_name }}<div v-if="r.requested_by && r.requested_by !== r.owner_name" class="text-xs text-sc-text-muted">chuyển: {{ r.requested_by }}</div></td>
            <td class="px-4 py-2 whitespace-nowrap text-right">
              <button class="sc-btn-secondary text-xs mr-1" :disabled="bdViewLoading === r.doctype + r.name" @click="viewBackdate(r)"><Icon name="eye" :size="12" /> Xem</button>
              <button v-if="_acc.canDoctype(r.doctype, 'read')" class="sc-btn-secondary text-xs mr-1" @click="open(r)">Mở</button>
              <button class="sc-btn-secondary text-xs mr-1" :disabled="bdBusy === r.doctype + r.name" @click="returnBackdate(r)">
                <Icon name="x-circle" :size="12" /> Trả lại người lập</button>
              <button class="bg-sc-success hover:bg-green-700 text-white px-3 py-1 rounded-md text-xs disabled:opacity-50"
                :disabled="bdBusy === r.doctype + r.name" @click="postBackdate(r)"><Icon name="check" :size="12" /> Ghi sổ lùi ngày</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="canStuck" class="sc-card overflow-x-auto mt-6">
      <div class="flex items-center justify-between px-4 py-3 border-b border-sc-border">
        <div>
          <div class="font-semibold">Đã duyệt mà vẫn nháp</div>
          <div class="text-xs text-sc-text-muted">Chứng từ đã duyệt bậc cuối nhưng chưa ghi sổ được — mở chứng từ để xử lý (ghi sổ lại hoặc trả về người lập). Danh sách đúng phải rỗng.</div>
        </div>
        <button class="sc-btn-secondary text-sm" @click="loadStuck"><Icon name="refresh-ccw" :size="14" /> Tải lại</button>
      </div>
      <table class="w-full text-sm">
        <thead class="bg-sc-bg">
          <tr class="text-left text-xs text-sc-text-muted">
            <th class="px-4 py-2">Chứng từ</th><th class="px-4 py-2">Đối tượng</th><th class="px-4 py-2 text-right">Số tiền</th>
            <th class="px-4 py-2">Người lập</th><th class="px-4 py-2">Người duyệt cuối</th><th class="px-4 py-2">Cập nhật</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="stuck === null"><td colspan="6" class="px-4 py-6 text-center text-sc-text-muted">Đang tải…</td></tr>
          <tr v-else-if="!stuck.length"><td colspan="6" class="px-4 py-6 text-center text-sc-text-muted">Không có chứng từ nào.</td></tr>
          <tr v-for="r in stuck || []" :key="'s' + r.doctype + r.name" class="border-t border-sc-border hover:bg-sc-bg cursor-pointer"
            tabindex="0" @click="open(r)" @keydown.enter="open(r)">
            <td class="px-4 py-2"><div class="font-medium text-sc-royal">{{ r.name }}</div><div class="text-xs text-sc-text-muted">{{ r.label }}</div></td>
            <td class="px-4 py-2">{{ r.party || '—' }}</td>
            <td class="px-4 py-2 text-right whitespace-nowrap">{{ r.amount != null ? fmtVND(r.amount) : '—' }}</td>
            <td class="px-4 py-2">{{ r.owner_name }}</td>
            <td class="px-4 py-2">{{ r.approved_by || '—' }}</td>
            <td class="px-4 py-2 whitespace-nowrap text-xs">{{ fmtDateTime(r.modified) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
      <Modal :open="!!bdView" :title="bdView ? `${bdView.label} ${bdView.name} — xem trước khi ghi sổ` : ''" size="xl" @close="bdView = null">
      <template v-if="bdView">
        <div class="text-xs text-sc-text-muted mb-3">Bản xem chỉ đọc. Ngày chứng từ {{ fmtDate(bdView.posting_date) }} · Người lập {{ bdView.owner_name }}<span v-if="bdView.amount != null"> · Giá trị {{ fmtVND(bdView.amount) }}</span></div>
        <dl class="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-1 text-sm mb-4">
          <template v-for="h in bdView.header" :key="h.label">
            <div class="flex gap-2"><dt class="text-sc-text-muted min-w-[9rem]">{{ h.label }}</dt><dd class="font-medium break-words">{{ fmtCell(h.value, h.fieldtype) }}</dd></div>
          </template>
        </dl>
        <div v-for="t in bdView.tables" :key="t.label" class="mb-4 overflow-x-auto">
          <div class="font-semibold text-sm mb-1">{{ t.label }} ({{ t.rows.length + t.more }} dòng)</div>
          <table class="w-full text-xs border border-sc-border">
            <thead class="bg-sc-bg"><tr><th class="px-2 py-1 text-left">#</th><th v-for="c in t.columns" :key="c.fieldname" class="px-2 py-1 text-left">{{ c.label }}</th></tr></thead>
            <tbody>
              <tr v-for="(row, i) in t.rows" :key="i" class="border-t border-sc-border">
                <td class="px-2 py-1">{{ i + 1 }}</td>
                <td v-for="c in t.columns" :key="c.fieldname" class="px-2 py-1" :class="['Currency','Float','Int'].includes(c.fieldtype) ? 'text-right whitespace-nowrap' : ''">{{ fmtCell(row[c.fieldname], c.fieldtype) }}</td>
              </tr>
            </tbody>
          </table>
          <div v-if="t.more" class="text-xs text-sc-text-muted mt-1">… còn {{ t.more }} dòng</div>
        </div>
      </template>
      <template #footer>
        <button class="sc-btn-secondary text-sm" @click="bdView = null">Đóng</button>
      </template>
    </Modal>
  </div>
</template>
