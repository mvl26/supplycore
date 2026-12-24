<script setup>
import { ref, computed, watch, nextTick, onBeforeUnmount, onMounted } from 'vue'
import { getList, call } from '../api'
import { doctypeLabel } from '../i18n'
import { fmtDate, fmtVND, LINK_NAME_FIELD } from '../utils'
// "+ Tạo kho mới", "+ Tạo báo giá NCC mới" — hạ chữ đầu, giữ nguyên từ viết tắt
const newLabel = (dt) => doctypeLabel(dt).replace(/^(\S)(\S*)/, (m, a, b) => (b && b === b.toLowerCase() ? a.toLowerCase() : a) + b)

const props = defineProps({
  modelValue: String,
  linkTo:     { type: String, required: true },
  placeholder: String,
  required:   Boolean,
  readonly:   Boolean,
  size:       { type: String, default: 'normal' }, // normal/sm
  allowCreate: Boolean,                            // hiển thị "+ Tạo mới"
  extraFilters: { type: Array, default: () => [] }, // [[field, op, value], ...] AND với search
})
const emit = defineEmits(['update:modelValue', 'selected', 'createNew'])

// L03/T05: ưu tiên hiển thị TÊN (mã làm phụ). Map field tên theo doctype.
const nameFieldOf = (dt) => LINK_NAME_FIELD[dt] || null
// Nhãn hiển thị "Tên (mã)" — nếu không có tên thì chỉ mã.
function fmtLabel(row) {
  if (!row) return ''
  const nf = nameFieldOf(props.linkTo)
  const nm = nf ? row[nf] : null
  return (nm && nm !== row.name) ? `${nm} (${row.name})` : row.name
}

// Re-fetch khi extraFilters đổi (vd: row.item thay đổi → filter dropdown đổi theo)
watch(() => JSON.stringify(props.extraFilters), () => {
  results.value = []
  if (open.value) doSearch(search.value)
})

const open = ref(false)
const search = ref('')            // nội dung ô input (hiển thị nhãn hoặc text đang gõ)
const displayLabel = ref('')      // nhãn "Tên (mã)" ứng với modelValue hiện tại
const typing = ref(false)         // user đang gõ để tìm (không phải hiển thị nhãn)
const results = ref([])
// UX-V19-03: bản ghi khớp tên nhưng bị bộ lọc loại (vd NCC đang "Đề nghị") — báo thay vì mời tạo trùng
const hidden = ref([])
const denied = ref(false)  // UX-V22-01: máy chủ từ chối đọc danh mục
const loading = ref(false)
const inputEl = ref(null)
const dropdownStyle = ref({})

// Resolve nhãn cho 1 mã (khi load doc hoặc modelValue đổi từ ngoài).
async function resolveLabel(code) {
  if (!code) { displayLabel.value = ''; if (!typing.value) search.value = ''; return }
  const nf = nameFieldOf(props.linkTo)
  if (!nf) { displayLabel.value = code; if (!typing.value) search.value = code; return }
  try {
    const rows = await getList(props.linkTo, {
      fields: ['name', nf], filters: [['name', '=', code]], limit: 1,
    })
    displayLabel.value = rows && rows.length ? fmtLabel(rows[0]) : code
  } catch (e) {
    displayLabel.value = code
  }
  if (!typing.value) search.value = displayLabel.value
}

watch(() => props.modelValue, (v) => {
  if (typing.value) return
  if (!v) { displayLabel.value = ''; search.value = ''; return }
  // Nếu nhãn hiện tại đã ứng với mã này (kết thúc bằng "(mã)") thì khỏi fetch lại
  if (displayLabel.value && (displayLabel.value === v || displayLabel.value.endsWith(`(${v})`))) {
    search.value = displayLabel.value
    return
  }
  resolveLabel(v)
})
onMounted(() => { if (props.modelValue) resolveLabel(props.modelValue) })

async function positionDropdown() {
  await nextTick()
  if (!inputEl.value) return
  const r = inputEl.value.getBoundingClientRect()
  const vh = window.innerHeight
  const spaceBelow = vh - r.bottom
  const above = spaceBelow < 240 && r.top > 240
  dropdownStyle.value = {
    position: 'fixed',
    top: above ? 'auto' : `${r.bottom + 4}px`,
    bottom: above ? `${vh - r.top + 4}px` : 'auto',
    left: `${r.left}px`,
    minWidth: `${Math.max(r.width, 320)}px`,
    maxWidth: '480px',
    zIndex: 1000,
  }
}
function onScroll() { if (open.value) positionDropdown() }
window.addEventListener('scroll', onScroll, true)
window.addEventListener('resize', onScroll)
onBeforeUnmount(() => {
  window.removeEventListener('scroll', onScroll, true)
  window.removeEventListener('resize', onScroll)
})

