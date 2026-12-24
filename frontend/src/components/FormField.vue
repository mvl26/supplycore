<script setup>
import { ref, watch, computed } from 'vue'
import LinkAutocomplete from './LinkAutocomplete.vue'
import Icon from './Icon.vue'
import DateInput from './DateInput.vue'
import PeekLink from './PeekLink.vue'  // UX-LINKPEEK
import { canPeek, linkLabel } from '../linkPeek'
import NumberInput from './NumberInput.vue'
import { call, friendlyError } from '../api'
import { QUICK_CREATE } from '../schemas'
import { statusLabel } from '../modules'
import { useAccessStore } from '../stores/access'
import { fmtNumber, userFullName } from '../utils'
import { useToastStore } from '../stores/toast'
const toast = useToastStore()

// CR-03: bật "+ Tạo mới" cho mọi Link field có linkTo nằm trong registry
// quick-create (hoặc field tự khai báo canCreateNew).
// UX-Q05: chỉ người có quyền tạo danh mục đó mới thấy dòng "+ Tạo … mới"
const access = useAccessStore()
const canQuickCreate = (f) => !f.noCreate && (!!f.canCreateNew || !!QUICK_CREATE[f.linkTo]) 
  && (!access.doctypes?.[f.linkTo] || access.canDoctype(f.linkTo, 'create'))  // doctype không theo dõi quyền: máy chủ tự chặn

const props = defineProps({
  modelValue: [String, Number, Boolean, Date],
  field:      { type: Object, required: true },  // { name, label, type, required, options, linkTo, hint, readonly, scope }
  size:       { type: String, default: 'normal' },
  showLabel:  { type: Boolean, default: true },
  readonly:   { type: Boolean, default: false },
  context:    { type: Object, default: () => ({}) },  // row trong child table hoặc doc trong form
  parentDoc:  { type: Object, default: () => ({}) },  // doc cha (header) — để scope theo field ở header (vd kho nguồn)
})
const emit = defineEmits(['update:modelValue', 'selected', 'createNew'])

// T14: cảnh báo (mềm) khi field Date có cờ warnPastDate và giá trị < hôm nay
const isPastDateWarn = computed(() => {
  if (!props.field.warnPastDate || props.field.type !== 'Date' || !props.modelValue) return false
  const v = new Date(String(props.modelValue) + 'T00:00:00')
  if (isNaN(v)) return false
  const t = new Date(); t.setHours(0, 0, 0, 0)
  return v < t
})

// === Scope resolver: filter dropdown theo item của row/doc ===
// field.scope = { itemField: 'item' } → SC Batch: [['item','=',ctx.item]]; SC UOM: [['name','in',[uoms...]]]
const extraFilters = ref([])
// field.filters: { fieldname: value } — lọc cố định cho ô Link (vd chỉ kho dùng được, NCC đã duyệt)
// UX-V52-01: giá trị dạng [toán tử, giá trị] (vd ['>', 0]) giữ nguyên toán tử
const staticFilters = computed(() => Object.entries(props.field.filters || {}).map(([k, v]) =>
  Array.isArray(v) && v.length === 2 && typeof v[0] === 'string' ? [k, v[0], v[1]] : [k, '=', v]))
