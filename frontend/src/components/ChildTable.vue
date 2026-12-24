<script setup>
import { csvSafe } from '../utils.js'
import { computed, ref, watch } from 'vue'
import FormField from './FormField.vue'
import Icon from './Icon.vue'
import Modal from './Modal.vue'
import { call, voucherIo, downloadFile, fileToBase64, VOUCHER_IO_DOCTYPES } from '../api'
import { useToastStore } from '../stores/toast'
import { fmtNumber } from '../utils'
import { ensureLinkMeta, linkTarget, LINK_META } from '../linkPeek'  // UX-LINKPEEK

const props = defineProps({
  modelValue: { type: Array, default: () => [] },
  schema: { type: Object, required: true },  // { field, label, columns }
  readonly: Boolean,
  parentDoc: { type: Object, default: () => ({}) },  // doc cha — để kế thừa giá trị header
  doctype: { type: String, default: '' },            // doctype cha — để Import/Export lưới (CR-02)
  invalidCells: { type: Object, default: () => new Set() }, // UX-U02: "idx:cột" còn thiếu ("idx:*" = cả dòng)
})
const emit = defineEmits(['update:modelValue', 'createNew'])
const toast = useToastStore()

const rows = computed(() => props.modelValue || [])

// UX-U01: cột hiển thị vs cột trong phần "chi tiết dòng"
//   col.detail: true            → không thành cột, nằm trong phần mở rộng của dòng
//   col.showWhen: (parent) => b → ẩn cả cột theo trạng thái chứng từ (vd NCC hẹn chỉ khi đã gửi)
//   col.fillFromParent: 'field' → ô trống tự lấy giá trị header (vd Kho = Kho nhận của đơn)
//   schema.detailOpen: (row) => b → tự mở phần chi tiết của dòng (vd nguồn khác Hợp đồng)
const shown = (c) => !c.showWhen || !!c.showWhen(props.parentDoc || {})
const gridCols = computed(() => (props.schema.columns || []).filter(c => !c.detail && shown(c)))
const detailCols = computed(() => (props.schema.columns || []).filter(c => c.detail && shown(c)))
const openRows = ref(new Set())
const isBad = (idx, name) => props.invalidCells.has(`${idx}:${name}`) &&
  (props.schema.columns || []).some(c => c.name === name) && !!(rows.value[idx] && (rows.value[idx][name] == null || rows.value[idx][name] === ''))
const rowBad = (idx) => props.invalidCells.has(`${idx}:*`)
const isOpen = (idx, r) => openRows.value.has(idx) || !!props.schema.detailOpen?.(r) ||
  detailCols.value.some(c => isBad(idx, c.name))