let _seq = 0
async function doSearch(q) {
  const my = ++_seq   // chống race: chỉ áp dụng kết quả của lần tìm MỚI nhất
  loading.value = true
  try {
    // L11: HĐ khung tìm theo mã/số HĐ, mã/tên NCC, mã/tên vật tư (child) — endpoint riêng
    if (props.linkTo === 'Framework Contract') {
      const rows = await call('supplycore.api.frontend.search_framework_contract', { q: q || '', limit: 20,
        filters: (props.extraFilters || []).filter(f => Array.isArray(f) && f.length >= 3) })
      if (my !== _seq) return
      results.value = rows || []
      return
    }
    const nf = nameFieldOf(props.linkTo)
    // L11/T05: tìm theo mã (name) HOẶC theo tên hiển thị (item_name/supplier_name…)
    const or_filters = q
      ? (nf ? [['name', 'like', `%${q}%`], [nf, 'like', `%${q}%`]] : [['name', 'like', `%${q}%`]])
      : []
    // UX-R13-G3-04: hóa đơn mua — tìm cả theo số HĐ NCC
    if (q && props.linkTo === 'SC Purchase Invoice') or_filters.push(['supplier_invoice_no', 'like', `%${q}%`])
    const fields = props.linkTo === 'SC Item' ? ['name', 'item_name', 'registration_status', 'sc_control_list']
                  : props.linkTo === 'SC Supplier' ? ['name', 'supplier_name']
                  : props.linkTo === 'SC Patient' ? ['name']
                  : props.linkTo === 'User' ? ['name', 'full_name']
                  : props.linkTo === 'SC Batch' ? ['name', 'item', 'expiry_date']
                  : props.linkTo === 'Framework Contract' ? ['name', 'contract_number', 'supplier_name']
                  : props.linkTo === 'SC Warehouse' ? ['name', 'warehouse_name', 'sc_is_usable', 'sc_parent_store']
                  : props.linkTo === 'SC Department' ? ['name', 'department_name']
                  : props.linkTo === 'SC Purchase Invoice' ? ['name', 'supplier_invoice_no', 'outstanding_amount', 'due_date']  // UX-R13-G3-04
                  : nf ? ['name', nf] : ['name']
    // U-06: kho dùng được trước, kho tạm sau; xếp theo tên để kho tạm đứng cạnh kho cha
    const order = props.linkTo === 'SC Batch' ? 'expiry_date asc'
      : props.linkTo === 'SC Warehouse' ? 'sc_is_usable desc, name asc' : 'modified desc'
    const args = { fields, order_by: order, limit: props.linkTo === 'SC Warehouse' ? 60 : 20 }
    // extraFilters luôn AND; search dùng or_filters
    const extra = (props.extraFilters || []).filter(f => Array.isArray(f) && f.length >= 3)
    if (extra.length) args.filters = extra
    if (or_filters.length) args.or_filters = or_filters
    const rows = await getList(props.linkTo, args)
    if (my !== _seq) return        // đã có lần tìm mới hơn → bỏ kết quả cũ
    denied.value = false
    results.value = rankExact(rows, q)
    hidden.value = []
    if (!rows.length && q && extra.length && props.linkTo === 'SC Supplier') {
      const h = await getList(props.linkTo, { fields: ['name', 'supplier_name', 'sc_supplier_status', 'disabled'], or_filters, limit: 3 })
      if (my === _seq) hidden.value = h || []
    }
  } catch (e) {
    if (my === _seq) {
      results.value = []
      denied.value = /403|PermissionError|quyền|not permitted|does not have/i.test(String(e?.message || '') + (e?.status || ''))
    }
  } finally {
    if (my === _seq) loading.value = false
  }
}