async function resolveScope() {
  const scope = props.field.scope
  if (!scope) { extraFilters.value = []; return }
  // SC Item giới hạn theo KHO: chỉ hiện vật tư có tồn (>0) trong kho nguồn của phiếu.
  // warehouseFromParent=true → kho ở header (doc cha); ngược lại kho ở chính dòng (context).
  // Chưa chọn kho → không giới hạn (hiện toàn bộ); kho không có tồn → dropdown rỗng.
  if (props.field.linkTo === 'SC Item' && scope.warehouseField) {
    const src = scope.warehouseFromParent ? props.parentDoc : props.context
    const wh = src?.[scope.warehouseField]
    if (!wh) { extraFilters.value = []; return }
    try {
      const items = await call('supplycore.api.frontend.items_in_warehouse', { warehouse: wh })
      extraFilters.value = [['name', 'in', (items && items.length) ? items : ['__none__']]]
    } catch (e) { extraFilters.value = [] }
    return
  }
  // UX-V14-09: SC Item theo hợp đồng ở đầu phiếu (đơn mua theo hợp đồng) — chỉ vật tư của hợp đồng
  if (props.field.linkTo === 'SC Item' && scope.contractField) {
    const fc = props.parentDoc?.[scope.contractField]
    if (!fc) { extraFilters.value = []; return }
    try {
      const items = await call('supplycore.api.frontend.contract_items', { contract: fc })
      extraFilters.value = [['name', 'in', (items && items.length) ? items : ['__none__']]]
    } catch (e) { extraFilters.value = [] }
    return
  }
  // UX-V45-05: báo giá đã duyệt của NCC ở đầu phiếu
  if (scope.approvedQuotationOf) {
    const sup = props.parentDoc?.[scope.approvedQuotationOf]
    extraFilters.value = [['docstatus', '=', 1], ['status', '=', 'Đã duyệt'], ...(sup ? [['supplier', '=', sup]] : [])]
    return
  }
  // UX-V27-07: hóa đơn của NCC ở đầu phiếu, còn nợ
  if (scope.supplierFromParent) {
    const sup = props.parentDoc?.[scope.supplierFromParent]
    const base = [['outstanding_amount', '>', 0], ...(sup ? [['supplier', '=', sup]] : [])]
    // UX-V53-05: phiếu chi theo đề nghị thanh toán — chỉ gợi ý hóa đơn của đề nghị
    const req = props.parentDoc?.sc_payment_request
    if (req) {
      try {
        const r = await call('frappe.client.get', { doctype: 'SC Payment Request', name: req })
        const invs = (r?.invoices || []).map(x => x.purchase_invoice).filter(Boolean)
        if (invs.length) base.push(['name', 'in', invs])
      } catch (e) { /* không đọc được đề nghị → giữ lọc theo NCC; máy chủ vẫn chặn khi lưu */ }
    }
    // UX-R13-G3-04: dòng đề nghị thanh toán — bỏ hóa đơn đã nằm hết trên đề nghị đang mở khác
    if (scope.excludeOpenRequests && sup) {
      try {
        const busy = await call('supplycore.utils.payment_request.busy_invoices',
          { supplier: sup, exclude: props.parentDoc?.name || '' })
        if (busy && busy.length) base.push(['name', 'not in', busy])
      } catch (e) { /* máy chủ vẫn chặn khi lưu */ }
    }
    extraFilters.value = base
    return
  }
  // UX-V22-02: HĐ khung chỉ gợi ý hợp đồng có vật tư của đơn (bảng dòng ở đầu phiếu, hoặc vật tư của chính dòng)
  if (props.field.linkTo === 'Framework Contract' && (scope.itemsTable || scope.itemField)) {
    const src = scope.itemsTable ? (props.context?.[scope.itemsTable] || []).map(r => r[scope.itemKey || 'item']) : [props.context?.[scope.itemField]]
    const items = [...new Set(src.filter(Boolean))]
    extraFilters.value = items.length ? [['item', 'in', items]] : []
    return
  }
  if (!scope?.itemField) { extraFilters.value = []; return }
  const itemVal = props.context?.[scope.itemField]
  if (!itemVal) { extraFilters.value = []; return }
  if (props.field.linkTo === 'SC Batch' && scope.warehouseField) {
    // UX-V36-06: lô có tồn tại kho của dòng, đã đạt KCS, không khóa
    const wh = props.context?.[scope.warehouseField]
    if (!wh) { extraFilters.value = [['item', '=', itemVal]]; return }
    try {
      const lots = await call('supplycore.api.frontend.usable_batches', { item: itemVal, warehouse: wh })
      extraFilters.value = [['name', 'in', (lots && lots.length) ? lots : ['__none__']]]
    } catch (e) { extraFilters.value = [['item', '=', itemVal]] }
  } else if (props.field.linkTo === 'SC Batch') {
    extraFilters.value = [['item', '=', itemVal]]
  } else if (props.field.linkTo === 'SC UOM') {
    try {
      const uoms = await call('supplycore.api.frontend.item_eligible_uoms', { item: itemVal })
      extraFilters.value = (uoms && uoms.length) ? [['name', 'in', uoms]] : []
    } catch (e) { extraFilters.value = [] }
  } else if (props.field.linkTo === 'Framework Contract') {
    // Chỉ gợi ý HĐ khung (Active) thực sự có chứa vật tư của dòng này.
    // Item không thuộc HĐ khung nào → dropdown rỗng (sentinel không khớp).
    try {
      const fcs = await call('supplycore.api.frontend.framework_contracts_for_item', { item: itemVal })
      extraFilters.value = [['name', 'in', (fcs && fcs.length) ? fcs : ['__no_fc__']]]
    } catch (e) { extraFilters.value = [] }
  } else {
    extraFilters.value = []
  }
}
watch(() => {
  const s = props.field.scope
  return [
    s,
    s?.itemField ? props.context?.[s.itemField] : null,
    s?.warehouseField
      ? (s.warehouseFromParent ? props.parentDoc?.[s.warehouseField] : props.context?.[s.warehouseField])
      : null,
    s?.contractField ? props.parentDoc?.[s.contractField] : null,
    s?.itemsTable ? (props.context?.[s.itemsTable] || []).map(r => r[s.itemKey || 'item']).join('|') : null,
    s?.supplierFromParent ? props.parentDoc?.[s.supplierFromParent] : null,
    s?.approvedQuotationOf ? props.parentDoc?.[s.approvedQuotationOf] : null,
  ]
}, resolveScope, { immediate: true })