function toggleRow(idx) {
  const s = new Set(openRows.value)
  s.has(idx) ? s.delete(idx) : s.add(idx)
  openRows.value = s
}
// Độ rộng tối thiểu theo kiểu ô: bảng rộng thì cuộn ngang, không bóp ô còn vài chục px
const MIN_W = { Link: '11rem', Data: '8rem', Date: '9.5rem', Float: '5.5rem', Int: '5rem', Currency: '8rem', Select: '8rem', Check: '3.5rem' }
// Cột compute chỉ đọc: hiện giá trị tính từ ô nguồn ngay cả khi dòng chưa lưu (UX-U09)
// UX-V34-03 / V35-01: chỉ đọc theo dòng; nhãn theo phiếu trả (returnLabel)
function cellField(r, c) {
  let f = c
  if (props.parentDoc?.is_return && c.returnLabel) f = { ...f, label: c.returnLabel }
  if (props.readonly || (c.readonlyWhen && c.readonlyWhen(r, props.parentDoc))) f = { ...f, readonly: true }  // UX-V35-10: bảng khóa thì ô cũng khóa
  if (c.optionsFor) f = { ...f, options: c.optionsFor(r, props.parentDoc) }  // UX-V63-04: lựa chọn theo dòng
  // UX-LINKPEEK: cột khai báo Data nhưng là Link trong DocType (vật tư, lô, kho… của bảng chỉ đọc) → Link:
  // chỉ đọc thì thành link xem nhanh, đang sửa thì dùng ô chọn có tìm kiếm (trừ Dynamic Link / cột tự định dạng)
  if (f.type === 'Data' && !f.format && props.doctype) {
    const t = linkTarget(props.doctype, c.name, r, props.schema.field)
    const ro = f.readonly === true || (typeof f.readonly === 'function' && !!f.readonly(r, props.parentDoc || {}))
    const dyn = String(((props.schema && linkMetaRaw(c.name)) || '')).startsWith('@')
    if (t && (ro || !dyn)) f = { ...f, type: 'Link', linkTo: t }
  }
  return f
}
watch(() => props.doctype, (dt) => { if (dt) ensureLinkMeta(dt) }, { immediate: true })
const linkMetaRaw = (fname) => {
  const m = props.doctype && LINK_META[props.doctype]
  return m ? (m.tables?.[props.schema.field] || {})[fname] : null
}
function cellValue(r, c) {
  // FC-OPT-ADD: storedWhen → dùng giá trị máy chủ đã tính (vd hợp đồng đã ký: SL mua thêm sau phụ lục)
  if (c.compute && c.readonly === true && !(c.storedWhen && c.storedWhen(r, props.parentDoc || {}))) {
    const vals = (c.compute.from || []).map(k => Number(r[k] || 0))
    if (c.compute.op === 'mul') return vals.reduce((a, b) => a * b, 1)
    if (c.compute.op === 'pct') return (vals[0] || 0) * (vals[1] || 0) / 100  // FC-OPT-ADD: SL × % / 100
    if (c.compute.op === 'add') return vals.reduce((a, b) => a + b, 0)
    if (c.compute.op === 'sub') return Math.max(vals.slice(1).reduce((a, b) => a - b, vals[0] || 0), 0)  // UX-V88-02
  }
  if (c.blankWhen && c.blankWhen(r, props.parentDoc)) return ''  // UX-V34-08: ô chưa nhập hiện trống, không phải 0
  return r[c.name]
}
const colStyle = (c) => ({ ...(c.width ? { width: c.width } : {}), minWidth: c.minWidth || MIN_W[c.type] || '7rem' })

// Ô trống lấy giá trị header (cả dòng mới lẫn dòng lấy từ chứng từ nguồn)
watch(() => [rows.value.length, ...(props.schema.columns || []).filter(c => c.fillFromParent).map(c => props.parentDoc?.[c.fillFromParent])], () => {
  if (props.readonly) return
  const cols = (props.schema.columns || []).filter(c => c.fillFromParent && props.parentDoc?.[c.fillFromParent])
  if (!cols.length) return
  let changed = false
  const arr = rows.value.map(r => {
    const patch = {}
    for (const c of cols) if (r[c.name] == null || r[c.name] === '') { patch[c.name] = props.parentDoc[c.fillFromParent]; changed = true }
    return Object.keys(patch).length ? { ...r, ...patch } : r
  })
  if (changed) emit('update:modelValue', arr)
}, { immediate: true })

// UX-U13: nhãn truy cập cho ô trong lưới = tên cột + số dòng
const vCellLabel = {
  mounted: (el, b) => labelInputs(el, b.value),
  updated: (el, b) => labelInputs(el, b.value),
}
function labelInputs(el, label) {
  el.querySelectorAll('input, select, textarea, button').forEach(i => {
    if (!i.getAttribute('aria-label') || i.dataset.scAuto) { i.setAttribute('aria-label', label); i.dataset.scAuto = '1' }
  })
}

// CR-02: chỉ bật Tải mẫu/Import/Export khi doctype được hỗ trợ
const ioEnabled = computed(() => !props.readonly && VOUCHER_IO_DOCTYPES.includes(props.doctype))

// Tổng cộng cột Currency có compute (vd FC: total_amount)
const totals = computed(() => {
  const out = {}
  for (const col of props.schema.columns || []) {
    if (col.type !== 'Currency') continue
    out[col.name] = rows.value.reduce((s, r) => {
      // Cột compute tính lại từ ô nguồn — dòng vừa lấy từ hợp đồng chưa có Thành tiền vẫn ra tổng đúng (UX-U09)
      if (col.compute?.op === 'mul') return s + col.compute.from.reduce((a, k) => a * Number(r[k] || 0), 1)
      return s + Number(r[col.name] || 0)
    }, 0)
  }
  return out
})

