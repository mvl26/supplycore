<script setup>
import DateInput from '../components/DateInput.vue'
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getList, count, VOUCHER_IO_DOCTYPES as VIO_LIST } from '../api'
import { DT, MODULES } from '../modules'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import DataTable from '../components/DataTable.vue'
import { ensureLinkMeta, listLink } from '../linkPeek'  // UX-LINKPEEK
import FieldInput from '../components/FieldInput.vue'
import Pagination from '../components/Pagination.vue'
import ListImportExport from '../components/ListImportExport.vue'
import VoucherIO from '../components/VoucherIO.vue'

// Doctype hỗ trợ xuất/nhập Excel 2 sheet (phiếu cha-con) — khớp voucher_io.CONFIGS
const VOUCHER_IO_DOCTYPES = new Set(VIO_LIST)
import { useAccessStore } from '../stores/access'
import { bhytOn, stripBhytColumns } from '../features'
import { useToastStore } from '../stores/toast'

const access = useAccessStore()

const route = useRoute()
const router = useRouter()
const toast = useToastStore()

const doctype = computed(() => decodeURIComponent(route.params.dt))
const cfg = computed(() => DT[doctype.value])
// V-04: sổ sách sinh tự động (Sổ kho, nhật ký quét…) không tạo tay
const canCreate = computed(() => !cfg.value?.readonly && access.canDoctype(doctype.value, 'create'))

// Columns trở thành sortable mặc định (server-side qua order_by SQL)
const columns = computed(() => {
  if (!cfg.value) return []
  const cols = bhytOn(access) ? cfg.value.listColumns : stripBhytColumns(cfg.value.listColumns)
  return cols.map(c => ({ ...c, sortable: c.sortable !== false }))
})

// === State ===
const rows = ref([])
const total = ref(0)
const loading = ref(false)
const search = ref('')
const page = ref(1)
const pageSize = ref(20)
const sortKey = ref('')
const sortDir = ref('desc')
const showFilters = ref(false)
const columnFilters = ref({})  // { fieldName: 'value' }

const PAGE_SIZES = [10, 20, 50, 100]

// Trường ngày mặc định cho mỗi DocType (fallback 'modified')
const DATE_FIELD_BY_DT = {
  'SC Material Request': 'transaction_date',
  'SC Purchase Order': 'transaction_date',
  'SC Purchase Receipt': 'posting_date',
  'SC Stock Entry': 'posting_date',
  'SC Quality Inspection': 'inspection_date',
  'SC Alert': 'alert_date',
  'SC Framework Contract': 'valid_from',
  'SC Delivery Request': 'posting_date',
  'SC Physical Count': 'count_date',
  'SC Inventory Count Sheet': 'count_date',
  'SC Stock Reconciliation': 'posting_date',
  'SC Recall': 'recall_date',
}
const dateField = computed(() =>
  DATE_FIELD_BY_DT[doctype.value] || 'modified')

const sortOptions = computed(() => {
  const df = dateField.value
  return [
    { value: `${df}|desc`, label: `Mới nhất (${df === 'modified' ? 'cập nhật' : 'ngày'})` },
    { value: `${df}|asc`,  label: `Cũ nhất` },
    { value: 'name|asc',   label: 'Mã/Tên A → Z' },
    { value: 'name|desc',  label: 'Mã/Tên Z → A' },
    { value: 'creation|desc', label: 'Tạo mới nhất' },
    { value: 'creation|asc',  label: 'Tạo cũ nhất' },
  ]
})

const currentSortVal = computed({
  get: () => sortKey.value ? `${sortKey.value}|${sortDir.value}` : '',
  set: (v) => {
    const [k, d] = (v || '').split('|')
    sortKey.value = k || ''
    sortDir.value = d === 'asc' ? 'asc' : 'desc'
    page.value = 1
    loadAndSync()
  },
})

// === Build filters ===
function isDateCol(key) {
  const c = columns.value.find(c => c.key === key)
  return c && (c.type === 'date' || c.type === 'datetime')
}

