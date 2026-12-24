<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { schemaFor, ensureSchema, evalDepends } from '../autoSchema'
import FormField from './FormField.vue'
import ChildTable from './ChildTable.vue'
import { today } from '../utils'
import { ensureLinkMeta, linkTarget } from '../linkPeek'  // UX-LINKPEEK
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import { useAccessStore } from '../stores/access'
import { bhytOn, stripBhytSchema } from '../features'

const props = defineProps({
  modelValue: { type: Object, required: true },
  doctype:    { type: String, required: true },
  readonly:   { type: Boolean, default: false },
  editableOnly: { type: Array, default: null },  // UX-V34-01: chỉ các trường này sửa được
})
const emit = defineEmits(['update:modelValue', 'submit', 'createNew'])

const access = useAccessStore()
// F01-BR05: bệnh viện không BHYT → bỏ trường BHYT
watch(() => props.doctype, ensureSchema, { immediate: true })
const schema = computed(() => bhytOn(access) ? schemaFor(props.doctype) : stripBhytSchema(schemaFor(props.doctype)))
const doc = computed({ get: () => props.modelValue, set: (v) => emit('update:modelValue', v) })
const toast = useToastStore()

// UX-005: track field nào bị lỗi để highlight border đỏ.
// touched = user đã nhấn Lưu một lần (sau đó mọi validation lỗi đều show).
const touched = ref(false)
const invalidFields = ref(new Set())

function isFieldInvalid(field) {
  if (!touched.value) return false
  if (invalidFields.value.has(field.name) && !field.required) return true
  if (!field.required) return false
  if (field.requiredWhen && !field.requiredWhen(doc.value)) return false
  const v = doc.value[field.name]
  return v == null || v === '' || (Array.isArray(v) && v.length === 0)
}

// UX-005: validate() — gọi từ ngoài (DocView.save) để check field bắt buộc
// + highlight + auto-scroll. Trả về true nếu OK, false nếu còn thiếu.
const invalidCells = ref(new Set())   // "idx:cột" của lưới dòng hàng
const empty = (v) => v == null || v === '' || (Array.isArray(v) && v.length === 0)

// UX-U02: kiểm tra một lần, liệt kê MỌI chỗ thiếu (trường header + từng ô của lưới), tô đỏ và cuộn tới chỗ đầu tiên
const tableInvalid = ref({})
const NO_CELLS = new Set()
function validate() {
  touched.value = true
  invalidFields.value = new Set()
  invalidCells.value = new Set()
  tableInvalid.value = {}
  const problems = []
  let first = null
  if (schema.value) {
    for (const sec of schema.value.sections || []) {
      if (!isVisible(sec)) continue
      for (const f of sec.fields) {
        if (!f.required || !isVisible(f) || fieldReadonly(f)) continue
        if (f.requiredWhen && !f.requiredWhen(doc.value)) continue
        if (empty(doc.value[f.name])) {
          invalidFields.value.add(f.name)
          problems.push(f.label || f.name)
          first = first || `[data-field="${f.name}"]`
        }
      }
    }
    const it = schema.value.items
    if (it) {
      const rows = doc.value[it.field] || []
      if (!rows.length && it.requiredRows) problems.push(`${it.label}: cần ít nhất 1 dòng`)
      rows.forEach((r, i) => {
        for (const c of it.columns || []) {
          if (!c.required || (c.showWhen && !c.showWhen(doc.value))) continue
          if (c.requiredWhen && !c.requiredWhen(r, doc.value)) continue  // UX-V14-09
          if (empty(r[c.name])) {
            invalidCells.value.add(`${i}:${c.name}`)
            problems.push(`Dòng ${i + 1}: ${c.label}`)
            first = first || `[data-cell="${i}:${c.name}"]`
          }
        }
      })
    }
    // UX-V11-07: bảng phụ (vd Giấy tờ NCC) cũng kiểm ô bắt buộc — nêu đúng ô, tô đỏ, cuộn tới bảng
    for (const t of (schema.value.tables || [])) {
      if (t.readonly || (t.dependsOn && !evalDepends(t.dependsOn, doc.value))) continue
      const bad = new Set()
      ;(doc.value[t.field] || []).forEach((r, i) => {
        for (const c of t.columns || []) {
          if (!c.required || c.readonly) continue
          if (empty(r[c.name])) {
            bad.add(`${i}:${c.name}`)
            problems.push(`${t.label} dòng ${i + 1}: ${c.label}`)
            first = first || `[data-table="${t.field}"]`
          }
        }
      })
      if (bad.size) tableInvalid.value[t.field] = bad
    }
  }
  if (problems.length) {
    toast.error(`Còn ${problems.length} ô bắt buộc chưa điền:`, problems)
    focusFirst(first)
    return false
  }
  return true
}