const grandTotal = computed(() => {
  // Ưu tiên cột có compute (vd total_amount); fallback: cột Currency cuối cùng
  const cols = props.schema.columns || []
  const computed_col = cols.find(c => c.type === 'Currency' && c.compute)
  if (computed_col) return totals.value[computed_col.name] || 0
  return null
})

function fmtCurrency(v) {
  if (v == null) return ''
  return fmtNumber(Math.round((Number(v) || 0) * 100) / 100) + ' ₫'  // UX-V44-02
}

function newRow() {
  const r = {}
  for (const c of props.schema.columns) {
    if (c.default !== undefined) r[c.name] = c.default
    // L09/T13: kế thừa giá trị header khi thêm dòng (vd Ngày cần dòng = Ngày cần chung), vẫn cho sửa
    if (c.inheritFrom && props.parentDoc && props.parentDoc[c.inheritFrom] != null && props.parentDoc[c.inheritFrom] !== '') {
      r[c.name] = props.parentDoc[c.inheritFrom]
    }
  }
  emit('update:modelValue', [...rows.value, r])
}

function removeRow(idx) {
  const arr = [...rows.value]
  arr.splice(idx, 1)
  emit('update:modelValue', arr)
}

function applyBulk(action) {
  if (!rows.value.length) return
  const set = { ...(action.set || {}) }
  // setFromParent: { childField: parentField } → lấy giá trị từ doc cha (header)
  if (action.setFromParent) {
    for (const [childField, parentField] of Object.entries(action.setFromParent)) {
      const v = props.parentDoc?.[parentField]
      if (v != null && v !== '') set[childField] = v
    }
  }
  const arr = rows.value.map(r => {
    if (!action.onlyEmpty) return { ...r, ...set }
    // onlyEmpty: chỉ ghi vào ô đang trống, không đè giá trị user đã nhập
    const patch = {}
    for (const [k, v] of Object.entries(set)) {
      if (r[k] == null || r[k] === '') patch[k] = v
    }
    return { ...r, ...patch }
  })
  emit('update:modelValue', arr)
}

const variantClass = (v) => ({
  success: 'bg-sc-success hover:bg-green-700 text-white',
  danger:  'bg-sc-danger hover:bg-red-700 text-white',
  primary: 'sc-btn-primary',
}[v] || 'sc-btn-secondary')

function updateCell(idx, name, value) {
  const arr = rows.value.map((r, i) => i === idx ? { ...r, [name]: value } : r)
  // Compute fields trên cùng dòng: col.compute = {from: [a, b], op: 'mul'}
  const row = arr[idx]
  for (const col of props.schema.columns) {
    if (!col.compute) continue
    const { from, op } = col.compute
    if (!from?.includes(name)) continue
    const vals = from.map(k => Number(row[k] || 0))
    let v = 0
    if (op === 'mul') v = vals.reduce((a, b) => a * b, 1)
    else if (op === 'pct') v = (vals[0] || 0) * (vals[1] || 0) / 100  // FC-OPT-ADD
    else if (op === 'add') v = vals.reduce((a, b) => a + b, 0)
    else if (op === 'sub') v = vals[0] - vals.slice(1).reduce((a, b) => a + b, 0)
    row[col.name] = v
  }
  emit('update:modelValue', arr)
  // Trigger row-level auto-fetch nếu schema khai báo autoFetch.on chứa field này
  const af = props.schema.autoFetch
  if (af && af.api && af.on?.includes(name)) {
    if (af.on.every(k => row[k])) runAutoFetch(idx, row, af)
  }
}