// Cặp date columns merge thành 1 filter dải ngày (period overlap)
const dateRangePairs = computed(() => cfg.value?.dateRangePairs || [])
const pairedColKeys = computed(() => {
  const s = new Set()
  for (const p of dateRangePairs.value) { s.add(p.start); s.add(p.end) }
  return s
})
const pairKey = (p) => `__range__${p.start}__${p.end}`

function hasFilterValue(v) {
  if (v == null || v === '') return false
  if (typeof v === 'object') return !!(v.from || v.to)
  return true
}

// UX-V46-03: bộ lọc cố định từ thẻ Tổng quan (?f=[[field, op, value]...]&fl=nhãn)
const presetFilters = computed(() => { try { const f = JSON.parse(route.query.f || '[]'); return Array.isArray(f) ? f : [] } catch (e) { return [] } })
function clearPreset() { const q = { ...route.query }; delete q.f; delete q.fl; router.replace({ query: q }).then(() => load()).catch(() => {}) }
function buildFilters() {
  const filters = [...presetFilters.value]
  if (search.value) {
    filters.push(['name', 'like', `%${search.value}%`])
  }
  for (const [k, v] of Object.entries(columnFilters.value)) {
    if (!hasFilterValue(v)) continue
    // Pair: __range__startField__endField → overlap với period [v.from, v.to]
    if (k.startsWith('__range__')) {
      const [, , startF, endF] = k.split('__')
      if (!startF || !endF) continue
      // Overlap: start <= picked.to AND end >= picked.from
      if (v.to)   filters.push([startF, '<=', v.to])
      if (v.from) filters.push([endF,   '>=', v.from])
      continue
    }
    const col = columns.value.find(c => c.key === k)
    if (typeof v === 'object') {
      // Date range cho 1 cột đơn: {from, to}
      if (v.from) filters.push([k, '>=', v.from])
      if (v.to)   filters.push([k, '<=', v.to])
    } else if (col && col.type === 'check') {
      filters.push([k, '=', Number(v)])
    } else {
      filters.push([k, 'like', `%${v}%`])
    }
  }
  return filters
}

// Đếm số filter cột đang active
function activeFilterCount() {
  return Object.values(columnFilters.value).filter(hasFilterValue).length
}

// Init filter slot khi mở "Lọc cột" lần đầu — đảm bảo date col có object {from, to}
function ensureFilterSlot(key) {
  if (columnFilters.value[key] !== undefined) return
  columnFilters.value[key] = isDateCol(key) ? { from: '', to: '' } : ''
}

function buildOrderBy() {
  if (sortKey.value) return `${sortKey.value} ${sortDir.value}`
  return cfg.value?.defaultOrderBy || 'modified desc'
}

// === Load ===
// UX-R11-G3-R10-G3-12: "Từ chối" do người duyệt / KTT trả lại người lập sửa (backend gắn approval_returned) → nhãn
// "Đã trả lại để sửa" thay cho "Từ chối" trên danh sách (như trang chi tiết)
function markReturned(list) {
  return (list || []).map((r) => (r && r.approval_returned && r.approval_status === 'Từ chối')
    ? { ...r, approval_status: 'Đã trả lại để sửa' } : r)
}

