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
import { fmtVND, fmtDateTime } from '../utils'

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
  </div>
</template>