async function runAutoFetch(idx, row, af) {
  const params = {}
  for (const k of af.on) params[k] = row[k]
  for (const k of af.parent || []) params[k] = props.parentDoc?.[k]  // UX-Q06: tham số lấy từ đầu phiếu
  try {
    const res = await call(af.api, params)
    if (!res || typeof res !== 'object') return
    const updates = {}
    for (const [k, v] of Object.entries(res)) {
      // Bỏ qua key không phải column hợp lệ
      if (!props.schema.columns.some(c => c.name === k)) continue
      if (v != null && v !== '') updates[k] = v
      else if (af.clearOnNull?.includes(k)) updates[k] = null  // UX-V36-06: không giữ lô cũ khi kho mới không có lô phù hợp
    }
    if (af.recompute) {  // vd Chênh % theo số mới
      const merged = { ...rows.value[idx], ...res, ...updates }
      Object.assign(updates, af.recompute(merged))
    }
    if (Object.keys(updates).length) {
      const arr2 = rows.value.map((r, i) => i === idx ? { ...r, ...updates } : r)
      emit('update:modelValue', arr2)
    }
  } catch (e) {}
}

// Auto-fetch related field after Link change
async function handleLinkSelected(idx, col, linkedDoc) {
  // Some cols have fetchFrom: when source field set, fetch target_field from target_doctype
  const updates = {}
  for (const otherCol of props.schema.columns) {
    if (otherCol.fetchFrom && otherCol.fetchFrom.source === col.name && linkedDoc?.name) {
      try {
        const d = await call('frappe.client.get_value', {
          doctype: otherCol.fetchFrom.target_doctype,
          filters: { name: linkedDoc.name },
          fieldname: otherCol.fetchFrom.target_field,
        })
        const v = d?.[otherCol.fetchFrom.target_field]
        if (v != null) updates[otherCol.name] = v
      } catch (e) {}
    }
  }
  // UX-V35-17: col.defaultFrom — ô trống lấy giá trị vừa điền của cột khác (vd Đề nghị trả = Còn nợ)
  for (const c of props.schema.columns) {
    const cur = rows.value[idx]?.[c.name]
    if (c.defaultFrom && updates[c.defaultFrom] != null && (cur == null || cur === '' || Number(cur) === 0)) updates[c.name] = updates[c.defaultFrom]
  }
  if (Object.keys(updates).length) {
    const arr = rows.value.map((r, i) => i === idx ? { ...r, ...updates } : r)
    emit('update:modelValue', arr)
  }
}

// ===== CR-02: Tải mẫu / Import / Export ngay tại lưới =====
const ioBusy = ref(false)
const importOpen = ref(false)
const importFile = ref(null)
const importFileType = ref('xlsx')
const parseResult = ref(null)
const loadMode = ref('append')   // 'append' | 'replace'

// Dòng cơ sở: default + kế thừa header (giống newRow) để dòng nhập đồng nhất
function baseRow() {
  const r = {}
  for (const c of props.schema.columns) {
    if (c.default !== undefined) r[c.name] = c.default
    if (c.inheritFrom && props.parentDoc?.[c.inheritFrom] != null && props.parentDoc[c.inheritFrom] !== '')
      r[c.name] = props.parentDoc[c.inheritFrom]
  }
  return r
}

// Tính cột compute (vd Thành tiền = SL × Đơn giá) cho 1 dòng
function computeRow(r) {
  const row = { ...r }
  for (const col of props.schema.columns) {
    if (!col.compute) continue
    const { from, op } = col.compute
    const vals = (from || []).map(k => Number(row[k] || 0))
    if (op === 'mul') row[col.name] = vals.reduce((a, b) => a * b, 1)
    else if (op === 'pct') row[col.name] = (vals[0] || 0) * (vals[1] || 0) / 100  // FC-OPT-ADD
    else if (op === 'add') row[col.name] = vals.reduce((a, b) => a + b, 0)
    else if (op === 'sub') row[col.name] = vals[0] - vals.slice(1).reduce((a, b) => a + b, 0)
  }
  return row
}

async function downloadGridTemplate(ft) {
  ioBusy.value = true
  try {
    const file = await voucherIo.childTemplate(props.doctype, { file_type: ft })
    downloadFile(file)
    toast.success('Đã tải file mẫu danh mục vật tư')
  } catch (e) {
    toast.error(`Tải mẫu lỗi: ${e.message}`)
  } finally {
    ioBusy.value = false
  }
}