// UX-Q05: kết quả khớp đúng mã / tên lên đầu; có khớp đúng thì không mời tạo mới (tránh tạo trùng danh mục)
const norm = (s) => String(s || '').trim().toLowerCase()
function isExact(r, q) {
  const nf = nameFieldOf(props.linkTo)
  return !!q && (norm(r.name) === norm(q) || (nf && norm(r[nf]) === norm(q)))
}
// UX-V30-07: khớp đúng trước, rồi khớp NGUYÊN TỪ ("Nhi" → "Khoa Nhi" trước "Khoa Truyền nhiễm"), rồi khớp một phần
const _nd = (x) => String(x || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd')
function wordScore(r, q) {
  if (isExact(r, q)) return 0
  const w = _nd(q).trim()
  const texts = [r.name, primaryText(r)].map(_nd)
  if (texts.some(t => t.split(/[^a-z0-9]+/).includes(w))) return 1
  if (texts.some(t => t.split(/[^a-z0-9]+/).some(x => x.startsWith(w)))) return 2
  return 3
}
function rankExact(rows, q) {
  if (!q || !rows?.length) return rows || []
  return rows.map((r, i) => [wordScore(r, q), i, r]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(x => x[2])
}
const hasExact = computed(() => results.value.some(r => isExact(r, search.value)))

// UX-V8-01: chọn bằng bàn phím — mũi tên lên/xuống, Enter chọn, Esc đóng
const active = ref(-1)
watch(results, () => { active.value = results.value.length ? 0 : -1 })
function scrollActive() {
  nextTick(() => document.querySelector('[data-sc-link-active="1"]')?.scrollIntoView({ block: 'nearest' }))
}
function onKeydown(e) {
  if (props.readonly) return
  const n = results.value.length
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    if (!open.value) { open.value = true; positionDropdown(); if (!n) doSearch(search.value && typing.value ? search.value : '') }
    if (!n) return
    active.value = e.key === 'ArrowDown' ? (active.value + 1) % n : (active.value - 1 + n) % n
    scrollActive()
  } else if (e.key === 'Enter') {
    if (!open.value) return
    e.preventDefault()   // không submit form
    if (loading.value) return
    const r = results.value[active.value]
    if (r) pick(r)
  } else if (e.key === 'Escape') {
    if (open.value) { e.preventDefault(); e.stopPropagation(); open.value = false }
  } else if (e.key === 'Tab' && open.value && typing.value && search.value && results.value[active.value] && !loading.value) {
    pick(results.value[active.value])   // gõ rồi Tab sang ô sau: lấy dòng đang chọn thay vì bỏ trống
  }
}

let _t = null
function onInput(e) {
  const v = e.target.value
  typing.value = true
  search.value = v
  clearTimeout(_t)
  _t = setTimeout(() => doSearch(v), 200)
  open.value = true
  positionDropdown()
}

function onFocus() {
  open.value = true
  positionDropdown()
  // chọn hết để gõ là thay nhãn — vẫn giữ nhãn nếu không gõ
  nextTick(() => { try { inputEl.value && inputEl.value.select() } catch (e) {} })
  if (!results.value.length) doSearch('')
}

const unpicked = ref('')  // UX-V57-09: chữ đã gõ nhưng không chọn được mục nào
function onBlur() {
  // delayed so click can register first
  setTimeout(() => {
    const typed = typing.value ? String(search.value || '').trim() : ''
    open.value = false
    typing.value = false
    unpicked.value = typed && typed !== (displayLabel.value || props.modelValue || '') ? typed : ''
    // khôi phục nhãn nếu user gõ dở mà không chọn
    search.value = displayLabel.value || (props.modelValue || '')
  }, 150)
}

function pick(row) {
  typing.value = false
  unpicked.value = ''
  displayLabel.value = fmtLabel(row)
  search.value = displayLabel.value
  emit('update:modelValue', row.name)
  emit('selected', row)
  open.value = false
}

const subLabel = (r) => {
  // Framework Contract: số HĐ làm chính → phụ hiện NCC
  if (props.linkTo === 'Framework Contract') {
    return r.supplier_name || ''
  }
  // UX-R13-G3-04: hóa đơn mua — số HĐ NCC · còn nợ · hạn
  if (props.linkTo === 'SC Purchase Invoice') {
    const parts = []
    if (r.supplier_invoice_no) parts.push(`HĐ ${r.supplier_invoice_no}`)
    if (r.outstanding_amount != null) parts.push(`Còn nợ ${fmtVND(r.outstanding_amount)}`)
    if (r.due_date) parts.push(`Hạn ${fmtDate(r.due_date)}`)
    return parts.join(' · ')
  }
  // SC Batch: hiện item + HSD
  if (props.linkTo === 'SC Batch' && (r.item || r.expiry_date)) {
    const parts = []
    if (r.item) parts.push(r.item)
    if (r.expiry_date) parts.push(`Hạn dùng: ${fmtDate(r.expiry_date)}`)
    return parts.join(' · ')
  }
  return ''
}
// Tên hiển thị chính trong dropdown (ưu tiên tên)
const primaryText = (r) => {
  const nf = nameFieldOf(props.linkTo)
  const nm = nf ? r[nf] : null
  return nm || r.name
}
const hasName = (r) => {
  const nf = nameFieldOf(props.linkTo)
  return !!(nf && r[nf] && r[nf] !== r.name)
}
</script>

<template>
  <div class="relative">
    <input ref="inputEl" :value="search" :placeholder="placeholder || `— Chọn ${doctypeLabel(linkTo)} —`"
      :readonly="readonly" :required="required"
      @input="onInput" @focus="onFocus" @blur="onBlur" @keydown="onKeydown"
      role="combobox" :aria-expanded="open" aria-autocomplete="list"
      class="sc-input pr-8"
      :class="size === 'sm' ? 'py-1.5 text-sm' : ''" />
    <span class="absolute right-2 top-1/2 -translate-y-1/2 text-sc-text-muted text-xs pointer-events-none">▾</span>
    <div v-if="unpicked" class="text-[11px] text-amber-700 mt-0.5" role="status">
      Không có {{ doctypeLabel(linkTo) }} "{{ unpicked }}" phù hợp — ô chưa được chọn</div>

    <Teleport to="body">
      <div v-if="open && !readonly" :style="dropdownStyle"
        class="bg-white border border-sc-border rounded-md shadow-lg max-h-72 overflow-y-auto">
        <div v-if="loading" class="px-3 py-2 text-sm text-sc-text-muted">Đang tìm...</div>
        <template v-else-if="results.length === 0">
          <div v-if="denied" class="px-3 py-2 text-sm text-amber-800 bg-amber-50">
            Tài khoản chưa được đọc danh mục {{ newLabel(linkTo) }} — báo quản trị hệ thống cấp quyền.
          </div>
          <div v-else class="px-3 py-2 text-sm text-sc-text-muted">
            Không có kết quả{{ typing && search ? ` cho "${search}"` : '' }}
          </div>
          <div v-for="h in hidden" :key="h.name" class="px-3 py-2 text-xs text-amber-800 bg-amber-50 border-t border-sc-border">
            Đã có {{ h.supplier_name || h.name }} ({{ h.name }}) — {{ h.disabled ? 'đang ngừng' : `trạng thái "${h.sc_supplier_status || 'chưa duyệt'}"` }}, chưa chọn được. Hoàn tất thẩm định NCC trước.
          </div>
          <!-- UX-004: gợi ý "Tạo mới" inline khi không tìm thấy + user đã gõ search -->
          <button v-if="typing && search && !allowCreate && !hidden.length && !denied" type="button"
            @mousedown.prevent="emit('createNew', { search }); open = false"
            class="w-full text-left px-3 py-2 text-sm font-medium text-sc-royal hover:bg-sc-bg border-t border-sc-border bg-blue-50">
            + Tạo {{ newLabel(linkTo) }} mới "{{ search }}"
          </button>
        </template>
        <button v-else v-for="(r, i) in results" :key="r.name" type="button" tabindex="-1"
          @mousedown.prevent="pick(r)" @mousemove="active = i" :data-sc-link-active="i === active ? '1' : undefined"
          :aria-selected="i === active" role="option"
          class="w-full text-left px-3 py-2 text-sm hover:bg-sc-bg border-b border-sc-border last:border-0"
          :class="i === active ? 'bg-sc-bg' : ''">
          <div class="font-medium text-sc-text">{{ primaryText(r) }}
            <!-- UX-V12-05: vật tư có số lưu hành bị thu hồi / đình chỉ — báo ngay trong danh sách chọn -->
            <span v-if="r.registration_status && r.registration_status !== 'Còn hiệu lực'" class="sc-badge sc-badge-critical ml-1 text-[10px]">{{ r.registration_status }}</span>
            <span v-if="r.sc_control_list === 'Cấm'" class="sc-badge sc-badge-critical ml-1 text-[10px]" title="Hóa chất thuộc danh mục cấm — không đặt mua">Hóa chất cấm</span>
            <span v-else-if="r.sc_control_list === 'Kiểm soát đặc biệt'" class="sc-badge sc-badge-warning ml-1 text-[10px]">Kiểm soát đặc biệt</span></div>
          <div v-if="hasName(r)" class="text-xs text-sc-text-muted font-mono">{{ r.name }}</div>
          <div v-if="subLabel(r)" class="text-xs text-sc-text-muted truncate">{{ subLabel(r) }}</div>
        </button>
        <!-- UX-Q05: "Tạo mới" xuống cuối, ẩn khi đã có kết quả khớp đúng -->
        <button v-if="allowCreate && !loading && !hasExact && !hidden.length && !denied" type="button"
          @mousedown.prevent="emit('createNew', { search }); open = false"
          class="w-full text-left px-3 py-2 text-sm font-semibold text-sc-royal hover:bg-sc-bg border-t border-sc-border bg-blue-50">
          + Tạo {{ newLabel(linkTo) }} mới{{ typing && search ? ` "${search}"` : '' }}
        </button>
      </div>
    </Teleport>
  </div>
</template>
