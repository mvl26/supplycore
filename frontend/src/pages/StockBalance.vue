<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { call, getList } from '../api'
import PageHeader from '../components/PageHeader.vue'
import Pagination from '../components/Pagination.vue'
import Icon from '../components/Icon.vue'
import { useToastStore } from '../stores/toast'
import { fmtNumber, fmtVNDShort as _fmtVNDShort, fmtVND as _fmtVND, fmtDate, groupWarehouses } from '../utils'
// UX-R9-G2-08: giá trị tồn hiển thị tròn đồng (trước "518.378,38 ₫")
const fmtVND = (v) => _fmtVND(Math.round(Number(v) || 0))
const fmtVNDShort = (v) => _fmtVNDShort(Math.abs(Number(v) || 0) >= 1e6 ? Number(v) : Math.round(Number(v) || 0))

const router = useRouter()
const toast = useToastStore()
const loading = ref(false)
const rows = ref([])

const filters = ref({ item: '', warehouse: '', batch: '' })
const itemSuggestions = ref([])
const whSuggestions = ref([])

const sortKey = ref('item')
const sortDir = ref('asc')
const page = ref(1)
const pageSize = ref(20)

async function load() {
  loading.value = true
  page.value = 1
  try {
    rows.value = await call('supplycore.api.frontend.stock_balance', {
      item: filters.value.item || null,
      warehouse: filters.value.warehouse || null,
      batch: filters.value.batch || null,
    })
  } catch (e) {
    toast.error(`Lỗi: ${e.message}`)
    rows.value = []
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  // Load filter suggestions
  itemSuggestions.value = await getList('SC Item',
    { fields: ['name', 'item_name'], filters: { is_stock_item: 1, disabled: 0 }, limit: 200 })
    .catch(() => [])
  whSuggestions.value = await getList('SC Warehouse',
    { fields: ['name', 'sc_is_usable', 'sc_parent_store', 'sc_warehouse_role'], filters: { is_group: 0, disabled: 0 }, limit: 300 })
    .then(groupWarehouses).catch(() => [])
  load()
})

const totals = computed(() => {
  // L21/T09: chỉ cộng tồn KHẢ DỤNG (đã QC Đạt, không khoá). Lô chưa QC / từ
  // chối / khoá gộp riêng vào "tồn chờ xử lý" để không thổi phồng số liệu.
  let availQty = 0, availValue = 0, heldQty = 0
  for (const r of rows.value) {
    if (r.available) { availQty += (r.qty || 0); availValue += (r.value || 0) }
    else heldQty += (r.qty || 0)
  }
  const distinctItems = new Set(rows.value.map(r => r.item)).size
  const distinctBatches = new Set(rows.value.map(r => r.batch).filter(Boolean)).size
  return { availQty, availValue, heldQty, distinctItems, distinctBatches }
})

const statusFilter = ref('')
const sortedRows = computed(() => {
  const arr = rows.value.filter(r => !statusFilter.value
    || (statusFilter.value === 'avail' ? r.available : statusFilter.value === 'held' ? !r.available
        : (r.sc_batch_status === statusFilter.value || r.warehouse_role === statusFilter.value)))
  const k = sortKey.value, d = sortDir.value === 'asc' ? 1 : -1
  arr.sort((a, b) => {
    const va = a[k], vb = b[k]
    if (va == null && vb == null) return 0
    if (va == null) return 1
    if (vb == null) return -1
    if (typeof va === 'number' && typeof vb === 'number') return (va - vb) * d
    return String(va).localeCompare(String(vb), 'vi') * d
  })
  return arr
})

const totalRows = computed(() => sortedRows.value.length)
const pagedRows = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return sortedRows.value.slice(start, start + pageSize.value)
})

function setSort(key) {
  if (sortKey.value === key) sortDir.value = sortDir.value === 'asc' ? 'desc' : 'asc'
  else { sortKey.value = key; sortDir.value = 'asc' }
  page.value = 1
}
function sortIcon(key) {
  if (sortKey.value !== key) return 'chevrons-up-down'
  return sortDir.value === 'asc' ? 'chevron-up' : 'chevron-down'
}

function openBatch(b) {
  if (b) router.push(`/doc/SC%20Batch/${encodeURIComponent(b)}`)
}
function openItem(i) {
  if (i) router.push(`/doc/SC%20Item/${encodeURIComponent(i)}`)
}

const isExpiringSoon = (date) => {
  if (!date) return false
  const days = (new Date(date) - new Date()) / (1000 * 60 * 60 * 24)
  return days < 30 && days >= 0
}
const isExpired = (date) => date && new Date(date) < new Date()
const qcLabel = (s) => ({
  Accepted: 'Đạt', Rejected: 'Không đạt', Conditional: 'Có điều kiện', Pending: 'Chờ KCS', Pass: 'Đạt', Fail: 'Không đạt',
}[s] || s)
</script>