function exportGrid() {
  const cols = props.schema.columns || []
  const esc = (v) => {
    const s = v == null ? '' : String(csvSafe(v))  // UX-V31-D19-01
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s
  }
  const lines = [
    cols.map(c => esc(c.label)).join(','),   // dòng 1 = nhãn
    cols.map(c => esc(c.name)).join(','),     // dòng 2 = fieldname
    ...rows.value.map(r => cols.map(c => esc(r[c.name])).join(',')),
  ]
  const text = '﻿' + lines.join('\n')
  const b64 = btoa(unescape(encodeURIComponent(text)))
  downloadFile({ filename: `${(props.doctype || 'items').replace(/\s+/g, '_')}_luoi.csv`,
                 content_b64: b64, content_type: 'text/csv; charset=utf-8' })
  toast.success(`Đã xuất ${rows.value.length} dòng`)
}

function openImport() {
  importOpen.value = true
  importFile.value = null
  parseResult.value = null
}
function onImportFile(ev) {
  const f = ev.target.files?.[0]
  if (!f) { importFile.value = null; return }
  importFile.value = f
  importFileType.value = f.name.toLowerCase().endsWith('.csv') ? 'csv' : 'xlsx'
  parseResult.value = null
}
async function runParse() {
  if (!importFile.value) return
  ioBusy.value = true
  parseResult.value = null
  try {
    const content_b64 = await fileToBase64(importFile.value)
    parseResult.value = await voucherIo.parseChild(props.doctype, { content_b64, file_type: importFileType.value })
    const r = parseResult.value
    if (r.error_count) toast.warning(`${r.ok_count} dòng hợp lệ · ${r.error_count} dòng lỗi`)
    else toast.success(`${r.ok_count} dòng hợp lệ, sẵn sàng nạp`)
  } catch (e) {
    toast.error(`Đọc file lỗi: ${e.message}`)
  } finally {
    ioBusy.value = false
  }
}
function loadIntoGrid() {
  const ok = parseResult.value?.rows_ok || []
  if (!ok.length) return
  const newRows = ok.map(o => computeRow({ ...baseRow(), ...o }))
  const merged = loadMode.value === 'replace' ? newRows : [...rows.value, ...newRows]
  emit('update:modelValue', merged)
  toast.success(`Đã nạp ${newRows.length} dòng vào lưới${loadMode.value === 'replace' ? ' (thay thế)' : ''}`)
  importOpen.value = false
}
</script>