async function load() {
  if (!cfg.value) return
  loading.value = true
  try {
    const filters = buildFilters()
    const start = (page.value - 1) * pageSize.value
    const [data, cnt] = await Promise.all([
      getList(doctype.value, {
        fields: cfg.value.listFields,
        filters,
        order_by: buildOrderBy(),
        limit: pageSize.value,
        start,
      }),
      count(doctype.value, filters).catch(() => 0),
    ])
    rows.value = markReturned(data)
    total.value = cnt
    // Nếu page hiện tại lớn hơn tổng số trang (do filter đổi) → quay về trang cuối hợp lệ
    const maxPage = Math.max(1, Math.ceil(cnt / pageSize.value))
    if (page.value > maxPage) {
      page.value = maxPage
      const startFix = (page.value - 1) * pageSize.value
      rows.value = markReturned(await getList(doctype.value, {
        fields: cfg.value.listFields,
        filters,
        order_by: buildOrderBy(),
        limit: pageSize.value,
        start: startFix,
      }))
    }
  } catch (e) {
    toast.error(`Lỗi tải: ${e.message}`)
    rows.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

// === URL sync (giữ trạng thái khi reload) ===
function syncToRoute() {
  const q = { ...route.query }
  q.page = page.value > 1 ? String(page.value) : undefined
  q.size = pageSize.value !== 20 ? String(pageSize.value) : undefined
  q.q = search.value || undefined
  q.sort = currentSortVal.value || undefined
  // Chỉ persist filter có giá trị
  const cleanFlt = {}
  for (const [k, v] of Object.entries(columnFilters.value)) {
    if (hasFilterValue(v)) cleanFlt[k] = v
  }
  q.flt = Object.keys(cleanFlt).length ? JSON.stringify(cleanFlt) : undefined
  // Loại bỏ key undefined
  Object.keys(q).forEach(k => q[k] === undefined && delete q[k])
  router.replace({ query: q }).catch(() => {})
}

function loadAndSync() {
  syncToRoute()
  load()
}

function loadFromRoute() {
  const q = route.query
  page.value = Number(q.page) || 1
  pageSize.value = PAGE_SIZES.includes(Number(q.size)) ? Number(q.size) : 20
  search.value = q.q || ''
  if (q.sort) {
    const [k, d] = String(q.sort).split('|')
    sortKey.value = k || ''
    sortDir.value = d === 'asc' ? 'asc' : 'desc'
  } else {
    sortKey.value = ''
    sortDir.value = 'desc'
  }
  try {
    columnFilters.value = q.flt ? JSON.parse(q.flt) : {}
  } catch (e) { columnFilters.value = {} }
  showFilters.value = activeFilterCount() > 0
}

// === Watchers ===
let suppressWatch = false
watch(doctype, () => {
  suppressWatch = true
  loadFromRoute()
  load()
  // Cho phép watcher chạy lại ở next tick
  setTimeout(() => { suppressWatch = false }, 0)
})

// Debounce search (FieldInput chỉ emit update:modelValue → watch ref)
let searchTimer = null
watch(search, () => {
  if (suppressWatch) return
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    page.value = 1
    loadAndSync()
  }, 300)
})

// Debounce column filter inputs
let filterTimer = null
function onFilterInput() {
  clearTimeout(filterTimer)
  filterTimer = setTimeout(() => {
    page.value = 1
    loadAndSync()
  }, 300)
}

// === Sort qua click column header ===
function onSort({ key, dir }) {
  sortKey.value = key
  sortDir.value = dir
  page.value = 1
  loadAndSync()
}

// === Pagination handlers ===
function onPageChange(p) { page.value = p; loadAndSync() }
function onPageSizeChange(s) { pageSize.value = s; page.value = 1; loadAndSync() }

// === Filter row toggle ===
function toggleFilters() {
  showFilters.value = !showFilters.value
  if (!showFilters.value) {
    columnFilters.value = {}
    page.value = 1
    loadAndSync()
  }
}

function clearAll() {
  search.value = ''
  columnFilters.value = {}
  sortKey.value = ''
  sortDir.value = 'desc'
  page.value = 1
  loadAndSync()
}

// UX-LINKPEEK: cột là trường Link (NCC, kho, khoa, vật tư…) → bấm mở panel xem nhanh, không mở cả dòng
watch(doctype, (dt) => { if (dt) ensureLinkMeta(dt) }, { immediate: true })
function linkFor(r, c) {
  return listLink(doctype.value, r, c.key)
}

// === Navigation ===
function openRow(r) {
  router.push(`/doc/${encodeURIComponent(doctype.value)}/${encodeURIComponent(r.name)}`)
}
function newDoc() {
  router.push(`/doc/${encodeURIComponent(doctype.value)}/new`)
}

onMounted(() => {
  suppressWatch = true
  loadFromRoute()
  load()
  setTimeout(() => { suppressWatch = false }, 0)
})
</script>