function update(v) {
  if (isReadonly()) return
  if (props.field.type === 'Int' || props.field.type === 'Float' || props.field.type === 'Currency' || props.field.type === 'Percent') {
    emit('update:modelValue', v === '' || v == null ? null : Number(v))
  } else if (props.field.type === 'Check') {
    emit('update:modelValue', v ? 1 : 0)
  } else {
    emit('update:modelValue', v)
  }
}

// field.readonly có thể là hàm (dòng) → chỉ đọc theo điều kiện, vd đơn giá khóa khi dòng lấy theo hợp đồng (F17-AC03)
const isReadonly = () => props.readonly ||
  (typeof props.field.readonly === 'function' ? !!props.field.readonly(props.context || {}, props.parentDoc || {}) : !!props.field.readonly)
const inputClass = props.size === 'sm' ? 'sc-input py-1.5 text-sm' : 'sc-input'

// Currency (VND, precision 0) → hiển thị dấu '.' ngăn hàng nghìn cho dễ đọc.
// Nhập = text + inputmode numeric; chỉ giữ chữ số, parse về số nguyên.
// UX-V43-01: nhận phần lẻ theo kiểu Việt Nam — dấu phẩy là thập phân (tối đa 2 chữ số), dấu chấm ngăn nghìn.
// Gõ phím "." khi chưa có phần lẻ được hiểu là dấu thập phân; dán "12.5" / "1.234,5" / "12.500" theo quy tắc nhập Excel.
// Đang gõ: giữ nguyên chuỗi người dùng nhập (vd "12," chưa có phần lẻ) — bảng con vẽ lại không ghi đè
const currencyTyping = ref(null)
const currencyDisplay = computed(() => {
  if (currencyTyping.value !== null) return currencyTyping.value
  const v = props.modelValue
  if (v === '' || v == null) return ''
  const n = Number(v)
  if (isNaN(n)) return ''
  // UX-R4-G2-06: ô tiền chỉ đọc (thành tiền, giá trị chênh lệch…) hiện tròn đồng; đơn giá giữ tối đa 2 số lẻ
  if (isReadonly()) return fmtNumber(/rate|price|don_gia/i.test(props.field.name || '') ? Math.round(n * 100) / 100 : Math.round(n))
  return fmtNumber(n)
})
function parseVnMoney(raw) {
  // UX-V44-01: gõ và dán cùng một quy tắc (giống nhập Excel):
  //  - có cả "." và "," → dấu đứng sau cùng là thập phân;  - chỉ "," → thập phân;
  //  - chỉ "." → "12.500", "1.234.567" (nhóm 3 chữ số) là ngăn nghìn, còn lại ("12.5") là thập phân.
  let s = String(raw).replace(/[\s₫đ]/g, '')
  const neg = s.startsWith('-')
  s = s.replace(/[^\d.,]/g, '')
  if (!s) return { n: null }
  let num
  if (s.includes('.') && s.includes(',')) {
    const dec = s.lastIndexOf('.') > s.lastIndexOf(',') ? '.' : ','
    const thou = dec === '.' ? ',' : '.'
    num = s.split(thou).join('').replace(dec, '.')
  } else if (s.includes(',')) {
    num = /^\d{1,3}(,\d{3})+$/.test(s) && (s.match(/,/g) || []).length > 1 ? s.replace(/,/g, '') : s.replace(/,/g, '.').replace(/\.(?=.*\.)/g, '')
  } else if (s.includes('.')) {
    num = /^\d{1,3}(\.\d{3})+$/.test(s) ? s.replace(/\./g, '') : s.replace(/\.(?=.*\.)/g, '')
  } else num = s
  if (num.endsWith('.')) num = num.slice(0, -1)
  const n = Number(num || 0) * (neg ? -1 : 1)
  return { n: isNaN(n) ? null : Math.round(n * 100) / 100 }
}
// Giá trị bị đổi từ nơi khác (tự điền, nạp Excel) khi đang gõ → bỏ chuỗi tạm, hiện theo giá trị mới
watch(() => props.modelValue, (v) => {
  if (currencyTyping.value !== null && parseVnMoney(currencyTyping.value).n !== (v == null ? null : Number(v))) currencyTyping.value = null
})
function onCurrencyInput(e) {
  if (isReadonly()) return
  // Đang gõ: giữ nguyên chuỗi người dùng (chỉ bỏ ký tự lạ); định dạng lại khi rời ô
  // UX-V45-03: không nhận số âm (trừ trường cho phép); quá 2 chữ số thập phân thì báo
  let raw = String(e.target.value).replace(props.field.allowNegative ? /[^\d.,\-]/g : /[^\d.,]/g, '')
  if (raw !== e.target.value) e.target.value = raw
  currencyTyping.value = raw
  const m = raw.match(/,(\d+)$/)
  if (m && m[1].length > 2 && !/^\d{1,3}(,\d{3})+$/.test(raw)) {
    if (!currencyWarned) { toast.warning('Tiền nhập tối đa 2 chữ số thập phân — phần lẻ được làm tròn.'); currencyWarned = true }
  } else currencyWarned = false
  emit('update:modelValue', parseVnMoney(raw).n)
}
let currencyWarned = false