<template>
  <PageHeader title="Tồn kho hiện tại" icon="bar-chart" code="Tồn kho"
    :subtitle="`${rows.length} bản ghi · ${totals.distinctItems} vật tư · ${totals.distinctBatches} lô`">
    <template #actions>
      <button @click="load" class="sc-btn-secondary text-sm">
        <Icon name="rotate-cw" :size="14" /> Tải lại
      </button>
    </template>
  </PageHeader>

  <!-- Filters -->
  <div class="sc-card p-4 mb-4">
    <div class="grid grid-cols-1 md:grid-cols-4 gap-3">
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Vật tư</label>
        <select v-model="filters.item" @change="load" class="sc-input">
          <option value="">— Tất cả vật tư —</option>
          <option v-for="i in itemSuggestions" :key="i.name" :value="i.name">
            {{ i.name }} {{ i.item_name ? `· ${i.item_name}` : '' }}
          </option>
        </select>
      </div>
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Kho</label>
        <select v-model="filters.warehouse" @change="load" class="sc-input">
          <option value="">— Tất cả kho —</option>
          <option v-for="w in whSuggestions" :key="w.name" :value="w.name">{{ w.label || w.name }}</option>
        </select>
      </div>
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Lô</label>
        <input v-model="filters.batch" @keyup.enter="load"
          class="sc-input" placeholder="Nhập mã lô (Enter để tìm)" />
      </div>
      <div>
        <label class="text-xs text-sc-text-muted block mb-1">Trạng thái</label>
        <select v-model="statusFilter" class="sc-input">
          <option value="">Tất cả</option>
          <option value="avail">Khả dụng</option>
          <option value="held">Không khả dụng</option>
          <option v-for="s in ['Chờ kiểm nhập','Biệt trữ','Tạm khóa','Thu hồi','Chờ hủy','Đang chuyển']" :key="s" :value="s">{{ s }}</option>
        </select>
      </div>
    </div>
  </div>

  <!-- KPI summary -->
  <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
    <div class="sc-card p-4">
      <div class="text-xs text-sc-text-muted">Tồn khả dụng (đạt / có điều kiện KCS, không khóa)</div>
      <div class="text-2xl font-bold font-mono text-sc-navy mt-1">{{ fmtNumber(totals.availQty) }}</div>
    </div>
    <div class="sc-card p-4">
      <div class="text-xs text-sc-text-muted">Giá trị khả dụng</div>
      <div class="text-2xl font-bold font-mono text-sc-navy mt-1" :title="fmtVND(totals.availValue)">{{ fmtVNDShort(totals.availValue) }}</div>
    </div>
    <div class="sc-card p-4">
      <div class="text-xs text-sc-text-muted">Tồn chờ xử lý (chưa QC / từ chối / khoá)</div>
      <div class="text-2xl font-bold font-mono mt-1" :class="totals.heldQty > 0 ? 'text-sc-warning' : 'text-sc-navy'">{{ fmtNumber(totals.heldQty) }}</div>
    </div>
    <div class="sc-card p-4">
      <div class="text-xs text-sc-text-muted">Số vật tư · lô</div>
      <div class="text-2xl font-bold font-mono text-sc-navy mt-1">{{ totals.distinctItems }} · {{ totals.distinctBatches }}</div>
    </div>
  </div>

  <!-- Data table -->
  <div class="sc-card overflow-hidden">
    <div v-if="loading" class="p-10 text-center text-sc-text-muted">Đang tải...</div>
    <div v-else-if="!rows.length" class="p-10 text-center text-sc-text-muted">
      Không có tồn kho khớp với bộ lọc
    </div>
    <div v-else class="overflow-x-auto">
      <table class="sc-table">
        <thead>
          <tr>
            <th @click="setSort('item')" class="cursor-pointer select-none hover:bg-sc-bg">
              Mã VT <span class="text-xs text-sc-royal"><Icon :name="sortIcon('item')" :size="12" /></span>
            </th>
            <th @click="setSort('item_name')" class="cursor-pointer select-none hover:bg-sc-bg">
              Tên <span class="text-xs text-sc-royal"><Icon :name="sortIcon('item_name')" :size="12" /></span>
            </th>
            <th @click="setSort('warehouse')" class="cursor-pointer select-none hover:bg-sc-bg">
              Kho <span class="text-xs text-sc-royal"><Icon :name="sortIcon('warehouse')" :size="12" /></span>
            </th>
            <th @click="setSort('batch')" class="cursor-pointer select-none hover:bg-sc-bg">
              Lô <span class="text-xs text-sc-royal"><Icon :name="sortIcon('batch')" :size="12" /></span>
            </th>
            <th @click="setSort('received_date')" class="cursor-pointer select-none hover:bg-sc-bg">
              Ngày nhập <span class="text-xs text-sc-royal"><Icon :name="sortIcon('received_date')" :size="12" /></span>
            </th>
            <th @click="setSort('supplier_name')" class="cursor-pointer select-none hover:bg-sc-bg">
              NCC <span class="text-xs text-sc-royal"><Icon :name="sortIcon('supplier_name')" :size="12" /></span>
            </th>
            <th @click="setSort('qc_status')" class="cursor-pointer select-none hover:bg-sc-bg">
              KCS <span class="text-xs text-sc-royal"><Icon :name="sortIcon('qc_status')" :size="12" /></span>
            </th>
            <th @click="setSort('expiry_date')" class="cursor-pointer select-none hover:bg-sc-bg">
              HD <span class="text-xs text-sc-royal"><Icon :name="sortIcon('expiry_date')" :size="12" /></span>
            </th>
            <th @click="setSort('qty')" class="text-right cursor-pointer select-none hover:bg-sc-bg">
              SL tồn <span class="text-xs text-sc-royal"><Icon :name="sortIcon('qty')" :size="12" /></span>
            </th>
            <th @click="setSort('value')" class="text-right cursor-pointer select-none hover:bg-sc-bg">
              Giá trị (VND) <span class="text-xs text-sc-royal"><Icon :name="sortIcon('value')" :size="12" /></span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, idx) in pagedRows" :key="idx"
            class="cursor-pointer"
            :class="{ 'bg-red-50': isExpired(r.expiry_date), 'bg-amber-50': isExpiringSoon(r.expiry_date) && !isExpired(r.expiry_date) }">
            <td class="font-mono text-xs" @click="openItem(r.item)">{{ r.item }}</td>
            <td>{{ r.item_name || '—' }}</td>
            <td>{{ r.warehouse }}</td>
            <td class="font-mono text-xs" @click="openBatch(r.batch)">{{ r.batch || (r.loose_negative ? 'Xuất không ghi lô (chờ gán lô)' : r.loose_no_batch ? 'Chưa gắn lô (không xuất cấp phát được)' : (r.value_residual ? 'Chênh lệch giá trị (không còn số lượng)' : '—')) }}
              <div v-if="r.bins" class="text-[11px] text-sc-text-muted font-sans" title="Vị trí đang cất">📍 {{ r.bins }}</div></td>
            <td class="text-xs">{{ r.received_date ? fmtDate(r.received_date) : '—' }}</td>
            <td>{{ r.supplier_name || '—' }}</td>
            <td>
              <span v-if="r.qc_status" :class="['sc-badge', r.qc_status === 'Accepted' ? 'sc-badge-success' : r.qc_status === 'Rejected' ? 'sc-badge-critical' : 'sc-badge-warning']">
                {{ qcLabel(r.qc_status) }}
              </span>
              <span v-if="r.sc_batch_status && r.sc_batch_status !== 'Khả dụng'"
                :class="['sc-badge ml-1', ['Thu hồi','Chờ hủy','Đã hủy','Tạm khóa'].includes(r.sc_batch_status) ? 'sc-badge-critical' : 'sc-badge-warning']">
                {{ r.sc_batch_status }}</span>
              <span v-else-if="r.blocked" class="sc-badge sc-badge-critical ml-1">Khóa</span>
              <span v-if="r.warehouse_role && r.warehouse_role !== 'Bình thường' && r.warehouse_role !== r.sc_batch_status" class="sc-badge sc-badge-warning ml-1"
                :title="'Kho tạm — không cấp phát (F23)'">Kho {{ r.warehouse_role }}</span>
            </td>
            <td>
              <span :class="{ 'text-sc-danger font-semibold': isExpired(r.expiry_date),
                              'text-sc-warning font-medium': isExpiringSoon(r.expiry_date) && !isExpired(r.expiry_date) }">
                {{ r.expiry_date ? fmtDate(r.expiry_date) : '—' }}
              </span>
            </td>
            <td class="text-right font-mono font-semibold">{{ fmtNumber(r.qty) }}</td>
            <td class="text-right font-mono" :title="fmtVND(r.value)">{{ fmtVND(r.value) }}</td>
          </tr>
        </tbody>
      </table>
      <Pagination :total="totalRows" :page="page" :pageSize="pageSize"
        :loading="loading"
        @update:page="page = $event"
        @update:pageSize="(s) => { pageSize = s; page = 1 }" />
    </div>
  </div>
</template>