<template>
  <!-- UX-V82: không có quyền đọc thì nói đúng là không có quyền (không phải "chưa có màn hình") -->
  <div v-if="access.doctypes && !access.canDoctype(doctype, 'read') && (!cfg || access.doctypes[doctype])" class="sc-card p-10 text-center text-sc-text-muted">
    Vai trò của anh/chị không được xem danh sách này. Liên hệ Trưởng phòng VT hoặc quản trị hệ thống nếu cần.
  </div>
  <div v-else-if="!cfg" class="sc-card p-10 text-center text-sc-text-muted">
    Loại chứng từ này chưa có màn hình trên giao diện — liên hệ quản trị hệ thống.
  </div>
  <div v-else>
    <PageHeader :title="cfg.label" :icon="cfg.icon" :code="cfg.moduleLabel || MODULES.find(m => m.id === cfg.module)?.name || ''"
      :subtitle="`${total.toLocaleString('vi-VN')} bản ghi${search || activeFilterCount() ? ' (đã lọc)' : ''}`">
      <template #actions>
        <button @click="load" class="sc-btn-secondary text-sm" title="Tải lại"><Icon name="rotate-cw" :size="14" /></button>
        <VoucherIO v-if="VOUCHER_IO_DOCTYPES.has(doctype)"
          :doctype="doctype" :label="cfg.label"
          :filters="buildFilters()" :order-by="buildOrderBy()"
          :can-import="canCreate"
          @imported="load" />
        <ListImportExport v-else :doctype="doctype" :list-columns="columns"
          :filters="buildFilters()" :order-by="buildOrderBy()"
          :can-import="canCreate && (!access.doctypes?.[doctype] || !!access.doctypes[doctype].import)"
          @imported="load" />
        <button v-if="canCreate"
          @click="newDoc" class="sc-btn-primary text-sm"><Icon name="plus" :size="14" /> Tạo mới</button>
      </template>
    </PageHeader>

    <!-- Toolbar: search + sort + filter toggle + page size -->
    <div class="sc-card p-3 mb-4 flex flex-wrap items-center gap-3">
      <FieldInput v-model="search" placeholder="Tìm theo mã/tên..."
        prefix-icon="search"
        class="flex-1 min-w-[200px] max-w-md"
        @keyup.enter="loadAndSync" />

      <div class="flex items-center gap-1 text-sm">
        <label class="text-sc-text-muted">Sắp xếp:</label>
        <select v-model="currentSortVal" class="sc-input py-1 px-2 text-sm">
          <option value="">— Mặc định —</option>
          <option v-for="o in sortOptions" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
      </div>

      <button @click="toggleFilters" class="sc-btn-secondary text-sm"
        :class="showFilters ? '!bg-sc-navy !text-white' : ''"
        title="Bật/tắt bộ lọc theo cột">
        <Icon name="filter" :size="14" /> Lọc cột
        <span v-if="activeFilterCount()" class="ml-1 text-xs">
          ({{ activeFilterCount() }})
        </span>
      </button>

      <button v-if="search || activeFilterCount() || sortKey"
        @click="clearAll" class="text-xs text-sc-text-muted hover:text-sc-danger underline">
        <Icon name="x" :size="14" /> Xoá lọc
      </button>
    </div>

    <!-- Column filter row -->
    <div v-if="showFilters" class="sc-card p-3 mb-4">
      <div class="text-xs text-sc-text-muted mb-2">
        Lọc theo cột — cặp ngày Từ/Đến gộp thành 1 dải lọc khoảng giữa:
      </div>
      <div class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-2">
        <!-- Pair date range: 2 picker, filter overlap với khoảng giữa -->
        <div v-for="p in dateRangePairs" :key="pairKey(p)" class="flex flex-col col-span-2">
          <label class="text-xs text-sc-text-muted mb-0.5">
            {{ p.label }} <span class="italic">(dải lọc giữa)</span>
          </label>
          <div class="flex items-center gap-1">
            <DateInput :model-value="(columnFilters[pairKey(p)] && columnFilters[pairKey(p)].from) || ''"
              @update:model-value="v => {
                const k = pairKey(p);
                const cur = typeof columnFilters[k] === 'object' ? columnFilters[k] : {};
                columnFilters[k] = { from: v, to: cur.to || '' };
                onFilterInput();
              }"
              input-class="sc-input py-1 text-xs flex-1" aria-label="Từ ngày" />
            <span class="text-sc-text-muted text-xs"><Icon name="arrow-right" :size="14" /></span>
            <DateInput :model-value="(columnFilters[pairKey(p)] && columnFilters[pairKey(p)].to) || ''"
              @update:model-value="v => {
                const k = pairKey(p);
                const cur = typeof columnFilters[k] === 'object' ? columnFilters[k] : {};
                columnFilters[k] = { from: cur.from || '', to: v };
                onFilterInput();
              }"
              input-class="sc-input py-1 text-xs flex-1" aria-label="Đến ngày" />
          </div>
        </div>

        <template v-for="c in columns" :key="c.key">
          <div v-if="!pairedColKeys.has(c.key)" class="flex flex-col">
            <label class="text-xs text-sc-text-muted mb-0.5">{{ c.label }}</label>
            <!-- Cột date/datetime đơn lẻ: 2 input chọn ngày (từ / đến) -->
            <template v-if="c.type === 'date' || c.type === 'datetime'">
              <div class="flex items-center gap-1">
                <DateInput :model-value="(columnFilters[c.key] && columnFilters[c.key].from) || ''"
              @update:model-value="v => {
                    const cur = typeof columnFilters[c.key] === 'object' ? columnFilters[c.key] : {};
                    columnFilters[c.key] = { from: v, to: cur.to || '' };
                    onFilterInput();
                  }"
              input-class="sc-input py-1 text-xs flex-1" aria-label="Từ ngày" />
                <span class="text-sc-text-muted text-xs"><Icon name="arrow-right" :size="14" /></span>
                <DateInput :model-value="(columnFilters[c.key] && columnFilters[c.key].to) || ''"
              @update:model-value="v => {
                    const cur = typeof columnFilters[c.key] === 'object' ? columnFilters[c.key] : {};
                    columnFilters[c.key] = { from: cur.from || '', to: v };
                    onFilterInput();
                  }"
              input-class="sc-input py-1 text-xs flex-1" aria-label="Đến ngày" />
              </div>
            </template>
            <!-- Cột check (boolean): dropdown 3 trạng thái -->
            <template v-else-if="c.type === 'check'">
              <select
                :value="columnFilters[c.key] ?? ''"
                @change="e => { columnFilters[c.key] = e.target.value; onFilterInput() }"
                class="sc-input py-1 text-sm">
                <option value="">— Tất cả —</option>
                <option value="1">Có</option>
                <option value="0">Không</option>
              </select>
            </template>
            <!-- Còn lại: text contains -->
            <template v-else>
              <input v-model="columnFilters[c.key]" @input="onFilterInput"
                class="sc-input py-1 text-sm" :placeholder="`Lọc ${c.label.toLowerCase()}...`" />
            </template>
          </div>
        </template>
      </div>
    </div>

    <div v-if="presetFilters.length" class="mb-2 inline-flex items-center gap-2 text-sm bg-sc-royal/10 text-sc-royal rounded-full px-3 py-1">
      <Icon name="filter" :size="13" /> Đang lọc: {{ route.query.fl || 'theo thẻ Tổng quan' }}
      <button type="button" class="hover:underline" @click="clearPreset">Bỏ lọc</button>
    </div>
    <DataTable :rows="rows" :columns="columns" :loading="loading" :link-for="linkFor"
      empty="Chưa có bản ghi nào"
      :sortKey="sortKey" :sortDir="sortDir"
      @rowClick="openRow" @sort="onSort" />

    <div class="mt-1">
      <Pagination :total="total" :page="page" :pageSize="pageSize"
        :pageSizes="PAGE_SIZES" :loading="loading"
        @update:page="onPageChange" @update:pageSize="onPageSizeChange" />
    </div>
  </div>
</template>