function focusFirst(sel) {
  if (!sel) return
  nextTick(() => {
    const el = document.querySelector(sel)
    if (!el) return
    el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    el.classList.add('sc-flash')
    setTimeout(() => el.classList.remove('sc-flash'), 1800)
    const input = el.querySelector('input, select, textarea')
    if (input) input.focus({ preventScroll: true })
  })
}

// Lỗi từ server: "Dòng 3: …" → tô dòng 3; nhắc tên trường → tô trường đó
function markServerError(msg) {
  const txt = String(msg || '')
  const m = txt.match(/[Dd]òng\s*#?\s*(\d+)/)
  const it = schema.value?.items
  if (m && it) {
    const idx = Number(m[1]) - 1
    const col = (it.columns || []).find(c => c.label && !c.detail && txt.toLowerCase().includes(c.label.toLowerCase()))
    invalidCells.value = new Set([`${idx}:${col ? col.name : '*'}`])
    focusFirst(col ? `[data-cell="${idx}:${col.name}"]` : `[data-row="${idx}"]`)
    return
  }
  // UX-V20-07: lỗi theo dòng ở bảng phụ (vd phiếu bù tủ trực) → đưa tới bảng đó, không nhảy về ô đầu phiếu
  if (m && schema.value?.tables?.length) {
    const t = schema.value.tables[0]
    const el = document.querySelector(`[data-table="${t.field}"]`)
    if (el) {
      el.scrollIntoView({ block: 'center', behavior: 'smooth' })
      const rows = el.querySelectorAll('tbody tr')
      const row = rows[Number(m[1]) - 1]
      const input = (row || el).querySelector('input, select, textarea')
      if (input) input.focus({ preventScroll: true })
      return
    }
  }
  for (const sec of schema.value?.sections || []) {
    for (const f of sec.fields) {
      // UX-V14-09: không tô ô chỉ đọc (vd "Giá gói" khi lỗi "vượt giá gói") — người dùng không sửa được ô đó
      if (f.label && isVisible(f) && !fieldReadonly(f) && txt.toLowerCase().includes(f.label.toLowerCase())) {
        touched.value = true
        invalidFields.value = new Set([f.name])
        focusFirst(`[data-field="${f.name}"]`)
        return
      }
    }
  }
}

function validateAndSubmit() {
  if (!validate()) return
  emit('submit')
}

defineExpose({ validate, markServerError })

// Apply defaults nếu doc.name không có (new)
watch(schema, (s) => {
  if (!s || doc.value.name) return
  const next = { ...doc.value }
  for (const sec of s.sections || []) {
    for (const f of sec.fields) {
      if (next[f.name] == null && f.default !== undefined) {
        next[f.name] = f.default === 'today' ? today() : f.default === 'nextYear' ? new Date().getFullYear() + 1 : f.default === 'myDepartment' ? ((access.scope?.departments || []).length === 1 ? access.scope.departments[0] : undefined) : f.default
      }
    }
  }
  if (Object.keys(next).length !== Object.keys(doc.value).length) {
    emit('update:modelValue', next)
  }
}, { immediate: true })

// L04: addYears cho date yyyy-mm-dd
function addYears(ymd, n) {
  if (!ymd) return ymd
  const [y, m, d] = String(ymd).split('-').map(Number)
  if (!y) return ymd
  const dt = new Date(Date.UTC(y, (m || 1) - 1, d || 1))
  dt.setUTCFullYear(dt.getUTCFullYear() + n)
  dt.setUTCDate(dt.getUTCDate() - 1)  // UX-V43-07: trọn 12 tháng — 18/12/2026 → 17/12/2027 (khớp máy chủ)
  return dt.toISOString().slice(0, 10)
}

function lastPeriod(type) {
  const now = new Date(), y = now.getFullYear(), m = now.getMonth()
  const ymd = (dt) => `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}-${String(dt.getDate()).padStart(2, '0')}`
  if (type === 'Tháng') return [ymd(new Date(y, m - 1, 1)), ymd(new Date(y, m, 0))]
  if (type === 'Quý') { const q = Math.floor(m / 3); return [ymd(new Date(y, (q - 1) * 3, 1)), ymd(new Date(y, q * 3, 0))] }
  if (type === 'Năm') return [ymd(new Date(y - 1, 0, 1)), ymd(new Date(y - 1, 11, 31))]
  return [null, null]
}

// Schema-driven derive: field nguồn khai báo `derive: [{target, op}]`
// op: 'copy' | 'plus1year'. Áp khi field nguồn đổi (vẫn cho user sửa target sau đó).
function applyDerives(next, name, value) {
  for (const sec of (schema.value?.sections || [])) {
    for (const f of sec.fields) {
      if (f.name !== name || !f.derive || !value) continue
      for (const d of f.derive) {
        if (d.op === 'copy') next[d.target] = value
        else if (d.op === 'plus1year') next[d.target] = addYears(value, 1)
        else if (d.op === 'periodStart' || d.op === 'periodEnd') {  // UX-V10-04: kỳ vừa kết thúc theo Tháng/Quý/Năm
          const [a, b] = lastPeriod(value)
          if (a) next[d.target] = d.op === 'periodStart' ? a : b
        }
      }
    }
  }
}

// UX-P05: trường đầu phiếu tính từ bảng con ngay trên máy (vd Tổng đề nghị = Σ Đề nghị trả); server vẫn tính lại khi lưu.
//   field.sumOf = { table: 'invoices', field: 'amount_to_pay', minus?: 'advance_deduct' }
watch(() => {
  const s = schema.value, d = doc.value
  if (!s || !d) return null
  const out = {}
  for (const sec of s.sections || []) for (const f of sec.fields || []) {
    if (!f.sumOf) continue
    const rows = d[f.sumOf.table] || []
    if (!rows.length) continue  // vd đề nghị Tạm ứng không có dòng hóa đơn — giữ số server tính
    out[f.name] = rows.reduce((a, r) => a + Number(r[f.sumOf.field] || 0) * (f.sumOf.mul ? Number(r[f.sumOf.mul] || 0) : 1)
      - (f.sumOf.minus ? Number(r[f.sumOf.minus] || 0) : 0), 0)
  }
  // UX-V29-03: trường tính từ trường khác ở đầu phiếu (vd tiền thuế = tiền hàng × thuế suất) — tính ngay, không chờ Lưu
  for (const sec of s.sections || []) for (const f of sec.fields || []) {
    if (typeof f.calc !== 'function') continue
    const v = f.calc({ ...d, ...out })
    if (v != null && !Number.isNaN(v)) out[f.name] = Math.round(v * 100) / 100
  }
  return JSON.stringify(out)
}, (j) => {
  if (!j) return
  const vals = JSON.parse(j)
  const changed = Object.entries(vals).filter(([k, v]) => Number(doc.value[k] || 0) !== v)
  if (changed.length) emit('update:modelValue', { ...doc.value, ...Object.fromEntries(changed) })
})

function updateField(name, value) {
  const next = { ...doc.value, [name]: value }
  applyDerives(next, name, value)
  emit('update:modelValue', next)
  runOnChange(name, value)
}

// UX-V14-04: field.onChange = { method, arg, fillEmptyOnly } — đổi giá trị → gọi máy chủ, điền các trường / bảng trả về
// (bảng chỉ điền khi đang trống, không ghi đè dòng người dùng đã nhập)
async function runOnChange(name, value) {
  let f = null
  for (const sec of (schema.value?.sections || [])) for (const x of sec.fields) if (x.name === name) f = x
  if (!f?.onChange || !value || doc.value.docstatus) return
  try {
    // onChange.args: lấy nhiều trường của phiếu (vd hợp đồng + loại phụ lục); replace: thay cả bảng đã có
    const args = f.onChange.args ? Object.fromEntries(f.onChange.args.map(k => [k, k === name ? value : doc.value[k]]))
      : { [f.onChange.arg || name]: value }
    const res = await call(f.onChange.method, args)
    if (!res || doc.value[name] !== value) return
    const patch = {}
    for (const [k, v] of Object.entries(res)) {
      if (Array.isArray(v)) { if (f.onChange.replace || !(doc.value[k] || []).length) patch[k] = v }
      else if (!f.onChange.fillEmptyOnly || [null, undefined, '', 0].includes(doc.value[k])) patch[k] = v  // UX-V62-04
    }
    if (Object.keys(patch).length) emit('update:modelValue', { ...doc.value, ...patch })
  } catch (e) { toast.error(e.message) }
}

async function handleLinkSelected(field, linked) {
  if (!field.fetchFrom || !linked?.name) return
  try {
    const d = await call('frappe.client.get_value', {
      doctype: field.fetchFrom.target_doctype,
      filters: { name: linked.name },
      fieldname: field.fetchFrom.target_field,
    })
    const v = d?.[field.fetchFrom.target_field]
    // into: trường đích khác tên trường nguồn (UX-V20-07: tủ trực → Kho cấp); onlyEmpty: không ghi đè giá trị đã chọn
    const into = field.fetchFrom.into || field.fetchFrom.target_field
    if (field.fetchFrom.onlyEmpty && doc.value[into]) return
    if (v != null && v !== '') emit('update:modelValue', { ...doc.value, [into]: v })
  } catch (e) {}
}

function isVisible(field) {
  // Schema tự sinh: trường chỉ đọc (trạng thái, giá trị tính) không cần khi tạo mới
  if (schema.value?.auto && field.readonly && field.name && !doc.value.name) return false
  if (field.dependsOn && !evalDepends(field.dependsOn, doc.value)) return false
  if (!field.dependOn) return true
  return !!doc.value[field.dependOn]
}

// Field bị khoá khi field nguồn (readonlyWhenSet) đã có giá trị — vd PO tạo từ
// HĐ khung: chọn framework_contract xong thì khoá luôn supplier + framework_contract.
// UX-V63-05: ô "bắt buộc có điều kiện" chỉ hiện dấu * khi điều kiện đúng
function shownField(f) {
  let x = doc.value.is_return && f.returnLabel ? { ...f, label: f.returnLabel } : f
  if (x.required && x.requiredWhen && !x.requiredWhen(doc.value)) x = { ...x, required: false }
  // UX-LINKPEEK: ô chỉ đọc khai báo Data nhưng là Link trong DocType → link xem nhanh
  if (x.type === 'Data' && !x.format && fieldReadonly(x)) {
    const t = linkTarget(props.doctype, x.name, doc.value)
    if (t) x = { ...x, type: 'Link', linkTo: t }
  }
  return x
}
watch(() => props.doctype, (dt) => { if (dt) ensureLinkMeta(dt) }, { immediate: true })
function fieldReadonly(field) {
  if (props.readonly || field.readonly) return true
  if (props.editableOnly && !props.editableOnly.includes(field.name)) return true
  if (field.readonlyWhenSet && doc.value[field.readonlyWhenSet]) return true
  return false
}
</script>

<template>
  <div v-if="!schema" class="sc-card p-6 text-center text-sc-text-muted">
    Chưa có form schema cho {{ doctype }}
  </div>
  <form v-else @submit.prevent="validateAndSubmit">
    <div v-for="(section, si) in schema.sections" :key="si" v-show="isVisible(section)"
      class="sc-card p-5 mb-4">
      <h3 class="font-semibold text-sc-navy mb-4">{{ doc.is_return && section.returnTitle ? section.returnTitle : section.title }}</h3>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <template v-for="f in section.fields" :key="f.name">
          <div v-if="isVisible(f)"
            :data-field="f.name"
            :class="[
              ['Small Text','Long Text','Text','MultiLink'].includes(f.type) || f.wide ? 'md:col-span-2' : '',
              isFieldInvalid(f) ? 'sc-field-invalid' : '',
            ]">
            <FormField :model-value="doc[f.name]"
              :field="shownField(f)" :context="doc" :readonly="fieldReadonly(f)"
              @update:model-value="v => updateField(f.name, v)"
              @selected="linked => handleLinkSelected(f, linked)"
              @create-new="(payload) => emit('createNew', payload?.field ? payload : { field: f, ...(payload || {}) })" />
            <div v-if="isFieldInvalid(f)" class="text-xs text-sc-danger mt-1">
              {{ f.required ? 'Trường bắt buộc — vui lòng điền giá trị.' : 'Kiểm tra lại ô này — xem thông báo lỗi.' }}
            </div>
          </div>
        </template>
      </div>
    </div>

    <div v-if="schema.items" class="sc-card p-5 mb-4">
      <ChildTable :model-value="doc[schema.items.field] || []"
        :schema="schema.items" :readonly="readonly || !!editableOnly" :parent-doc="doc" :doctype="doctype"
        :invalid-cells="invalidCells"
        @update:model-value="v => updateField(schema.items.field, v)"
        @create-new="(p) => emit('createNew', p)" />
    </div>

    <!-- Bảng con thứ 2 trở đi (schema tự sinh) -->
    <div v-for="t in (schema.tables || []).filter(x => !x.dependsOn || evalDepends(x.dependsOn, doc))" :key="t.field" :data-table="t.field" class="sc-card p-5 mb-4">
      <ChildTable :model-value="doc[t.field] || []"
        :schema="t" :readonly="readonly || !!editableOnly || !!t.readonly" :parent-doc="doc" :doctype="doctype"
        :invalid-cells="tableInvalid[t.field] || NO_CELLS"
        @update:model-value="v => updateField(t.field, v)"
        @create-new="(p) => emit('createNew', p)" />
    </div>
  </form>
</template>