<template>
  <div>
    <div class="flex items-center justify-between mb-2 gap-2 flex-wrap">
      <div><h4 class="font-medium text-sc-navy text-sm">{{ schema.label }} ({{ rows.length }})</h4>
        <p v-if="schema.hint && !readonly" class="text-xs text-sc-text-muted">{{ schema.hint }}</p></div>
      <div v-if="!readonly" class="flex items-center gap-2 flex-wrap">
        <button v-for="(act, i) in (schema.bulkActions || [])" :key="i"
          @click="applyBulk(act)" type="button"
          :disabled="!rows.length"
          :class="['text-xs px-3 py-1 rounded-md font-medium disabled:opacity-40', variantClass(act.variant)]">
          {{ act.label }}
        </button>
        <template v-if="ioEnabled">
          <button @click="downloadGridTemplate('xlsx')" :disabled="ioBusy" type="button"
            class="sc-btn-secondary text-xs" title="Tải file mẫu danh mục vật tư">
            <Icon name="download" :size="13" /> Tải mẫu
          </button>
          <button @click="openImport" :disabled="ioBusy" type="button"
            class="sc-btn-secondary text-xs" title="Nhập dòng chi tiết từ Excel/CSV">
            <Icon name="upload" :size="13" /> Nhập từ Excel
          </button>
          <button @click="exportGrid" :disabled="!rows.length" type="button"
            class="sc-btn-secondary text-xs" title="Xuất danh mục đang có ra CSV">
            <Icon name="upload" :size="13" /> Xuất ra Excel
          </button>
        </template>
        <button v-if="!schema.noAdd" @click="newRow" type="button" class="sc-btn-secondary text-xs">
          + Thêm dòng
        </button>
      </div>
    </div>

    <div v-if="rows.length === 0" class="border border-dashed border-sc-border rounded-md p-6 text-center text-sm text-sc-text-muted">
      {{ schema.emptyText || ((readonly || schema.readonly) ? 'Chưa có dòng nào' : schema.noAdd ? 'Chưa có dòng — chọn chứng từ nguồn để hệ thống điền sẵn' : 'Chưa có dòng nào — bấm "+ Thêm dòng" để bắt đầu') }}
    </div>

    <div v-else class="overflow-x-auto">
      <table class="w-full text-sm">
        <thead>
          <tr class="bg-sc-bg text-sc-text-muted text-xs uppercase">
            <th class="px-2 py-1.5 text-left w-8">#</th>
            <th v-for="c in gridCols" :key="c.name"
              :style="colStyle(c)"
              class="px-2 py-1.5 text-left whitespace-nowrap">
              {{ c.labelFor ? c.labelFor(parentDoc) : (parentDoc?.is_return && c.returnLabel ? c.returnLabel : c.label) }}
              <span v-if="c.required && !c.requiredWhen" class="text-sc-danger">*</span>
            </th>
            <th v-if="!readonly" class="w-10"></th>
          </tr>
        </thead>
        <tbody>
          <template v-for="(r, idx) in rows" :key="idx">
          <tr :data-row="idx" :class="[isOpen(idx, r) && detailCols.length ? '' : 'border-b border-sc-border', rowBad(idx) ? 'bg-red-50' : '']">
            <td class="px-2 py-1 text-sc-text-muted text-xs align-top pt-3 whitespace-nowrap">
              <button v-if="detailCols.length" type="button" class="mr-1 text-sc-royal hover:underline"
                :aria-expanded="isOpen(idx, r)" :aria-label="`Chi tiết dòng ${idx + 1}`" @click="toggleRow(idx)">
                {{ isOpen(idx, r) ? '▾' : '▸' }}</button>{{ idx + 1 }}
            </td>
            <td v-for="c in gridCols" :key="c.name" :data-cell="`${idx}:${c.name}`"
              :class="['px-2 py-1 align-top', isBad(idx, c.name) ? 'sc-field-invalid' : '']" v-cell-label="`${cellField(r, c).label} dòng ${idx + 1}`">
              <FormField :model-value="cellValue(r, c)"
                :field="cellField(r, c)" :context="r" :parent-doc="parentDoc" size="sm" :show-label="false"
                @update:model-value="v => updateCell(idx, c.name, v)"
                @selected="(linked) => handleLinkSelected(idx, c, linked)"
                @create-new="(p) => emit('createNew', { ...(p || {}), field: c, childField: schema.field, rowIdx: idx })" />
              <!-- UX-V22-03: cảnh báo ngay tại ô (vd vượt số lượng còn lại của hợp đồng) -->
              <div v-if="c.warnWhen && c.warnWhen(r, parentDoc)" class="text-[11px] leading-tight text-amber-700 mt-0.5">{{ c.warnWhen(r, parentDoc) }}</div>
            </td>
            <td v-if="!readonly" class="px-2 py-1 align-top">
              <button @click="removeRow(idx)" type="button" :aria-label="`Xóa dòng ${idx + 1}`"
                class="text-sc-danger hover:bg-red-50 px-1.5 py-1 rounded text-sm"><Icon name="x" :size="14" /></button>
            </td>
          </tr>
          <tr v-if="detailCols.length && isOpen(idx, r)" class="border-b border-sc-border bg-sc-bg/40">
            <td></td>
            <td :colspan="gridCols.length + (readonly ? 0 : 1)" class="px-2 pb-3">
              <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                <div v-for="c in detailCols" :key="c.name" :data-cell="`${idx}:${c.name}`"
                  :class="isBad(idx, c.name) ? 'sc-field-invalid' : ''" v-cell-label="`${cellField(r, c).label} dòng ${idx + 1}`">
                  <div class="text-xs text-sc-text-muted mb-1">{{ c.labelFor ? c.labelFor(parentDoc) : (parentDoc?.is_return && c.returnLabel ? c.returnLabel : c.label) }}</div>
                  <FormField :model-value="r[c.name]"
                    :field="cellField(r, c)" :context="r" :parent-doc="parentDoc" size="sm" :show-label="false"
                    @update:model-value="v => updateCell(idx, c.name, v)"
                    @selected="(linked) => handleLinkSelected(idx, c, linked)"
                    @create-new="(p) => emit('createNew', { ...(p || {}), field: c, childField: schema.field, rowIdx: idx })" />
                </div>
              </div>
            </td>
          </tr>
          </template>
        </tbody>
        <tfoot v-if="grandTotal != null && rows.length">
          <tr class="bg-sc-bg font-semibold">
            <td class="px-2 py-2 text-sc-text-muted text-xs"></td>
            <td v-for="c in gridCols" :key="c.name" class="px-2 py-2 text-sm whitespace-nowrap">
              <span v-if="c.compute && c.type === 'Currency'" class="font-mono">
                Tổng: {{ fmtCurrency(totals[c.name]) }}
              </span>
            </td>
            <td v-if="!readonly"></td>
          </tr>
        </tfoot>
      </table>
    </div>

    <!-- CR-02: modal Import danh mục vào lưới (chưa lưu DB) -->
    <Modal :open="importOpen" :title="`Nhập dòng chi tiết từ Excel: ${schema.label}`" size="lg" @close="importOpen = false">
      <div class="space-y-4 text-sm">
        <div class="bg-amber-50 border border-amber-200 rounded p-2 text-xs text-amber-800">
          Tải mẫu → điền → chọn file (.xlsx/.csv) → kiểm tra → <b>nạp vào lưới</b>. Dữ liệu chỉ
          nạp vào form đang soạn (<b>chưa lưu</b>); vẫn sửa tay được. Dòng lỗi sẽ <b>không</b> được nạp.
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <button @click="downloadGridTemplate('xlsx')" :disabled="ioBusy" type="button" class="sc-btn-secondary text-xs">
            <Icon name="download" :size="13" /> Mẫu .xlsx
          </button>
          <button @click="downloadGridTemplate('csv')" :disabled="ioBusy" type="button" class="sc-btn-secondary text-xs">
            <Icon name="download" :size="13" /> Mẫu .csv
          </button>
          <input type="file" accept=".xlsx,.csv" @change="onImportFile" class="text-xs" />
          <button @click="runParse" :disabled="!importFile || ioBusy" type="button" class="sc-btn-secondary text-xs">
            <Icon name="search" :size="13" /> {{ ioBusy ? 'Đang đọc...' : 'Kiểm tra' }}
          </button>
        </div>

        <div v-if="parseResult" class="border border-sc-border rounded overflow-hidden">
          <div class="bg-sc-bg px-3 py-2 flex flex-wrap gap-3 text-xs">
            <span><b class="font-mono">{{ parseResult.total }}</b> tổng dòng</span>
            <span class="text-sc-success"><b class="font-mono">{{ parseResult.ok_count }}</b> hợp lệ</span>
            <span class="text-sc-danger"><b class="font-mono">{{ parseResult.error_count }}</b> lỗi</span>
          </div>
          <div v-if="parseResult.error_count" class="bg-red-50 px-3 py-2 border-t border-red-200 max-h-40 overflow-y-auto">
            <ul class="text-xs text-red-700 list-disc list-inside">
              <li v-for="(e, i) in parseResult.rows_error" :key="i">
                Dòng {{ e.line }}<span v-if="e.item"> ({{ e.item }})</span>: {{ e.errors.join('; ') }}
              </li>
            </ul>
          </div>
          <div class="px-3 py-2 border-t border-sc-border flex items-center gap-3 text-xs">
            <label class="flex items-center gap-1"><input type="radio" value="append" v-model="loadMode" /> Thêm vào lưới</label>
            <label class="flex items-center gap-1"><input type="radio" value="replace" v-model="loadMode" /> Thay thế lưới</label>
          </div>
        </div>
      </div>
      <template #footer>
        <button @click="importOpen = false" type="button" class="sc-btn-secondary text-sm">Đóng</button>
        <button @click="loadIntoGrid" :disabled="!parseResult || !parseResult.ok_count" type="button" class="sc-btn-primary text-sm">
          <Icon name="check" :size="14" /> Nạp {{ parseResult?.ok_count || 0 }} dòng vào lưới
        </button>
      </template>
    </Modal>
  </div>
</template>
