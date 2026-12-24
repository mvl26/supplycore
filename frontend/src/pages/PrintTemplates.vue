<script setup>
// PRINT-CFG — Mẫu in: người dùng tự cấu hình mẫu in cho từng loại chứng từ (không cần vào desk Frappe).
// Mẫu chuẩn PF-xx chỉ đọc; mẫu tự cấu hình sinh Print Format thật → nút In / PDF dùng cơ chế cũ.
import { ref, computed, onMounted, watch } from 'vue'
import { call } from '../api'
import { useToastStore } from '../stores/toast'
import { askConfirm } from '../stores/confirm'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'

const toast = useToastStore()
const QUICK = 'Cấu hình nhanh'
const ADV = 'Nâng cao'
// UX-R12-G2-04: thêm khổ nhãn (nhãn lô / nhãn vật tư)
const PAPERS = ['A4 dọc', 'A4 ngang', 'A5 dọc', 'A5 ngang', 'Nhãn 50×30 mm', 'Nhãn 70×40 mm', 'Nhãn 100×50 mm']

const rows = ref([])
const canAdv = ref(false)
const q = ref('')
const sel = ref(null)          // doctype đang chọn
const edit = ref(null)         // { doc, options, history }
const saving = ref(false)
const samples = ref([])
const sampleTxt = ref('')
const sampleName = ref('')
const previewHtml = ref('')
const previewing = ref(false)

const current = computed(() => rows.value.find(r => r.doctype === sel.value))
const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return rows.value.filter(r => !s || r.label.toLowerCase().includes(s) || r.doctype.toLowerCase().includes(s))
})
const hasDefault = (r) => (r.templates || []).some(t => t.is_default && t.enabled)
const fmtTime = (s) => { if (!s) return ''; const d = new Date(String(s).replace(' ', 'T')); return isNaN(d) ? s : d.toLocaleString('vi-VN') }

async function load() {
  try {
    const r = await call('supplycore.api.print_template.overview')
    rows.value = r.doctypes
    canAdv.value = !!r.can_advanced
    if (!sel.value && rows.value.length) sel.value = rows.value[0].doctype
  } catch (e) { toast.error(e.message) }
}

async function loadSamples() {
  if (!sel.value) return
  try {
    samples.value = await call('supplycore.api.print_template.sample_docs', { doctype: sel.value, txt: sampleTxt.value || undefined })
    if (!samples.value.some(s => s.name === sampleName.value)) sampleName.value = samples.value[0]?.name || ''
  } catch { samples.value = [] }
}
watch(sel, () => { edit.value = null; previewHtml.value = ''; sampleTxt.value = ''; loadSamples() })