// UX-V12-03: lời nhắc lấy từ máy chủ (vd quy tắc định dạng mã đang bật hay chưa)
const dynHint = ref('')
if (props.field.hintApi) {
  call(props.field.hintApi, props.field.hintArgs || {}).then(t => { dynHint.value = t || '' }).catch(() => {})
}

// Attach upload state
const uploading = ref(false)
const uploadErr = ref('')

function getCsrf() {
  return window.sc_csrf
    || document.querySelector('meta[name="csrf-token"]')?.content
    || ''
}

async function uploadOne(file) {
  const fd = new FormData()
  fd.append('file', file)
  // UX-V40-01: tải thẳng vào thư mục riêng tư — không bao giờ có bản công khai (kể cả khi lưu lỗi / bỏ ngang).
  // Khi lưu, Frappe gắn tệp vào chứng từ nên người đọc được chứng từ mở được tệp. field.publicFile: ảnh cần công khai.
  fd.append('is_private', props.field?.publicFile ? '0' : '1')
  fd.append('folder', 'Home/Attachments')
  const r = await fetch('/api/method/upload_file', {
    method: 'POST',
    credentials: 'include',
    headers: { 'X-Frappe-CSRF-Token': getCsrf(), Accept: 'application/json' },
    body: fd,
  })
  const d = await r.json().catch(() => ({}))
  // UX-V11-07: không hiện nguyên văn lỗi Python (vd pypdf.errors.PdfReadError) — dịch sang lời dễ hiểu
  if (!r.ok) throw new Error(friendlyError(String(d.exception || '').replace(/^[\w.]+(Error|Exception):\s*/, '') || `HTTP ${r.status}`))
  const url = d.message?.file_url
  if (!url) throw new Error('Không nhận được file_url')
  return { url, name: d.message?.file_name || file.name }
}

async function handleAttach(e) {
  if (isReadonly()) return
  const file = e.target.files?.[0]
  if (!file) return
  uploading.value = true
  uploadErr.value = ''
  try {
    const { url } = await uploadOne(file)
    emit('update:modelValue', url)
  } catch (err) {
    uploadErr.value = err.message || String(err)
  } finally {
    uploading.value = false
    if (e.target) e.target.value = ''
  }
}