async function newTemplate(basedOn, mode) {
  try {
    edit.value = await call('supplycore.api.print_template.new_config', { doctype: sel.value, based_on: basedOn || undefined, mode })
    previewHtml.value = ''
  } catch (e) { toast.error(e.message) }
}
async function openTemplate(name) {
  try { edit.value = await call('supplycore.api.print_template.get_template', { name }); previewHtml.value = '' } catch (e) { toast.error(e.message) }
}
async function save() {
  saving.value = true
  try {
    const r = await call('supplycore.api.print_template.save_template', { data: JSON.stringify(edit.value.doc) })
    toast.success(`Đã lưu mẫu in "${edit.value.doc.template_name}"`)
    await load()
    await openTemplate(r.name)
  } catch (e) { toast.error(e.message) } finally { saving.value = false }
}
async function setDefault(name) {
  try {
    await call('supplycore.api.print_template.set_default', { doctype: sel.value, name: name || undefined })
    toast.success(name ? 'Đã đặt làm mẫu in mặc định' : 'Đã dùng lại mẫu chuẩn làm mặc định')
    await load()
    if (edit.value?.doc?.name) await openTemplate(edit.value.doc.name)
  } catch (e) { toast.error(e.message) }
}
async function toggle(t) {
  if (t.enabled && !(await askConfirm({ title: 'Tắt mẫu in', message: `Tắt mẫu "${t.template_name}"? Nút In sẽ không còn mẫu này; nếu đang là mặc định thì quay về mẫu chuẩn.` }))) return
  try { await call('supplycore.api.print_template.set_enabled', { name: t.name, enabled: t.enabled ? 0 : 1 }); await load() } catch (e) { toast.error(e.message) }
}
async function remove(t) {
  if (!(await askConfirm({ title: 'Xóa mẫu in', danger: true, message: `Xóa hẳn mẫu "${t.template_name}"?`, details: ['Mẫu biến mất khỏi nút In', 'Mẫu chuẩn không bị ảnh hưởng'] }))) return
  try {
    await call('supplycore.api.print_template.delete_template', { name: t.name })
    if (edit.value?.doc?.name === t.name) edit.value = null
    await load()
  } catch (e) { toast.error(e.message) }
}
async function preview(opts = {}) {
  if (!sampleName.value) { toast.warning('Chưa có chứng từ nào của loại này để xem trước'); return }
  previewing.value = true
  try {
    const args = { doctype: sel.value, docname: sampleName.value }
    if (opts.print_format) args.print_format = opts.print_format
    else if (opts.template) args.template = opts.template
    else args.data = JSON.stringify(edit.value.doc)
    previewHtml.value = (await call('supplycore.api.print_template.preview', args)).html
  } catch (e) { toast.error(e.message); previewHtml.value = '' } finally { previewing.value = false }
}

// --- sửa danh sách (cột, trường đầu phiếu, chữ ký)
function move(list, i, d) { const j = i + d; if (j < 0 || j >= list.length) return; const [x] = list.splice(i, 1); list.splice(j, 0, x) }
const childFields = computed(() => (edit.value?.options?.tables || []).find(t => t.fieldname === edit.value?.doc?.item_table)?.fields || [])
const addCol = ref('')
const addHead = ref('')
function addColumn() {
  const f = addCol.value === '__idx' ? { fieldname: '__idx', label: 'STT' } : childFields.value.find(x => x.fieldname === addCol.value)
  if (f) edit.value.doc.columns.push({ fieldname: f.fieldname, label: f.label })
  addCol.value = ''
}
function addHeader() {
  const f = (edit.value.options.header_fields || []).find(x => x.fieldname === addHead.value)
  if (f) edit.value.doc.header_fields.push({ fieldname: f.fieldname, label: f.label })
  addHead.value = ''
}
// UX-R12-G2-02: điều kiện áp dụng theo trường lựa chọn của chứng từ (vd Loại phiếu = Xuất kho)
const condField = computed(() => (edit.value?.options?.condition_fields || []).find(f => f.fieldname === edit.value?.doc?.condition_field))
const condVals = computed(() => String(edit.value?.doc?.condition_value || '').split('\n').map(x => x.trim()).filter(Boolean))
function toggleCond(v) {
  const cur = condVals.value
  edit.value.doc.condition_value = (cur.includes(v) ? cur.filter(x => x !== v) : [...cur, v]).join('\n')
}
function setCondField(fn) { edit.value.doc.condition_field = fn; edit.value.doc.condition_value = '' }
const isAdv = computed(() => edit.value?.doc?.mode === ADV)
const readOnly = computed(() => isAdv.value && !canAdv.value)
const advLines = computed(() => (edit.value?.doc?.html || '').split('\n').length)

onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Mẫu in" icon="printer"
      subtitle="Tự cấu hình mẫu in cho từng loại chứng từ: tiêu đề, đơn vị, mẫu số, khổ giấy, cột bảng hàng, ô chữ ký… Mẫu chuẩn (PF-xx) giữ nguyên; mẫu đặt mặc định sẽ hiện đầu tiên ở nút In." />
    <div class="grid grid-cols-1 lg:grid-cols-[280px_1fr] gap-4">
      <!-- danh sách loại chứng từ -->
      <div class="sc-card p-3 space-y-2 self-start">
        <input v-model="q" class="sc-input w-full" placeholder="Tìm loại chứng từ…" aria-label="Tìm loại chứng từ" />
        <div class="max-h-[70vh] overflow-y-auto -mx-1">
          <button v-for="r in shown" :key="r.doctype" class="w-full text-left px-2 py-1.5 rounded text-sm flex items-center gap-2"
            :class="r.doctype === sel ? 'bg-sc-royal/10 text-sc-royal font-semibold' : 'hover:bg-sc-bg'" @click="sel = r.doctype">
            <span class="flex-1">{{ r.label }}</span>
            <span v-if="r.templates.length" class="sc-badge sc-badge-info text-[10px]">{{ r.templates.length }} tự cấu hình</span>
            <span v-else-if="r.standard.length" class="text-[10px] text-sc-text-muted">{{ r.standard.length }} chuẩn</span>
          </button>
        </div>
      </div>

      <div v-if="current" class="space-y-4 min-w-0">
        <div class="sc-card p-4 space-y-3">
          <div class="flex flex-wrap items-center gap-2">
            <h2 class="font-semibold text-base flex-1">{{ current.label }}</h2>
            <button class="sc-btn-primary text-sm" @click="newTemplate(null)"><Icon name="plus" :size="14" /> Tạo mẫu mới (cấu hình nhanh)</button>
            <button v-if="canAdv" class="sc-btn-secondary text-sm" @click="newTemplate(null, ADV)">Mẫu nâng cao (HTML)</button>
          </div>
          <div class="text-xs text-sc-text-muted">Xem trước với chứng từ:
            <input v-model="sampleTxt" class="sc-input inline-block w-40 ml-1" placeholder="Tìm số chứng từ" @keyup.enter="loadSamples" />
            <select v-model="sampleName" class="sc-input inline-block w-64 ml-1" aria-label="Chứng từ xem trước">
              <option v-for="s in samples" :key="s.name" :value="s.name">{{ s.name }}{{ s.title ? ' — ' + s.title : '' }}</option>
            </select>
            <span v-if="!samples.length" class="ml-2">(chưa có chứng từ nào)</span>
          </div>
          <table class="w-full text-sm">
            <thead><tr class="text-left text-xs text-sc-text-muted bg-slate-50"><th class="p-2">Mẫu</th><th>Loại</th><th>Trạng thái</th><th>Sửa lần cuối</th><th class="text-right pr-2">Thao tác</th></tr></thead>
            <tbody>
              <tr v-for="s in current.standard" :key="s" class="border-t border-sc-border">
                <td class="p-2">{{ s }}</td><td><span class="sc-badge sc-badge-neutral">Mẫu chuẩn (chỉ đọc)</span></td>
                <td><span v-if="!hasDefault(current) && s === current.standard[0]" class="sc-badge sc-badge-success">Mặc định</span></td><td></td>
                <td class="text-right p-1 space-x-1 whitespace-nowrap">
                  <button class="sc-btn-secondary text-xs" @click="preview({ print_format: s })">Xem trước</button>
                  <button class="sc-btn-secondary text-xs" @click="newTemplate(s)">Tạo mẫu từ mẫu chuẩn</button>
                  <button v-if="canAdv" class="sc-btn-secondary text-xs" title="Chép HTML/Jinja của mẫu chuẩn để sửa trực tiếp" @click="newTemplate(s, ADV)">Chép HTML</button>
                </td>
              </tr>
              <tr v-for="t in current.templates" :key="t.name" class="border-t border-sc-border" :class="!t.enabled && 'opacity-60'">
                <td class="p-2 font-medium">{{ t.template_name }}<div v-if="t.based_on" class="text-[11px] text-sc-text-muted">từ {{ t.based_on }}</div>
                  <div v-if="t.condition_label" class="text-[11px] text-sc-royal">Chỉ áp dụng khi {{ t.condition_label }}</div></td>
                <td><span class="sc-badge" :class="t.mode === ADV ? 'sc-badge-warning' : 'sc-badge-info'">{{ t.mode }}</span></td>
                <td>
                  <span v-if="t.is_default && t.enabled" class="sc-badge sc-badge-success">Mặc định</span>
                  <span v-else-if="t.enabled" class="sc-badge sc-badge-neutral">Đang dùng</span>
                  <span v-else class="sc-badge sc-badge-critical">Đã tắt</span>
                </td>
                <td class="text-xs">{{ t.modified_by_name }}<br>{{ fmtTime(t.modified) }}</td>
                <td class="text-right p-1 space-x-1 whitespace-nowrap">
                  <button class="sc-btn-secondary text-xs" @click="preview({ template: t.name })">Xem trước</button>
                  <button class="sc-btn-secondary text-xs" @click="openTemplate(t.name)">{{ t.mode === ADV && !canAdv ? 'Xem' : 'Sửa' }}</button>
                  <button v-if="!(t.is_default && t.enabled) && (t.enabled || t.mode !== ADV || canAdv)" class="sc-btn-secondary text-xs" @click="setDefault(t.name)">Đặt làm mặc định</button>
                  <!-- UX-R12-G4-06: mẫu nâng cao chỉ Quản trị hệ thống tắt/bật, xóa -->
                  <template v-if="t.mode !== ADV || canAdv">
                    <button class="sc-btn-secondary text-xs" @click="toggle(t)">{{ t.enabled ? 'Tắt' : 'Bật' }}</button>
                    <button class="sc-btn-secondary text-xs text-sc-danger" @click="remove(t)">Xóa</button>
                  </template>
                </td>
              </tr>
            </tbody>
          </table>
          <div v-if="hasDefault(current)" class="text-xs">
            <button class="text-sc-royal hover:underline" @click="setDefault(null)">Khôi phục mẫu chuẩn làm mặc định</button>
          </div>
        </div>

        <!-- trình sửa -->
        <div v-if="edit" class="sc-card p-4 space-y-4">
          <div class="flex flex-wrap items-center gap-2">
            <h3 class="font-semibold flex-1">{{ edit.doc.name ? 'Sửa mẫu' : 'Mẫu mới' }}: {{ edit.doc.template_name }}</h3>
            <span class="sc-badge" :class="isAdv ? 'sc-badge-warning' : 'sc-badge-info'">{{ edit.doc.mode }}</span>
            <button class="sc-btn-secondary text-sm" :disabled="previewing" @click="preview()">Xem trước</button>
            <button class="sc-btn-primary text-sm" :disabled="saving || readOnly" @click="save">{{ saving ? 'Đang lưu…' : 'Lưu mẫu' }}</button>
            <button class="sc-btn-secondary text-sm" @click="edit = null">Đóng</button>
          </div>
          <p v-if="readOnly" class="text-xs text-sc-warning">Mẫu nâng cao chỉ Quản trị hệ thống sửa được. Anh/chị vẫn đặt mặc định, bật/tắt được ở danh sách trên.</p>

          <div class="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            <label class="text-xs">Tên mẫu (hiện ở nút In)<input v-model="edit.doc.template_name" class="sc-input w-full mt-1" :disabled="!!edit.doc.name" /></label>
            <label class="text-xs">Khổ giấy<select v-model="edit.doc.paper" class="sc-input w-full mt-1" :disabled="readOnly"><option v-for="p in PAPERS" :key="p">{{ p }}</option></select></label>
            <div class="grid grid-cols-2 gap-2">
              <label class="text-xs">Cỡ chữ (px)<input v-model.number="edit.doc.font_size" type="number" step="0.5" min="6" max="30" class="sc-input w-full mt-1" :disabled="readOnly" /></label>
              <label class="text-xs flex items-end gap-1 pb-2"><input v-model="edit.doc.enabled" type="checkbox" :true-value="1" :false-value="0" /> Đang dùng</label>
            </div>
            <!-- UX-R12-G2-02: điều kiện áp dụng (mỗi loại phiếu có mẫu / mặc định riêng) -->
            <div v-if="edit.options?.condition_fields?.length" class="text-xs sm:col-span-2 lg:col-span-3">Chỉ áp dụng khi
              <select :value="edit.doc.condition_field || ''" class="sc-input inline-block w-56 ml-1" aria-label="Trường điều kiện áp dụng" :disabled="readOnly" @change="setCondField($event.target.value)">
                <option value="">(mọi chứng từ của loại này)</option>
                <option v-for="f in edit.options.condition_fields" :key="f.fieldname" :value="f.fieldname">{{ f.label }}</option>
              </select>
              <span v-if="condField" class="ml-2 inline-flex flex-wrap gap-3 align-middle">là
                <label v-for="o in condField.options" :key="o.value" class="flex items-center gap-1"><input type="checkbox" :checked="condVals.includes(o.value)" :disabled="readOnly" @change="toggleCond(o.value)" /> {{ o.label }}</label>
              </span>
              <div class="text-sc-text-muted mt-0.5">Nút In chỉ mời mẫu này (và chọn làm mặc định) cho chứng từ khớp điều kiện — vd mẫu phiếu xuất không áp cho phiếu chuyển.</div>
            </div>
            <div class="text-xs">Lề (mm) trên / phải / dưới / trái
              <div class="grid grid-cols-4 gap-1 mt-1">
                <input v-for="m in ['margin_top','margin_right','margin_bottom','margin_left']" :key="m" v-model.number="edit.doc[m]" type="number" min="0" max="50" class="sc-input" :aria-label="m" :disabled="readOnly" />
              </div>
            </div>
          </div>

          <template v-if="!isAdv">
            <fieldset class="border border-sc-border rounded p-3 grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <legend class="text-xs font-semibold px-1">Tiêu đề phiếu</legend>
              <label class="text-xs lg:col-span-2">Tiêu đề<input v-model="edit.doc.title" class="sc-input w-full mt-1" /></label>
              <label class="text-xs lg:col-span-2">Dòng phụ dưới tiêu đề<input v-model="edit.doc.subtitle" class="sc-input w-full mt-1" /></label>
              <label class="text-xs">Mẫu số<input v-model="edit.doc.form_no" class="sc-input w-full mt-1" placeholder="vd 02-VT" /></label>
              <label class="text-xs">Ký hiệu<input v-model="edit.doc.form_symbol" class="sc-input w-full mt-1" /></label>
            </fieldset>
            <fieldset class="border border-sc-border rounded p-3 flex flex-wrap gap-4 text-sm">
              <legend class="text-xs font-semibold px-1">Dòng tiêu đề đơn vị (lấy từ Cấu hình hệ thống)</legend>
              <label v-for="[k, l] in [['show_logo','Logo'],['show_parent_agency','Cơ quan chủ quản'],['show_hospital_name','Tên đơn vị'],['show_address','Địa chỉ'],['show_tax_id','Mã số thuế'],['show_watermark','Hình mờ NHÁP / ĐÃ HỦY (chứng từ có ghi sổ)'],['show_barcode','Mã vạch (Code128)'],['show_ghs','Hình đồ GHS (hóa chất)']]" :key="k" class="flex items-center gap-1">
                <input v-model="edit.doc[k]" type="checkbox" :true-value="1" :false-value="0" /> {{ l }}
              </label>
            </fieldset>

            <fieldset class="border border-sc-border rounded p-3 space-y-2">
              <legend class="text-xs font-semibold px-1">Trường đầu phiếu</legend>
              <div v-for="(f, i) in edit.doc.header_fields" :key="i" class="flex items-center gap-2 text-sm">
                <input v-model="f.label" class="sc-input w-56" :aria-label="'Nhãn ' + f.fieldname" />
                <span class="text-xs text-sc-text-muted flex-1">{{ f.fieldname }}</span>
                <button class="sc-btn-secondary text-xs px-2" aria-label="Lên" @click="move(edit.doc.header_fields, i, -1)">↑</button>
                <button class="sc-btn-secondary text-xs px-2" aria-label="Xuống" @click="move(edit.doc.header_fields, i, 1)">↓</button>
                <button class="sc-btn-secondary text-xs px-2 text-sc-danger" aria-label="Bỏ" @click="edit.doc.header_fields.splice(i, 1)">✕</button>
              </div>
              <div class="flex gap-2">
                <select v-model="addHead" class="sc-input w-72" aria-label="Thêm trường đầu phiếu"><option value="">+ Thêm trường…</option>
                  <option v-for="f in edit.options.header_fields" :key="f.fieldname" :value="f.fieldname">{{ f.label }} ({{ f.fieldname }})</option></select>
                <button class="sc-btn-secondary text-xs" :disabled="!addHead" @click="addHeader">Thêm</button>
              </div>
            </fieldset>

            <fieldset class="border border-sc-border rounded p-3 space-y-2">
              <legend class="text-xs font-semibold px-1">Bảng dòng hàng</legend>
              <label class="text-xs">Bảng<select v-model="edit.doc.item_table" class="sc-input w-72 ml-2"><option value="">(không in bảng)</option>
                <option v-for="t in edit.options.tables" :key="t.fieldname" :value="t.fieldname">{{ t.label }} ({{ t.fieldname }})</option></select></label>
              <div v-for="(c, i) in edit.doc.columns" :key="i" class="flex items-center gap-2 text-sm" :class="c.hidden && 'opacity-50'">
                <label class="flex items-center gap-1 text-xs w-14"><input type="checkbox" :checked="!c.hidden" @change="c.hidden = !$event.target.checked" /> Hiện</label>
                <input v-model="c.label" class="sc-input w-48" :aria-label="'Tiêu đề cột ' + c.fieldname" />
                <input v-model="c.width" class="sc-input w-20" placeholder="vd 20%" title="Số kèm đơn vị %, mm hoặc px (vd 20%, 30mm)" :aria-label="'Độ rộng cột ' + c.fieldname" />
                <span class="text-xs text-sc-text-muted flex-1">{{ c.fieldname === '__idx' ? 'số thứ tự' : c.fieldname }}</span>
                <button class="sc-btn-secondary text-xs px-2" aria-label="Lên" @click="move(edit.doc.columns, i, -1)">↑</button>
                <button class="sc-btn-secondary text-xs px-2" aria-label="Xuống" @click="move(edit.doc.columns, i, 1)">↓</button>
                <button class="sc-btn-secondary text-xs px-2 text-sc-danger" aria-label="Bỏ cột" @click="edit.doc.columns.splice(i, 1)">✕</button>
              </div>
              <div v-if="edit.doc.item_table" class="flex gap-2">
                <select v-model="addCol" class="sc-input w-72" aria-label="Thêm cột"><option value="">+ Thêm cột…</option><option value="__idx">STT</option>
                  <option v-for="f in childFields" :key="f.fieldname" :value="f.fieldname">{{ f.label }} ({{ f.fieldname }})</option></select>
                <button class="sc-btn-secondary text-xs" :disabled="!addCol" @click="addColumn">Thêm</button>
              </div>
              <div class="flex flex-wrap gap-4 text-sm">
                <label class="flex items-center gap-1"><input v-model="edit.doc.show_totals" type="checkbox" :true-value="1" :false-value="0" /> Dòng tổng cộng</label>
                <label class="flex items-center gap-1"><input v-model="edit.doc.show_money_words" type="checkbox" :true-value="1" :false-value="0" /> Số tiền bằng chữ</label>
                <label v-if="edit.doc.show_money_words" class="text-xs">theo trường
                  <select v-model="edit.doc.money_field" class="sc-input w-56 ml-1"><option value="">(tự chọn)</option>
                    <option v-for="f in edit.options.money_fields" :key="f.fieldname" :value="f.fieldname">{{ f.label }}</option></select></label>
              </div>
            </fieldset>

            <fieldset class="border border-sc-border rounded p-3 space-y-2">
              <legend class="text-xs font-semibold px-1">Khối chữ ký</legend>
              <div v-for="(s, i) in edit.doc.signers" :key="i" class="flex items-center gap-2 text-sm">
                <span class="text-xs w-10">Ô {{ i + 1 }}</span>
                <input v-model="s.title" class="sc-input w-56" placeholder="Chức danh" :aria-label="'Chức danh ô ' + (i + 1)" />
                <input v-model="s.name" class="sc-input w-56" placeholder="Tên cố định (để trống = theo Cấu hình)" :aria-label="'Tên người ký ô ' + (i + 1)" />
                <button class="sc-btn-secondary text-xs px-2" aria-label="Sang trái" @click="move(edit.doc.signers, i, -1)">↑</button>
                <button class="sc-btn-secondary text-xs px-2" aria-label="Sang phải" @click="move(edit.doc.signers, i, 1)">↓</button>
                <button class="sc-btn-secondary text-xs px-2 text-sc-danger" aria-label="Bỏ ô ký" @click="edit.doc.signers.splice(i, 1)">✕</button>
              </div>
              <button v-if="edit.doc.signers.length < 6" class="sc-btn-secondary text-xs" @click="edit.doc.signers.push({ title: '', name: '' })">+ Thêm ô chữ ký</button>
              <div class="flex flex-wrap gap-4 text-sm">
                <label class="flex items-center gap-1"><input v-model="edit.doc.show_signer_name" type="checkbox" :true-value="1" :false-value="0" /> In tên người ký (theo Cấu hình hệ thống → Người ký)</label>
                <label class="flex items-center gap-1"><input v-model="edit.doc.show_sign_hint" type="checkbox" :true-value="1" :false-value="0" /> Dòng “(Ký, ghi rõ họ tên)”</label>
                <label class="flex items-center gap-1"><input v-model="edit.doc.show_date_line" type="checkbox" :true-value="1" :false-value="0" /> Dòng “Ngày … tháng … năm …”</label>
              </div>
              <label class="text-xs block">Ghi chú chân trang<textarea v-model="edit.doc.footer_note" rows="2" class="sc-input w-full mt-1"></textarea></label>
            </fieldset>
          </template>

          <template v-else>
            <div class="text-xs text-sc-text-muted">HTML / Jinja ({{ advLines }} dòng). Biến <code>doc</code> là chứng từ; dùng được các hàm <code>sc_print_header()</code>, <code>sc_signer('Thủ kho')</code>, <code>sc_fmt_money()</code>, <code>sc_money_in_words()</code>, <code>sc_fmt_date()</code>, <code>sc_watermark(doc)</code>… Khi lưu, hệ thống chạy thử với một chứng từ thật và báo lỗi kèm số dòng.</div>
            <textarea v-model="edit.doc.html" rows="24" spellcheck="false" class="sc-input w-full font-mono text-xs" :readonly="readOnly" aria-label="HTML Jinja"></textarea>
          </template>

          <div v-if="edit.history?.length" class="text-xs">
            <div class="font-semibold mb-1">Lịch sử sửa</div>
            <ul class="space-y-0.5 max-h-40 overflow-y-auto">
              <li v-for="(h, i) in edit.history" :key="i">{{ fmtTime(h.at) }} — {{ h.by }}<span v-if="h.action" class="text-sc-text-muted"> — {{ h.action }}</span><span v-else-if="h.fields.length" class="text-sc-text-muted"> ({{ h.fields.join(', ') }})</span></li>
            </ul>
          </div>
        </div>

        <div v-if="previewHtml" class="sc-card p-2">
          <div class="flex items-center px-2 pb-2 text-sm"><span class="font-semibold flex-1">Xem trước — {{ sampleName }}</span><button class="sc-btn-secondary text-xs" @click="previewHtml = ''">Đóng</button></div>
          <iframe :srcdoc="previewHtml" sandbox="allow-same-origin" class="w-full bg-white border border-sc-border rounded" style="height: 80vh" title="Xem trước mẫu in"></iframe>
        </div>
      </div>
    </div>
  </div>
</template>