function clearAttach() {
  if (isReadonly()) return
  emit('update:modelValue', null)
}

// L05: đính kèm NHIỀU tệp — lưu JSON array [{url, name}] vào 1 field Long Text.
const attachList = computed(() => {
  const v = props.modelValue
  if (!v) return []
  try {
    const a = JSON.parse(v)
    return Array.isArray(a) ? a : []
  } catch (e) {
    return typeof v === 'string' && v ? [{ url: v, name: v.split('/').pop() }] : []
  }
})
async function handleAttachMultiple(e) {
  if (isReadonly()) return
  const files = Array.from(e.target.files || [])
  if (!files.length) return
  uploading.value = true
  uploadErr.value = ''
  try {
    const cur = [...attachList.value]
    for (const f of files) cur.push(await uploadOne(f))
    emit('update:modelValue', JSON.stringify(cur))
  } catch (err) {
    uploadErr.value = err.message || String(err)
  } finally {
    uploading.value = false
    if (e.target) e.target.value = ''
  }
}
function removeAttachAt(idx) {
  if (isReadonly()) return
  const cur = attachList.value.filter((_, i) => i !== idx)
  emit('update:modelValue', cur.length ? JSON.stringify(cur) : null)
}
</script>

<template>
  <div :class="field.type === 'Check' ? '' : 'flex flex-col'">
    <label v-if="showLabel && field.type !== 'Check'"
      class="text-xs font-medium text-sc-text-muted mb-1">
      {{ field.label }}
      <span v-if="field.required" class="text-sc-danger">*</span>
    </label>

    <!-- UX-V52-12: người dùng chỉ đọc → họ tên (email ở chú thích) -->
    <div v-if="field.type === 'Link' && field.linkTo === 'User' && isReadonly() && modelValue"
      class="sc-input bg-sc-bg" :title="modelValue">{{ userFullName(modelValue) }}</div>
    <!-- UX-LINKPEEK: ô Link chỉ đọc → link bấm được (panel xem nhanh bên phải; Ctrl+bấm mở tab mới) -->
    <div v-else-if="field.type === 'Link' && isReadonly() && modelValue && canPeek(field.linkTo, String(modelValue))"
      :class="[inputClass, 'bg-gray-50 sc-peek-field flex items-center break-all']">
      <PeekLink :doctype="field.linkTo" :name="String(modelValue)" :label="linkLabel(field.linkTo, modelValue)" /></div>
    <!-- Link → autocomplete -->
    <LinkAutocomplete v-else-if="field.type === 'Link'"
      :model-value="modelValue" :link-to="field.linkTo" :required="field.required" :placeholder="field.placeholder"
      :size="size" :allow-create="canQuickCreate(field)" :readonly="isReadonly()"
      :extra-filters="[...staticFilters, ...extraFilters]"
      @update:model-value="update" @selected="(r) => emit('selected', r)"
      @create-new="(payload) => emit('createNew', { field, ...(payload || {}) })" />

    <!-- Table MultiSelect → chip + ô chọn -->
    <div v-else-if="field.type === 'MultiLink'">
      <div class="flex flex-wrap gap-1.5 mb-1.5">
        <span v-for="(r, i) in (modelValue || [])" :key="i" class="sc-pill b">
          <PeekLink v-if="isReadonly()" :doctype="field.linkTo" :name="r[field.childField]" :label="linkLabel(field.linkTo, r[field.childField])" />
          <template v-else>{{ r[field.childField] }}</template>
          <button v-if="!isReadonly()" type="button" :aria-label="`Bỏ ${r[field.childField]}`"
            @click="update((modelValue || []).filter((_, j) => j !== i))">×</button>
        </span>
        <span v-if="!(modelValue || []).length" class="text-xs text-sc-text-muted py-1">{{ field.emptyText || 'Chưa chọn' }}</span>
      </div>
      <LinkAutocomplete v-if="!isReadonly()" :model-value="''" :link-to="field.linkTo" :size="size"
        @update:model-value="v => v && !(modelValue || []).some(r => r[field.childField] === v)
          && update([...(modelValue || []), { [field.childField]: v }])" />
    </div>

    <!-- Select -->
    <select v-else-if="field.type === 'Select'"
      :value="modelValue ?? ''" :required="field.required" :disabled="isReadonly()"
      @change="e => update(e.target.value)" :class="[inputClass, isReadonly() && 'opacity-70 cursor-not-allowed']">
      <option value="">— Chọn —</option>
      <!-- UX-V12-05: bỏ phương án rỗng trùng với "— Chọn —"; UX-V77-02: field.optionsFilter(value, doc) lọc theo dữ liệu phiếu -->
      <option v-for="o in (field.options || []).filter(x => (x?.value ?? x) !== '' && (!field.optionsFilter || field.optionsFilter(x?.value ?? x, context, parentDoc)))" :key="o.value ?? o" :value="o.value ?? o">
        {{ (o?.label != null && o.label !== (o.value ?? o)) ? o.label : statusLabel(o?.value ?? o, field.name) }}<!-- UX-R4-G2-07 / UX-R5-G2-06: nhãn máy chủ chưa dịch (Adhoc, Generated) → bảng nhãn tiếng Việt -->
      </option>
    </select>

    <!-- UX-V73-06: ô có hàm format (vd "Dispensing Request X" → "Cấp phát theo yêu cầu X") hiện nhãn khi chỉ đọc -->
    <div v-else-if="typeof field.format === 'function' && isReadonly()"
      :class="[inputClass, 'bg-gray-50 min-h-[2.4rem] h-auto']">{{ field.format(modelValue) || '—' }}</div>
    <!-- Text areas -->
    <!-- UX-V66-05: ô văn bản chỉ đọc hiện đủ nội dung (không cắt, không góc kéo giãn) -->
    <div v-else-if="(field.type === 'Small Text' || field.type === 'Long Text' || field.type === 'Text') && isReadonly()"
      :class="[inputClass, 'bg-gray-50 whitespace-pre-wrap break-words min-h-[2.4rem] h-auto']">{{ modelValue || '—' }}</div>
    <textarea v-else-if="field.type === 'Small Text' || field.type === 'Long Text' || field.type === 'Text'"
      :value="modelValue ?? ''" :required="field.required" :readonly="isReadonly()"
      :rows="field.type === 'Long Text' ? 5 : 3"
      @input="e => update(e.target.value)" :class="[inputClass, isReadonly() && 'bg-gray-50']" />

    <!-- Check -->
    <label v-else-if="field.type === 'Check'" class="flex items-center gap-2 cursor-pointer py-1.5">
      <input type="checkbox" :checked="!!modelValue" :disabled="isReadonly()"
        @change="e => update(e.target.checked)"
        class="w-4 h-4 text-sc-royal rounded" />
      <span class="text-sm">{{ field.label }}{{ field.required ? ' *' : '' }}</span>
    </label>

    <!-- Date / Datetime: luôn dd/mm/yyyy (U-05) -->
    <DateInput v-else-if="field.type === 'Date' || field.type === 'Datetime'" :with-time="field.type === 'Datetime'"
      :model-value="modelValue ?? ''" :required="field.required" :readonly="isReadonly()" :input-class="inputClass"
      @update:model-value="v => update(v)" />

    <!-- Time -->
    <input v-else-if="field.type === 'Time'" type="time"
      :value="modelValue ?? ''" :required="field.required" step="1" :readonly="isReadonly()"
      @input="e => update(e.target.value)" :class="[inputClass, isReadonly() && 'bg-gray-50']" />

    <!-- Currency (VND) → text + phân tách hàng nghìn '.' cho dễ đọc -->
    <input v-else-if="field.type === 'Currency'" type="text" inputmode="decimal"
      :value="currencyDisplay" :required="field.required" :readonly="isReadonly()"
      placeholder="0"
      @input="onCurrencyInput" @blur="currencyTyping = null" :class="[inputClass, 'text-right font-mono', isReadonly() && 'bg-gray-50']" />

    <!-- Number-like: "." ngăn nghìn, không ".0" (U-05); Year/Năm hiện thô -->
    <input v-else-if="field.type === 'Int' && /year|năm/i.test(field.name + ' ' + (field.label || ''))" type="text" inputmode="numeric"
      :value="modelValue ?? ''" :required="field.required" :readonly="isReadonly()"
      @input="e => update(e.target.value.replace(/\D/g, ''))" :class="[inputClass, isReadonly() && 'bg-gray-50']" />
    <NumberInput v-else-if="['Int','Float','Percent'].includes(field.type)" :integer="field.type === 'Int'"
      :model-value="modelValue" :required="field.required" :readonly="isReadonly()" :input-class="inputClass"
      @update:model-value="v => update(v)" />

    <!-- Attach: file upload via /api/method/upload_file -->
    <div v-else-if="field.type === 'Attach'" class="flex items-center gap-2 flex-wrap">
      <template v-if="modelValue">
        <a :href="modelValue" target="_blank" rel="noopener"
          class="text-sc-royal underline text-sm truncate max-w-[260px] inline-flex items-center gap-1"
          :title="modelValue"><Icon name="paperclip" :size="14" /> {{ modelValue.split('/').pop() }}</a>
        <button v-if="!isReadonly()" type="button" @click="clearAttach"
          class="text-xs text-sc-danger hover:underline">Gỡ tệp</button>
      </template>
      <template v-else>
        <label v-if="!isReadonly()"
          :class="['sc-btn-secondary cursor-pointer inline-flex items-center gap-1',
                   size === 'sm' ? 'text-xs py-1 px-2' : 'text-sm']">
          <Icon :name="uploading ? 'clock' : 'paperclip'" :size="14" />
          {{ uploading ? 'Đang tải...' : 'Chọn tệp' }}
          <input type="file" class="hidden"
            :accept="field.accept || (field.type === 'Attach Image' ? 'image/*' : '.pdf,.doc,.docx,.png,.jpg,.jpeg')"
            :disabled="uploading" @change="handleAttach" />
        </label>
        <span v-else class="text-sm text-sc-text-muted italic">— chưa đính kèm —</span>
      </template>
      <span v-if="uploadErr" class="text-xs text-sc-danger">{{ uploadErr }}</span>
    </div>

    <!-- AttachMultiple: 1 hoặc nhiều tệp (L05) -->
    <div v-else-if="field.type === 'AttachMultiple'" class="space-y-1">
      <div v-for="(a, i) in attachList" :key="i" class="flex items-center gap-2">
        <a :href="a.url" target="_blank" rel="noopener"
          class="text-sc-royal underline text-sm truncate max-w-[280px] inline-flex items-center gap-1"
          :title="a.name"><Icon name="paperclip" :size="14" /> {{ a.name }}</a>
        <button v-if="!isReadonly()" type="button" @click="removeAttachAt(i)"
          class="text-xs text-sc-danger hover:underline">Gỡ</button>
      </div>
      <label v-if="!isReadonly()"
        :class="['sc-btn-secondary cursor-pointer inline-flex items-center gap-1',
                 size === 'sm' ? 'text-xs py-1 px-2' : 'text-sm']">
        <Icon :name="uploading ? 'clock' : 'paperclip'" :size="14" />
        {{ uploading ? 'Đang tải...' : (attachList.length ? 'Thêm tệp' : 'Chọn tệp (1 hoặc nhiều)') }}
        <input type="file" multiple class="hidden"
          :accept="field.accept || '.pdf,.doc,.docx,.png,.jpg,.jpeg'"
          :disabled="uploading" @change="handleAttachMultiple" />
      </label>
      <span v-else-if="!attachList.length" class="text-sm text-sc-text-muted italic">— chưa đính kèm —</span>
      <span v-if="uploadErr" class="text-xs text-sc-danger block">{{ uploadErr }}</span>
    </div>

    <!-- Default: text/data -->
    <input v-else type="text"
      :value="(isReadonly() && (/(^|_)status$/.test(field.name) || ['alert_type', 'reference_doctype', 'action_doctype', 'approval_level', 'approval_required_by'].includes(field.name)) && modelValue) ? statusLabel(modelValue, field.name) : (modelValue ?? '')"
      :required="field.required" :readonly="isReadonly()"
      @input="e => update(e.target.value)" :class="[inputClass, isReadonly() && 'bg-gray-50']" />

    <!-- UX-V31-08: hintWhenEmpty — gợi ý chỉ khi ô còn trống -->
    <div v-if="(dynHint || field.hint) && !(field.hintWhenEmpty && modelValue)" class="text-xs text-sc-text-muted mt-1">{{ dynHint || field.hint }}</div>
    <div v-if="isPastDateWarn" class="text-xs text-sc-warning mt-1">⚠ Ngày đã ở quá khứ (trước hôm nay)</div>
  </div>
</template>
