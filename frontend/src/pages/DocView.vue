<script setup>
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { setPageTitle } from '../router'
import { getDoc, submitDoc, cancelDoc, updateDoc, createDoc, deleteDoc, call, runDocMethod } from '../api'
import { DT, MODULES } from '../modules'
import { FORM_SCHEMAS, QUICK_CREATE } from '../schemas'
import QuickCreateModal from '../components/QuickCreateModal.vue'
import PageHeader from '../components/PageHeader.vue'
import Icon from '../components/Icon.vue'
import ActionPanel from '../components/ActionPanel.vue'
import ApprovalCard from '../components/ApprovalCard.vue'
import PrintMenu from '../components/PrintMenu.vue'
import { schemaFor, ensureSchema } from '../autoSchema'
import { APPROVAL_DOCTYPES } from '../api'
import DocForm from '../components/DocForm.vue'
import RelatedDocs from '../components/RelatedDocs.vue'
import FefoPickGuide from '../components/FefoPickGuide.vue'
import WarehouseStockPanel from '../components/WarehouseStockPanel.vue'
import FetchUpstream from '../components/FetchUpstream.vue'
import RecallRecoveryPanel from '../components/RecallRecoveryPanel.vue'
import ReceiptDocsPanel from '../components/ReceiptDocsPanel.vue'
import CountEntryPanel from '../components/CountEntryPanel.vue'
import ScanBox from '../components/ScanBox.vue'
import IcsSummaryPanel from '../components/IcsSummaryPanel.vue'
import IrScopePanel from '../components/IrScopePanel.vue'
import RouteGuidePanel from '../components/RouteGuidePanel.vue'
import BarcodeDisplay from '../components/BarcodeDisplay.vue'
import FrameworkContractDetail from '../components/FrameworkContractDetail.vue'
import DetailViewGeneric from '../components/DetailViewGeneric.vue'
import { DETAIL_CONFIGS, wasReturned } from '../detail-configs'
import { useToastStore } from '../stores/toast'
import { useAuthStore } from '../stores/auth'
import { askConfirm } from '../stores/confirm'
import { fmtDate, fmtDateTime, fmtNumber, fmtQty, today, LINK_NAME_FIELD, userFullName, userFullNames } from '../utils'
import { statusLabel, isSubmittable, SUBMIT_LABELS, submitLabel, DR_STATUS_LABEL } from '../modules'
import { bhytOn, stripBhytSchema } from '../features'
import { useAccessStore } from '../stores/access'
import { fieldLabel } from '../i18n'
import PeekLink from '../components/PeekLink.vue'  // UX-LINKPEEK
import { ensureLinkMeta, linkTarget, canPeek, linkLabel } from '../linkPeek'

const route = useRoute()
const router = useRouter()
const toast = useToastStore()

const doctype = computed(() => decodeURIComponent(route.params.dt))
const name = computed(() => decodeURIComponent(route.params.name))
const cfg = computed(() => DT[doctype.value])
const _access = useAccessStore()
// F01-BR05: bệnh viện không BHYT → bỏ trường BHYT
watch(doctype, ensureSchema, { immediate: true })
// UX-V25-01: nút theo quyền LÀM của vai trò (doctype không theo dõi quyền → không ẩn, máy chủ vẫn chặn)
const can = (p) => !_access.doctypes?.[doctype.value] || _access.canDoctype(doctype.value, p)
const schema = computed(() => bhytOn(_access) ? schemaFor(doctype.value) : stripBhytSchema(schemaFor(doctype.value)))
const isNew = computed(() => name.value === 'new')

const doc = ref(null)
const loading = ref(false)
const loadError = ref('')  // UX-P06: hiện ngay trong khung thay cho "Không tìm thấy SC …"
const saving = ref(false)
const editing = ref(false)
// L16: theo dõi thay đổi chưa lưu — chỉ hiện "Gửi duyệt" khi đã Lưu (sạch).
const dirty = ref(false)
watch(() => doc.value, () => { dirty.value = true })
const savedQiStatus = ref('')  // UX-V92-01: khóa phiếu KCS theo kết quả ĐÃ LƯU, không theo ô đang chọn
async function markClean() { await nextTick(); dirty.value = false; savedQiStatus.value = doc.value?.overall_status || '' }
const batchItemName = ref('')   // tên vật tư của lô (fetch để in lên nhãn)
const docFormRef = ref(null)  // expose validate() từ DocForm để highlight field thiếu

const LINK_PENDING_KEY = 'sc-link-create-pending'
const LINK_RESULT_KEY  = 'sc-link-create-result'

// CR-03: state cho modal "Tạo nhanh" (không rời trang).
// target xác định nơi điền kết quả: top-level field hoặc dòng child.
const quickCreate = ref(null)  // { doctype, prefill, target: { childField?, rowIdx?, fieldName } }

async function load(opts) {
  const quiet = opts?.quiet === true
  if (isNew.value) {
    // Init empty doc with defaults; childtable empty array
    doc.value = { doctype: doctype.value, docstatus: 0 }
    if (schema.value?.items) {
      // Seed dòng mặc định nếu schema khai báo (vd QC: hiện sẵn 5 dòng tiêu chí trống)
      const dr = schema.value.items.defaultRows
      doc.value[schema.value.items.field] = Array.isArray(dr) ? dr.map(r => ({ ...r })) : []
    }
    editing.value = true
    // Nếu đang trong vòng round-trip "+ Tạo mới Link" → prefill từ doc gốc
    try {
      const pending = JSON.parse(sessionStorage.getItem(LINK_PENDING_KEY) || 'null')
      if (pending && pending.newDoctype === doctype.value && pending.prefill) {
        doc.value = { ...doc.value, ...pending.prefill }
      }
    } catch (e) {}
    // Prefill từ query (?council_type=Kiểm nhập) — chỉ trường thường, không ghi đè trường hệ thống
    for (const [k, v] of Object.entries(route.query || {})) {
      if (/^[a-z][a-z0-9_]*$/.test(k) && !['name', 'owner', 'docstatus', 'doctype', 'from_po'].includes(k) && typeof v === 'string') doc.value[k] = v
    }
    // U-11: phiếu nhập từ đơn mua — điền form, chưa lưu
    if (doctype.value === 'SC Purchase Receipt' && route.query.from_po) {
      try {
        const d = await call('supplycore.supplycore.doctype.sc_purchase_order.sc_purchase_order.pr_draft_from_po', { po_name: route.query.from_po })
        doc.value = { ...doc.value, ...d, doctype: doctype.value, docstatus: 0 }
        toast.success(`Đã điền ${(d.items || []).length} dòng từ đơn ${route.query.from_po} — kiểm tra rồi bấm Lưu`)
      } catch (e) { toast.error(e.message) }
    }
    return
  }
  // UX-V76-01: tải lại ngầm (khung con báo đã đổi) — không thay trang bằng "Đang tải..." để khung đang gõ không bị gỡ ra
  if (!quiet) loading.value = true
  loadError.value = ''
  try {
    doc.value = await getDoc(doctype.value, name.value)
    // QC nháp (docstatus 0) chưa có dòng tiêu chí → seed sẵn 5 dòng mẫu trống để KCS điền.
    // Chỉ áp dụng cho bản nháp & khi bảng đang rỗng (không chèn vào phiếu đã chốt/đã có dòng).
    {
      const sItems = schema.value?.items
      const dr = sItems?.defaultRows
      if (Array.isArray(dr) && doc.value?.docstatus === 0
          && (!doc.value[sItems.field] || doc.value[sItems.field].length === 0)) {
        doc.value[sItems.field] = dr.map(r => ({ ...r }))
      }
    }
    // Lô: lấy tên vật tư (item_name) để in lên nhãn 50×30mm
    batchItemName.value = ''
    if (doctype.value === 'SC Batch' && doc.value?.item) {
      try {
        const r = await call('frappe.client.get_value', {
          doctype: 'SC Item', filters: { name: doc.value.item }, fieldname: 'item_name',
        })
        batchItemName.value = r?.item_name || ''
      } catch (e) {}
    }
    // UX-R8-G3-05: chứng từ đã chuyển KTT ghi sổ lùi ngày → khóa sửa (trừ KTT), ẩn nút Ghi sổ, cho người lập "Rút lại"
    bdStatus.value = null
    if (doc.value?.docstatus === 0 && BACKDATE_DOCTYPES.includes(doctype.value)) {
      try { bdStatus.value = await call('supplycore.utils.backdate_post.backdate_status', { doctype: doctype.value, name: name.value }) } catch (e) {}
    }
    // Auto-edit khi draft → user khỏi phải bấm "Sửa"
    // Trừ khi đã duyệt 3-tier (approval_stage=Approved) → khoá sửa
    editing.value = doc.value.docstatus === 0
      && !bdPending.value
      && !isApprovalLocked(doc.value)
      && (!lockedForReviewer(doc.value) || !!postApprovalFields.value)
      && !!schema.value
      // UX-R10-G3-07: HĐĐT đã tạo hóa đơn mua / đã từ chối — không còn gì để sửa, không hiện nút Lưu
      && !(doctype.value === 'SC E-Invoice Inbox' && ['Đã tạo hóa đơn', 'Từ chối'].includes(doc.value.status))
    // Nếu vừa quay lại từ Tạo mới Link → patch field bằng record vừa tạo
    try {
      const result = JSON.parse(sessionStorage.getItem(LINK_RESULT_KEY) || 'null')
      if (result && result.returnPath && route.fullPath.startsWith(result.returnPath.split('?')[0])) {
        sessionStorage.removeItem(LINK_RESULT_KEY)
        doc.value = { ...doc.value, [result.field]: result.newName }
        editing.value = true
        toast.success(`Đã chọn ${result.field}: ${result.newName}`)
      }
    } catch (e) {}
    await markClean()
  } catch (e) {
    loadError.value = e.message || ''
    doc.value = null
  } finally {
    loading.value = false
  }
}

// Đặt lại form (chỉ ở chế độ tạo mới): xoá hết dữ liệu user nhập, đưa phiếu về
// trạng thái mới tinh (áp lại default như today). Dùng để chọn lại HĐ khung/NCC
// khi PO đã bị khoá theo framework_contract.
async function resetForm() {
  if (!isNew.value) return
  const filled = Object.keys(doc.value || {}).filter(
    k => !['doctype', 'docstatus'].includes(k)
      && doc.value[k] != null && doc.value[k] !== ''
      && !(Array.isArray(doc.value[k]) && doc.value[k].length === 0)
  )
  if (filled.length && !(await askConfirm({ title: 'Đặt lại phiếu?', message: 'Mọi thông tin đã nhập sẽ bị xóa về trắng.', confirmText: 'Đặt lại', danger: true }))) return
  const fresh = { doctype: doctype.value, docstatus: 0 }
  if (schema.value?.items) fresh[schema.value.items.field] = []
  for (const sec of (schema.value?.sections || [])) {
    for (const f of (sec.fields || [])) {
      if (f.default !== undefined) fresh[f.name] = f.default === 'today' ? today() : f.default === 'nextYear' ? new Date().getFullYear() + 1 : f.default === 'myDepartment' ? ((_access.scope?.departments || []).length === 1 ? _access.scope.departments[0] : undefined) : f.default
    }
  }
  doc.value = fresh
  try { sessionStorage.removeItem(LINK_PENDING_KEY) } catch (e) {}
  toast.success('Đã đặt lại phiếu')
}

// Khi user bấm "+ Tạo mới" trên Link field → lưu state rồi navigate sang form new
// payload có thể là { field, search } (từ LinkAutocomplete khi không có kết quả)
async function onCreateNewLink(payload) {
  const field = payload?.field || payload
  const searchText = payload?.search || ''
  if (!field?.linkTo) return

  // CR-03: nếu doctype hỗ trợ quick-create → mở MODAL ngay (không rời trang).
  const qc = QUICK_CREATE[field.linkTo]
  if (qc) {
    const prefill = {}
    if (searchText && qc.prefillField) prefill[qc.prefillField] = searchText
    if (qc.rowPrefill && payload?.childField != null) {  // UX-V40-03: lấy giá trị từ dòng đang nhập (vd vật tư của lô)
      const row = (doc.value?.[payload.childField] || [])[payload.rowIdx] || {}
      for (const [k, src] of Object.entries(qc.rowPrefill)) if (row[src]) prefill[k] = row[src]
    }
    quickCreate.value = {
      doctype: field.linkTo,
      prefill,
      target: (payload && payload.childField != null)
        ? { childField: payload.childField, rowIdx: payload.rowIdx, fieldName: field.name }
        : { fieldName: field.name },
    }
    return
  }

  // Fallback (doctype chưa hỗ trợ quick-create, vd SC Batch): điều hướng + prefill cũ.
  const prefill = {}
  // UX-004: pre-fill tên/mã từ text user đã gõ trong dropdown search.
  // Map per-doctype field name chính (vd Item Group dùng group_name).
  const NAME_FIELD = {
    'SC Item Group': 'group_name', 'SC UOM': 'uom_name', 'SC Supplier': 'supplier_name',
    'SC Warehouse': 'warehouse_name', 'SC Department': 'department_name',
    'SC Item': 'item_name',
    'SC GL Account': 'account_name',
  }
  if (searchText && NAME_FIELD[field.linkTo]) {
    prefill[NAME_FIELD[field.linkTo]] = searchText
  }
  // QI → SC Batch: prefill item, supplier (fetch từ PR nếu chưa có trên doc)
  if (doctype.value === 'SC Quality Inspection' && field.name === 'batch') {
    if (doc.value?.item) prefill.item = doc.value.item
    let supplier = doc.value?.supplier
    if (!supplier && doc.value?.purchase_receipt) {
      try {
        const res = await call('frappe.client.get_value', {
          doctype: 'SC Purchase Receipt',
          filters: { name: doc.value.purchase_receipt },
          fieldname: 'supplier',
        })
        supplier = res?.supplier
      } catch (e) {}
    }
    if (supplier) prefill.supplier = supplier
  }
  // PR rows / Stock Entry rows có thể mở rộng sau
  sessionStorage.setItem(LINK_PENDING_KEY, JSON.stringify({
    returnPath: route.fullPath,
    field: field.name,
    newDoctype: field.linkTo,
    prefill,
  }))
  router.push(`/doc/${encodeURIComponent(field.linkTo)}/new`)
}

// CR-03: bản ghi vừa tạo nhanh → tự điền vào đúng trường (top-level hoặc dòng
// child) + tự điền các cột phụ fetchFrom (vd item_name, supplier_name) ngay từ
// doc vừa tạo (đã có đủ field), không cần round-trip thêm.
function onQuickCreated({ name, doc: created }) {
  const qc = quickCreate.value
  quickCreate.value = null
  if (!qc || !name || !doc.value) return
  const t = qc.target
  if (t.childField != null) {
    // Child: cột nào có fetchFrom.source === field vừa set → lấy target_field từ doc mới
    const cols = schema.value?.items?.columns || []
    const companions = {}
    for (const c of cols) {
      if (c.fetchFrom && c.fetchFrom.source === t.fieldName) {
        const v = created?.[c.fetchFrom.target_field]
        if (v != null) companions[c.name] = v
      }
    }
    const arr = Array.isArray(doc.value[t.childField]) ? [...doc.value[t.childField]] : []
    if (arr[t.rowIdx]) {
      arr[t.rowIdx] = { ...arr[t.rowIdx], [t.fieldName]: name, ...companions }
      doc.value = { ...doc.value, [t.childField]: arr }
    }
  } else {
    // Top-level: field vừa set tự khai fetchFrom → set doc[target_field]
    const companions = {}
    const f = findHeaderField(t.fieldName)
    if (f?.fetchFrom) {
      const v = created?.[f.fetchFrom.target_field]
      if (v != null) companions[f.fetchFrom.target_field] = v
    }
    doc.value = { ...doc.value, [t.fieldName]: name, ...companions }
  }
}

function findHeaderField(fieldName) {
  for (const sec of (schema.value?.sections || [])) {
    for (const f of (sec.fields || [])) {
      if (f.name === fieldName) return f
    }
  }
  return null
}

watch(() => route.fullPath, load)
onMounted(load)

// Merge data từ FetchUpstream → đè header field + replace items
function onUpstreamMerge({ header, items, source }) {
  if (!doc.value) return
  const next = { ...doc.value, ...(header || {}) }
  // Child table: nếu schema có items field → set; nếu form chưa có items array → init
  const itemsField = schema.value?.items?.field || 'items'
  if (Array.isArray(items) && items.length) {
    const existing = Array.isArray(next[itemsField]) ? next[itemsField] : []
    // Nếu user đã thêm vài dòng → append; nếu rỗng → thay
    if (existing.filter(r => r && Object.keys(r).length > 1).length === 0) {
      next[itemsField] = items
    } else {
      next[itemsField] = [...existing, ...items]
    }
  }
  // Lưu meta source để hiển thị badge
  if (source?.name) {
    next._upstream_source = `${source.doctype} ${source.name}`
  }
  doc.value = next
}

// WarehouseStockPanel (TR / SE): điền các dòng tồn kho đã tích → bảng chi tiết
async function onStockFill(picked) {
  if (!doc.value || !Array.isArray(picked) || !picked.length) return
  const itemsField = schema.value?.items?.field || 'items'
  // TR dùng requested_qty, SE dùng qty
  const qtyField = doctype.value === 'SC Transfer Request' ? 'requested_qty' : 'qty'
  const items = Array.isArray(doc.value[itemsField]) ? [...doc.value[itemsField]] : []
  const seen = new Set(items.map(r => `${r.item}|${r.batch || ''}`))

  // ĐVT theo vật tư — ưu tiên uom panel trả về; thiếu thì tra SC Item.uom
  const uomMap = {}
  const needUom = [...new Set(picked.filter(r => !r.uom && r.item).map(r => r.item))]
  await Promise.all(needUom.map(async (it) => {
    try {
      const d = await call('frappe.client.get_value', {
        doctype: 'SC Item', filters: { name: it }, fieldname: 'uom',
      })
      uomMap[it] = d?.uom || null
    } catch (e) { uomMap[it] = null }
  }))

  let added = 0
  for (const r of picked) {
    const k = `${r.item}|${r.batch || ''}`
    if (seen.has(k)) continue   // bỏ qua dòng item+lô đã có
    seen.add(k)
    const row = {
      item: r.item,
      uom: r.uom || uomMap[r.item] || null,   // ĐVT theo vật tư
      batch: r.batch || null,
    }
    row[qtyField] = null   // UX-R05: để trống — người dùng nhập SL cần chuyển (bảng ghi tồn ở cột bên cạnh)
    row.available_at_source = r.qty
    items.push(row)
    added++
  }
  doc.value = { ...doc.value, [itemsField]: items }
  if (added) toast.success(`Đã điền ${added} dòng vào bảng chi tiết`)
  else toast.warning('Các dòng đã chọn đã có trong bảng chi tiết')
}

// UX-S02: phiếu trả NCC không gọi là "Phiếu nhập"
// UX-V10-04: MultiLink để trống có nghĩa riêng (vd khóa kỳ: để trống = tất cả kho)
function submitConfirmText() {
  const d = doc.value || {}
  if (doctype.value === 'SC Period Closing') {  // UX-V10-04: nói rõ khóa gì
    const whs = (d.warehouses || []).map(r => r.warehouse).filter(Boolean)
    return `Khóa kỳ ${fmtDate(d.from_date)} – ${fmtDate(d.to_date)} cho ${whs.length ? whs.length + ' kho (' + whs.join(', ') + ')' : 'TẤT CẢ kho'}. `
      + 'Mọi chứng từ kho và bút toán có ngày trong kỳ sẽ bị chặn ghi, sửa, hủy cho tới khi Kế toán trưởng mở lại kỳ (có lý do).'
  }
  // UX-V75-03: chứng từ không hủy theo thiết kế — nói đúng
  if (NO_CANCEL.includes(doctype.value)) return 'Sau bước này chứng từ có hiệu lực, không sửa và không hủy được — kiểm kỹ trước khi ghi sổ.'
  return 'Sau bước này chứng từ có hiệu lực và không sửa được; muốn đổi phải Hủy chứng từ.'
}
function emptyTextOf(key) {
  for (const sec of schema.value?.sections || []) for (const f of sec.fields || []) if (f.name === key && f.emptyText) return f.emptyText
  return ''
}
const docLabel = computed(() => (doctype.value === 'SC Purchase Receipt' && doc.value?.is_return) ? 'Phiếu trả NCC' : cfg.value?.label)
// UX-S02: tiêu đề tab theo loại thực của chứng từ (phiếu trả NCC thay vì "Phiếu nhập")
watch(() => [doc.value?.name, docLabel.value], ([n, l]) => { if (n && l && name.value !== 'new') setPageTitle(`${n} — ${l}`) })

const BUSINESS_STATUS_DT = new Set(['SC Dispensing Request', 'SC Award Decision', 'Framework Contract', 'SC Consumption Norm', 'SC Tender Plan',  // UX-V70-11
  'SC Contract Amendment', 'SC Department Forecast', 'SC Forecast Consolidation',
  'SC Supplier Reconciliation'])  // UX-R10-G3-09: biên bản đối chiếu đã chốt hiện "Đã chốt", không "Đã ghi sổ"
const statusBadge = computed(() => {
  if (!doc.value) return null
  const ds = doc.value.docstatus
  // U-03: "Đã gửi" chỉ dùng cho việc gửi đơn tới NCC
  if (ds === 1 && doctype.value === 'SC Purchase Order') {
    // UX-R9-G4-06: theo trạng thái thực — đã nhận một phần / đủ / đã đóng; "chưa gửi NCC" chỉ khi Đã duyệt và chưa gửi
    const st = doc.value.status
    if (st === 'Received') return { text: 'Đã nhận đủ', cls: 'sc-badge-success' }
    if (st === 'Partially Received') return { text: 'Nhận một phần', cls: 'sc-badge-warning' }
    if (st === 'Closed') return { text: 'Đã đóng', cls: 'sc-badge-info' }
    if (st === 'Sent to Supplier' || doc.value.sent_to_supplier_at) return { text: 'Đã gửi NCC', cls: 'sc-badge-success' }
    return { text: 'Đã duyệt — chưa gửi NCC', cls: 'sc-badge-info' }
  }
  // UX-V14-09: chứng từ có trạng thái nghiệp vụ riêng (Đã ghi nhận, Đang hiệu lực, Hiệu lực…) — dùng luôn, không "Đã ghi sổ"
  if (ds === 1 && doctype.value === 'Framework Contract' && doc.value.status === 'Active') return { text: 'Đang hiệu lực', cls: 'sc-badge-success' }
  // UX-R7-G1-02: Yêu cầu cấp phát — nhãn trạng thái riêng (Issued = Đã cấp đủ, Dispensed = Đã cấp cho người bệnh)
  if (ds === 1 && doctype.value === 'SC Dispensing Request' && DR_STATUS_LABEL[doc.value.status])
    return { text: DR_STATUS_LABEL[doc.value.status], cls: doc.value.status === 'Partially Issued' ? 'sc-badge-warning' : 'sc-badge-success' }
  if (ds === 1 && BUSINESS_STATUS_DT.has(doctype.value) && doc.value.status) return { text: statusLabel(doc.value.status, 'status'), cls: 'sc-badge-success' }
  // UX-R11-G3-05: khóa kỳ — nhãn theo trạng thái khóa (Đã khóa / Đã mở lại), không "Đã ghi sổ"
  if (ds === 1 && doctype.value === 'SC Period Closing') {
    const st = doc.value.status
    if (st === 'Mở lại') return { text: 'Đã mở lại', cls: 'sc-badge-warning' }
    if (st === 'Đã khóa') return { text: 'Đã khóa', cls: 'sc-badge-critical' }
    if (st) return { text: statusLabel(st, 'status') || st, cls: 'sc-badge-neutral' }
  }
  // UX-V23-04: Yêu cầu vật tư duyệt sau khi gửi — hiện trạng thái duyệt, không "Đã ghi sổ"
  if (ds === 1 && doctype.value === 'SC Material Request') {
    const a = doc.value.approval_status
    if (a === 'Chờ duyệt') return { text: 'Chờ duyệt', cls: 'sc-badge-warning' }
    if (a === 'Từ chối') return { text: 'Bị từ chối', cls: 'sc-badge-critical' }
    return { text: statusLabel(doc.value.status, 'status'), cls: 'sc-badge-success' }
  }
  // UX-V39-05: đề nghị hủy — tránh trùng chữ "Đã hủy" giữa tiêu hủy hàng và hủy chứng từ
  if (doctype.value === 'SC Disposal Request' && ds === 1)
    return { text: doc.value.status === 'Đã hủy' ? 'Đã tiêu hủy' : (doc.value.status || 'Đã ghi sổ'), cls: 'sc-badge-success' }
  // UX-V40-04: yêu cầu chuyển kho — hiện đúng bước (Đã duyệt / Đang chuyển / Đã nhận / Nhận có chênh lệch)
  if (doctype.value === 'SC Transfer Request' && ds === 1) {
    const rs = doc.value.sc_receive_status
    if (rs && rs !== 'Chờ nhận') return { text: rs, cls: rs === 'Đã nhận đủ' ? 'sc-badge-success' : 'sc-badge-warning' }
    return { text: statusLabel(doc.value.status, 'status') || 'Đã duyệt', cls: 'sc-badge-info' }
  }
  // UX-V45-06: báo giá / so sánh báo giá đã duyệt — không phải "ghi sổ"
  // UX-V52-06: giấy báo nợ (trả hàng NCC) là khoản giảm công nợ, không phải "Đã thanh toán"
  if (doctype.value === 'SC Purchase Invoice' && doc.value.is_debit_note && doc.value.docstatus === 1)
    return { text: 'Giảm công nợ', cls: 'sc-badge-info' }
  // UX-V59-06: phiếu đếm thuộc đợt — ghi sổ khi chốt đếm, chưa phải điều chỉnh kho
  if (ds === 1 && doctype.value === 'SC Inventory Count Sheet' && doc.value.campaign && doc.value.status !== 'Reconciled')
    return { text: 'Đã chốt đếm', cls: 'sc-badge-info' }
  if (ds === 1 && doctype.value === 'SC Supplier Quotation') return { text: statusLabel(doc.value.status, 'status') || 'Đã duyệt', cls: 'sc-badge-success' }
  if (ds === 1 && doctype.value === 'SC Quotation Comparison') return { text: 'Đã chọn báo giá', cls: 'sc-badge-success' }
  // UX-V62-05: vật tư ngừng sử dụng
  if (doctype.value === 'SC Item' && doc.value.is_discontinued)
    return { text: `Ngừng sử dụng${doc.value.discontinue_from ? ' từ ' + doc.value.discontinue_from.split('-').reverse().join('/') : ''}`, cls: 'sc-badge-critical' }
  // UX-V62-09: đề nghị mã kết thúc — hiện kết quả (Từ chối / Đã duyệt / Dùng mã hiện có)
  if (ds === 1 && doctype.value === 'SC Item Request' && doc.value.status)
    return { text: doc.value.status, cls: /Từ chối|Không/.test(doc.value.status) ? 'sc-badge-critical' : 'sc-badge-success' }
  if (ds === 1) return { text: 'Đã ghi sổ', cls: 'sc-badge-success' }
  if (ds === 2) return { text: doctype.value === 'SC Disposal Request' ? 'Hủy chứng từ' : 'Đã hủy', cls: 'sc-badge-critical' }
  // UX-V34-15: đợt kiểm kê đang chạy — hiện giai đoạn (Đang đếm, Đếm lại, Chờ ký biên bản…) thay cho "Nháp"
  if (doctype.value === 'SC Stock Count Campaign' && doc.value.status && doc.value.status !== 'Lập kế hoạch'
      && (doc.value.approval_status || 'Nháp') === 'Nháp')
    return { text: doc.value.status, cls: doc.value.status === 'Đã hủy' ? 'sc-badge-critical' : 'sc-badge-info' }
  // UX-V48-04: báo giá nháp quá hạn hiệu lực
  if (doctype.value === 'SC Supplier Quotation' && doc.value.status === 'Hết hạn') return { text: 'Hết hạn', cls: 'sc-badge-critical' }
  // UX-P03: chứng từ đã trình duyệt không còn là "Nháp"
  if (usesApproval.value && doc.value.approval_status === 'Chờ duyệt') return { text: 'Chờ duyệt', cls: 'sc-badge-warning' }
  if (usesApproval.value && doc.value.approval_status === 'Đã duyệt') return { text: `Đã duyệt — chờ ${submitLabel(doctype.value).toLowerCase().replace(/\bncc\b/g, "NCC")}`, cls: 'sc-badge-info' }
  if (usesApproval.value && doc.value.approval_status === 'Từ chối')  // UX-R10-G3-12: trả lại người lập ≠ bị bác
    return wasReturned(doc.value) ? { text: 'Đã trả lại để sửa', cls: 'sc-badge-warning' } : { text: 'Bị từ chối', cls: 'sc-badge-critical' }
  // Chứng từ duyệt theo trạng thái riêng (vd dự trù khoa "Đã gửi phòng VT") — hiện trạng thái thay cho "Nháp"
  if (!usesApproval.value && doc.value.status && !['Nháp', 'Draft'].includes(doc.value.status))
    return { text: statusLabel(doc.value.status, 'status'), cls: 'sc-badge-info' }
  // UX-V11-07: danh mục (NCC, vật tư…) không có "nháp" — NCC hiện trạng thái phê duyệt
  if (!isSubmittable(doctype.value) && !usesApproval.value) {
    const st = doc.value.sc_supplier_status
    if (!st) return null
    return { text: st, cls: st === 'Đã duyệt' ? 'sc-badge-success' : ['Tạm ngừng', 'Ngừng'].includes(st) ? 'sc-badge-critical' : 'sc-badge-warning' }
  }
  return { text: 'Nháp', cls: 'sc-badge-neutral' }
})

// Tài liệu đã qua 3-tier (stage=Approved) thì khoá sửa — chỉ submit hoặc reject
// UX-P03: chứng từ đang chờ duyệt — người khác (người duyệt) chỉ xem; người lập sửa thì trình lại từ bậc 1 (F03-E4)
const auth = useAuthStore()
function lockedForReviewer(d) {
  // UX-W04: đã duyệt chờ ghi sổ cũng khóa với người không phải người lập (server chặn sửa/xóa như khi chờ duyệt)
  // UX-V15-02: người lập cũng khóa — muốn sửa thì "Rút lại để sửa" ở khối Phê duyệt
  if (!d) return false
  // UX-V28-04: biên bản kiểm nhập đã gửi hội đồng — khóa sửa / xóa
  if (doctype.value === 'SC Receiving Inspection Record' && d.status === 'Chờ xác nhận hội đồng') return true
  // UX-V74-06: dự trù khoa đã gửi phòng VT — khoa chỉ xem (server cũng chặn "khoa không sửa")
  if (doctype.value === 'SC Department Forecast' && ['Đã gửi phòng VT', 'Đã điều chỉnh'].includes(d.status)
      && auth.user?.name !== 'Administrator'
      && !(auth.user?.roles || []).some(x => ['SupplyCore Manager', 'SupplyCore Purchaser', 'Purchase Officer', 'System Manager'].includes(x.role || x))) return true
  // UX-V31-03: gói thầu đã qua bước Dự kiến — căn cứ chấm thầu khóa, không xóa (tiến độ cập nhật bằng các nút hành động)
  if (doctype.value === 'SC Tender Package' && d.status && d.status !== 'Dự kiến') return true
  // UX-V43-09: gói thuộc kế hoạch đã hủy — chỉ xem (lập kế hoạch mới / bản sửa đổi để dùng lại)
  if (doctype.value === 'SC Tender Package' && d.sc_plan_cancelled) return true
  // UX-V48-02: cảnh báo không sửa tay — thao tác qua nút; chỉ quản trị sửa được cảnh báo chưa xử lý
  if (doctype.value === 'SC Alert') {
    const rs = (auth.user?.roles || []).map(x => x.role || x)
    if (d.resolved || !(auth.user?.name === 'Administrator' || rs.includes('System Manager'))) return true
  }
  // UX-R7-G2-04: phiếu điều chỉnh tồn đã gửi duyệt — người lập / người khác chỉ xem (server khóa dòng); người duyệt
  // vẫn mở form để ghi chú điều tra rồi ghi sổ
  // UX-R8-G2-07: khóa với MỌI người (kể cả người duyệt) — người duyệt khác người lập chỉ sửa ghi chú điều tra (srReviewFields)
  if (doctype.value === 'SC Stock Reconciliation' && d.status === 'Review Requested' && (d.docstatus ?? 0) === 0
      && auth.user?.name !== 'Administrator') return true
  // UX-V48-06: đợt / phiếu kiểm kê đã hủy — chỉ xem
  if (['SC Stock Count Campaign', 'SC Inventory Count Sheet'].includes(doctype.value) && ['Đã hủy', 'Cancelled'].includes(d.status)) return true
  if (!APPROVAL_DOCTYPES.includes(doctype.value)) return false
  if (['Chờ duyệt', 'Đã duyệt'].includes(d.approval_status)) return true
  // UX-V28-01: bị từ chối — chỉ người lập sửa / xóa / trình lại
  const me = auth.user?.name
  const roles = (auth.user?.roles || []).map(x => x.role || x)
  return d.approval_status === 'Từ chối' && me !== d.owner && me !== 'Administrator' && !roles.includes('System Manager')
}
// UX-R5-G3-05: phiếu chi nháp — chỉ người lập, Kế toán trưởng hoặc quản trị thấy nút Xóa nháp (khớp kiểm on_trash)
function peDeleteOk(d) {
  if (doctype.value !== 'SC Payment Entry') return true
  const me = auth.user?.name
  const roles = (auth.user?.roles || []).map(x => x.role || x)
  return me === d.owner || me === 'Administrator' || roles.includes('SupplyCore Chief Accountant') || roles.includes('System Manager')
}
// UX-V34-01: đã duyệt, chưa ghi sổ — chỉ mở các trường bước thực hiện (vd hồ sơ hội đồng hủy), phần còn lại khóa
const POST_APPROVAL_FIELDS = {
  'SC Disposal Request': ['council', 'disposal_date', 'disposal_location', 'waste_manifest_no', 'council_minutes', 'onsite_permit', 'disposal_vendor'],
}
// UX-R8-G2-07: phiếu điều chỉnh tồn đã gửi duyệt — người duyệt (khác người lập, vai duyệt) chỉ ghi chú điều tra; người lập chỉ xem
const SR_REVIEWER_ROLES = ['SupplyCore Manager', 'SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager']
const srReviewer = computed(() => {
  const d = doc.value
  if (!d || doctype.value !== 'SC Stock Reconciliation' || d.status !== 'Review Requested' || (d.docstatus ?? 0) !== 0) return false
  const me = auth.user?.name
  const rs = (auth.user?.roles || []).map(x => x.role || x)
  return me !== d.owner && SR_REVIEWER_ROLES.some(r => rs.includes(r))
})
// UX-R8-G2-07: người lập phiếu điều chỉnh tồn không tự ghi sổ (luật tách quyền Q5, server cũng chặn) → không hiện nút Ghi sổ
const srOwnPost = computed(() => doctype.value === 'SC Stock Reconciliation' && !!doc.value
  && doc.value.owner === auth.user?.name && auth.user?.name !== 'Administrator')
const postApprovalFields = computed(() => {
  const d = doc.value
  if (srReviewer.value && can('write')) return ['investigation_notes']
  if (!d || d.docstatus !== 0 || d.approval_status !== 'Đã duyệt' || !can('write')) return null
  return POST_APPROVAL_FIELDS[doctype.value] || null
})
function isApprovalLocked(d) {
  if (!d) return false
  if (d.approval_stage === 'Approved' && (d.docstatus ?? 0) === 0) return true
  return false
}
const approvalLocked = computed(() => isApprovalLocked(doc.value))
// UX-R8-G3-05: trạng thái "Chờ KTT ghi sổ lùi ngày" (backdate_status) — chỉ khóa với người không phải KTT
const BACKDATE_DOCTYPES = ['SC Purchase Receipt', 'SC Stock Entry', 'SC Stock Reconciliation', 'SC Patient Dispensing', 'SC Disposal Request', 'SC Payment Entry']
const bdStatus = ref(null)
const bdPending = computed(() => !!bdStatus.value?.pending && !bdStatus.value?.is_ktt)
const apprInfo = ref(null)  // UX-R10-G3-06: trạng thái khối Phê duyệt (để không trùng nút "Rút lại để sửa")
async function withdrawBackdate() {
  if (!(await askConfirm({ title: `Rút lại ${doc.value.name}?`, message: 'Rút lại yêu cầu Kế toán trưởng ghi sổ lùi ngày để sửa chứng từ. Sửa xong bấm Ghi sổ để chuyển Kế toán trưởng lại.', confirmText: 'Rút lại' }))) return
  saving.value = true
  try {
    await call('supplycore.utils.backdate_post.withdraw_backdate_request', { doctype: doctype.value, name: name.value })
    toast.success(`Đã rút lại yêu cầu ghi sổ lùi ngày ${doc.value.name}`)
    await load()
  } catch (e) { toast.error(e.message) } finally { saving.value = false }
}
// UX-V84-02: phiếu KCS đã kết luận (hoặc đã có biên bản ký) → chỉ đọc, ẩn Lưu / Xóa
const qiLocked = computed(() => doctype.value === 'SC Quality Inspection' && !!doc.value &&
  ['Accepted', 'Rejected', 'Conditional'].includes(savedQiStatus.value) && !isNew.value)
// F03: chứng từ dùng bộ máy duyệt — nút Submit chỉ hiện khi đã duyệt (Trình/Duyệt ở khối Phê duyệt)
const usesApproval = computed(() => APPROVAL_DOCTYPES.includes(doctype.value))

// === Lịch sử sửa (Version diffs) ===
const editLog = ref([])
const editLogLoading = ref(false)
const editLogExpanded = ref(false)          // section thu gọn mặc định
const expandedVersions = ref(new Set())     // các log entry đang mở chi tiết
const editLogLoaded = ref(false)

async function loadEditLog() {
  if (isNew.value || !doc.value?.name) return
  editLogLoading.value = true
  try {
    editLog.value = await call('supplycore.api.frontend.get_doc_versions', {
      doctype: doctype.value, name: doc.value.name, limit: 50,
    }) || []
    editLogLoaded.value = true
  } catch (e) { editLog.value = [] }
  finally { editLogLoading.value = false }
}
// Reset khi đổi doc — chỉ tải log khi user mở section (lazy)
watch(() => doc.value?.name, () => {
  editLog.value = []
  editLogLoaded.value = false
  editLogExpanded.value = false
  expandedVersions.value = new Set()
})

function toggleEditLog() {
  editLogExpanded.value = !editLogExpanded.value
  if (editLogExpanded.value && !editLogLoaded.value) loadEditLog()
}
function toggleVersion(name) {
  const s = new Set(expandedVersions.value)
  s.has(name) ? s.delete(name) : s.add(name)
  expandedVersions.value = s
}

function fmtVal(v) {
  if (v == null) return '—'
  if (typeof v === 'object') return JSON.stringify(v).slice(0, 60)
  return String(v).slice(0, 80)
}

// Tên field thân thiện (child table notation giữ nguyên dạng rút gọn)
function fieldDisplay(f) {
  if (!f) return ''
  if (f.startsWith('+ ') || f.startsWith('- ')) return f
  if (f.includes('[')) {
    // vd "items[0].qty" → "Chi tiết #1 · qty"
    const m = f.match(/^(\w+)\[(\d+)\]\.(.+)$/)
    if (m) return `${fieldLabel(m[1])} #${Number(m[2]) + 1} · ${fieldLabel(m[3])}`
    return f
  }
  return fieldLabel(f)
}

// Tóm tắt 1 dòng cho mỗi version
function changeSummary(v) {
  const labels = (v.changed || []).map(c => fieldDisplay(c.field))
  const shown = labels.slice(0, 3).join(', ')
  const more = labels.length > 3 ? ` +${labels.length - 3}` : ''
  return `${labels.length} thay đổi — ${shown}${more}`
}
function fmtLogTime(s) {
  try { return fmtDateTime(s) } catch (e) { return s }
}

// === Barcode quét được (SC Batch / Bin Location) ===
const barcodeInfo = computed(() => {
  const d = doc.value
  if (!d || isNew.value) return null
  if (doctype.value === 'SC Batch') {
    const v = d.barcode || d.batch_id
    if (!v) return null
    // Nhãn lô: mã vạch (kèm mã barcode) + tên vật tư + HSD
    return {
      value: v,
      title: batchItemName.value || d.item || '',
      subtitle: d.expiry_date ? `HSD: ${d.expiry_date}` : '',
    }
  }
  if (doctype.value === 'Bin Location') {
    const v = d.barcode || d.bin_code
    if (!v) return null
    return { value: v, title: `Vị trí: ${d.bin_code || d.name}`,
             subtitle: [d.warehouse, d.zone].filter(Boolean).join(' · ') }
  }
  return null
})

function validateRequired() {
  const s = schema.value
  if (!s) return null
  const missing = []
  for (const sec of s.sections || []) {
    for (const f of sec.fields) {
      if (!f.required) continue
      const v = doc.value?.[f.name]
      if (v === undefined || v === null || v === '') missing.push(f.label || f.name)
    }
  }
  if (s.items) {
    const rows = doc.value?.[s.items.field] || []
    rows.forEach((row, i) => {
      for (const c of s.items.columns || []) {
        if (!c.required) continue
        const v = row?.[c.name]
        if (v === undefined || v === null || v === '') missing.push(`${s.items.label} dòng ${i + 1}: ${c.label || c.name}`)
      }
    })
    if (!rows.length && s.items.requiredRows) missing.push(`${s.items.label} cần ≥1 dòng`)
  }
  return missing.length ? missing : null
}

async function save() {
  // UX-005: gọi DocForm.validate() để highlight border đỏ + scroll
  if (docFormRef.value?.validate) {
    if (!docFormRef.value.validate()) return
  } else {
    const missing = validateRequired()
    if (missing) { toast.error(`Còn ${missing.length} ô bắt buộc chưa điền:`, missing); return }
  }
  toast.clearErrors()
  saving.value = true
  try {
    if (isNew.value) {
      const payload = { ...doc.value, doctype: doctype.value }
      const created = await createDoc(doctype.value, payload)
      toast.success(`Đã tạo ${created.name}`)
      // Nếu đang round-trip "+ Tạo mới Link" → quay lại form gốc, patch field
      let pending = null
      try { pending = JSON.parse(sessionStorage.getItem(LINK_PENDING_KEY) || 'null') } catch (e) {}
      if (pending && pending.newDoctype === doctype.value) {
        sessionStorage.removeItem(LINK_PENDING_KEY)
        sessionStorage.setItem(LINK_RESULT_KEY, JSON.stringify({
          returnPath: pending.returnPath,
          field: pending.field,
          newName: created.name,
        }))
        router.replace(pending.returnPath)
        return
      }
      router.replace(`/doc/${encodeURIComponent(doctype.value)}/${encodeURIComponent(created.name)}`)
    } else {
      // Send only the changed payload; Frappe handles partial update
      await updateDoc(doctype.value, name.value, doc.value)
      toast.success('Đã lưu')
      await load()  // load() sẽ tự bật editing nếu vẫn là draft
    }
  } catch (e) {
    toast.error(e.message)
    docFormRef.value?.markServerError?.(e.message)
  } finally {
    saving.value = false
  }
}

// Sau submit thì điều hướng tới trang phù hợp với UC
// PR: KHÔNG auto-nav — phải QC xong, user tự bấm "Xếp hàng lên kệ" ở ActionPanel.
const POST_SUBMIT_NAV = {
  // UX-R05: chỉ khi hàng vào kho thật — phiếu xuất chuyển hai bước đi vào kho "Đang chuyển", chưa xếp kệ
  'SC Stock Entry': (d) => d?.docstatus === 1 && d.to_warehouse && !/Đang chuyển/.test(d.to_warehouse)
    ? { path: '/putaway', query: { warehouse: d.to_warehouse } } : null,
}

async function doSubmit() {
  if (!doc.value?.name) return
  // UX-V31-02: xuất bút toán — kiểm tra điều kiện TRƯỚC khi hỏi xác nhận "không sửa được"
  if (doctype.value === 'SC Journal Export') {
    try {
      const r = await runDocMethod(doctype.value, name.value, 'precheck')
      const res = r?.message || r
      if (res && res.ok === false) { await load(); return }
    } catch (e) { toast.error(e.message); return }
  }
  // UX-V36-10: phiếu trả NCC dùng chữ "Ghi xuất trả NCC" như nút
  const _sl = doc.value.is_return && doctype.value === 'SC Purchase Receipt' ? 'Ghi xuất trả NCC' : submitLabel(doctype.value)
  if (!(await askConfirm({ title: `${_sl} ${doc.value.name}?`,
    message: submitConfirmText(), confirmText: _sl }))) return
  saving.value = true
  try {
    try {
      await submitDoc(doctype.value, name.value)
    } catch (e) {
      // UX-V31-Q12: KTT ghi lùi ngày quá giới hạn → hỏi lý do rồi ghi sổ lại
      // UX-R6-R6-G3-01: người không phải KTT bị chặn → chuyển Kế toán trưởng ghi sổ (giao việc, KTT nhập lý do)
      if (String(e.message || '').includes('chuyển Kế toán trưởng ghi sổ')) {
        const t = await askConfirm({ title: 'Chuyển Kế toán trưởng ghi sổ?', message: e.message + ' Chuyển chứng từ này cho Kế toán trưởng ghi sổ lùi ngày?',
          confirmText: 'Chuyển Kế toán trưởng' })
        if (!t) return
        await call('supplycore.utils.backdate_post.request_backdate_post', { doctype: doctype.value, name: name.value })
        toast.success(`Đã chuyển Kế toán trưởng ghi sổ ${doc.value.name}`)
        await load()
        return
      }
      if (!String(e.message || '').includes('Nhập lý do ghi lùi ngày')) throw e
      const r = await askConfirm({ title: 'Ghi lùi ngày quá giới hạn', message: e.message, confirmText: _sl,
        reasonLabel: 'Lý do ghi lùi ngày', reasonPlaceholder: 'Ví dụ: chứng từ giấy về muộn, nhập bù theo ngày thực tế…' })
      if (!r) return
      await submitDoc(doctype.value, name.value, r.reason)
    }
    toast.success(`Đã ${_sl.toLowerCase().replace(/\bncc\b/g, "NCC")} ${doc.value.name}`)
    await load()
    const navFn = POST_SUBMIT_NAV[doctype.value]
    const nav = navFn?.(doc.value)
    if (nav) {
      toast.success('Chuyển sang xếp hàng lên kệ...')
      router.push(nav)
    }
  } catch (e) {
    toast.error(e.message)
  } finally {
    saving.value = false
  }
}

const NO_CANCEL = ['SC Transfer Receipt', 'SC Stock Count Campaign', 'SC Batch Status Change', 'SC Item Request']  // UX-V61-04: đề nghị mã đã quyết định không hủy  // UX-V37-03, V39-07: không hủy theo thiết kế
// UX-V40-07: chứng từ đã ghi sổ bị chặn hủy theo thiết kế (vd kho nhận đã xác nhận) → ẩn nút Hủy, hiện lý do ở tooltip
const cancelBlockedMsg = ref(null)
const NO_CANCEL_MSG = 'Vai trò của anh/chị không hủy được chứng từ đã duyệt / đã ghi sổ — nhờ Trưởng phòng VT (hoặc Kế toán trưởng với chứng từ kế toán) hủy.'  // UX-V73-10
watch(() => [doc.value?.name, doc.value?.docstatus, doc.value?.modified], async () => {
  cancelBlockedMsg.value = null
  if (doc.value?.docstatus !== 1 || !doc.value?.name || NO_CANCEL.includes(doctype.value)) return
  try { cancelBlockedMsg.value = await call('supplycore.api.frontend.cancel_block', { doctype: doctype.value, name: doc.value.name }) } catch (e) {}
}, { immediate: true })
// UX-Q07: chứng từ ghi sổ qua luồng riêng (dự trù khoa: qua bảng tổng hợp hoặc Duyệt dự trù bổ sung) — không có nút Ghi sổ
const NO_MANUAL_SUBMIT = ['SC Department Forecast', 'SC Item Request']  // UX-V12-04: đề nghị mã đóng qua các bước (hội đồng / dùng mã hiện có)
async function doCancel() {
  let details = []
  try { details = await call('supplycore.api.frontend.cancel_impact', { doctype: doctype.value, name: name.value }) } catch (e) {}
  // UX-V33-06: bị chặn hủy theo thiết kế → báo ngay, không mở hộp nhập lý do
  if (details?.length && String(details[0]).startsWith('⛔')) { toast.error(String(details[0]).slice(2)); return }
  const _lbl = doc.value?.is_return && doctype.value === 'SC Purchase Receipt' ? 'Phiếu trả NCC' : (cfg.value?.label || '')  // UX-V70-09
  const ok = await askConfirm({ title: `Hủy ${_lbl} ${name.value}?`, details, danger: true,
    confirmText: 'Hủy chứng từ', cancelText: 'Quay lại', reasonLabel: 'Lý do hủy', reasonPlaceholder: 'Ví dụ: nhập sai số lượng, NCC không giao…' })
  if (!ok) return
  saving.value = true
  try {
    await cancelDoc(doctype.value, name.value, ok.reason)
    toast.success('Đã hủy')
    await load()
  } catch (e) {
    toast.error(e.message)
  } finally {
    saving.value = false
  }
}

async function doAmend() {
  saving.value = true
  try {
    const r = await call('supplycore.api.frontend.amend_doc', { doctype: doctype.value, name: name.value })
    toast.success(`Đã lập bản sửa đổi ${r.name}`)
    router.push(`/doc/${encodeURIComponent(doctype.value)}/${encodeURIComponent(r.name)}`)
  } catch (e) { toast.error(e.message) } finally { saving.value = false }
}

async function doDeleteDraft() {
  const sub = isSubmittable(doctype.value)
  if (!(await askConfirm({ title: sub ? `Xóa bản nháp ${name.value}?` : `Xóa ${name.value}?`, message: 'Thao tác không thể hoàn tác.', confirmText: sub ? 'Xóa nháp' : 'Xóa', danger: true }))) return
  saving.value = true
  try {
    await deleteDoc(doctype.value, name.value)
    toast.success(sub ? 'Đã xóa bản nháp' : 'Đã xóa')
    backToList()
  } catch (e) {
    toast.error(e.message)
  } finally {
    saving.value = false
  }
}

function backToList() {
  router.push(`/list/${encodeURIComponent(doctype.value)}`)
}

// Group fields for display (read-only mode)
const fieldGroups = computed(() => {
  if (!doc.value) return { main: [], items: [] }
  const main = [], items = []
  const skip = new Set(['doctype', 'docstatus', 'owner', 'creation', 'modified', 'modified_by',
    'idx', 'parent', 'parentfield', 'parenttype', '_user_tags', '_comments', '_assign', '_liked_by', 'name',
    // F03: thông tin duyệt hiển thị ở thẻ Phê duyệt; token link NCC không hiển thị
    'approval_steps', 'approval_log', 'step_started_at', 'amended_from', 'confirm_token', 'confirm_token_expires',
    'sc_ack_token', 'sc_ack_token_expires',
    // UX-S03: trường kỹ thuật / chỉ cho giao diện
    'naming_series', 'min_members_required', 'council_replaced_by', 'sc_credit_offsets', 'sc_stock_warning', 'sc_quota_over', 'sc_quota_ack_reason', 'sc_fully_returned', 'sc_can_head_approve', 'sc_head_missing', 'sc_invoice',  // UX-V59-04, V73-04, V74-05
    'sc_can_act',  // HDND-A-08: cờ nội bộ cho nút thao tác cảnh báo
    // UX-V15-03 (F31-BR01): không hiện dữ liệu định danh người bệnh — chỉ mã BN / mã lượt khám
    'patient_name', 'dob', 'bhyt_card_no', 'cccd', 'id_card_no'])
  if (['SC Patient', 'SC Patient Dispensing', 'SC Dispensing Request'].includes(doctype.value)) { skip.add('phone'); skip.add('address') }
  for (const [k, v] of Object.entries(doc.value)) {
    if (skip.has(k)) continue
    if (Array.isArray(v)) items.push({ key: k, value: v })
    else main.push({ key: k, value: v })
  }
  return { main, items }
})

const STATUS_KEYS = new Set([
  'status', 'qc_status', 'overall_status', 'severity', 'request_type',
  'warehouse_type', 'department_type', 'count_type', 'recall_type',
  'investigation_type', 'variance_reason', 'payment_method',
  'bhyt_type', 'entry_type', 'alert_type', 'approval_stage',
])

// UX-R06: có kiểu trường từ schema thì định dạng theo kiểu — trước đây SL hỏng = 1 hiện "Có",
// thời điểm hiện chuỗi thô "2026-12-16 10:18:48.659568", danh sách phiếu hiện nguyên chuỗi JSON
const NUM_TYPES = new Set(['Float', 'Int', 'Currency', 'Percent'])
function fieldTypeOf(key) {
  const sc = schema.value
  if (!sc) return null
  for (const sec of sc.sections || []) for (const f of sec.fields || []) if (f.name === key) return f.type
  for (const c of sc.items?.columns || []) if (c.name === key) return c.type
  return null
}
function fileLinks(v) {
  if (!v || typeof v !== 'string') return null
  if (/^\/(private\/)?files\//.test(v)) return [{ url: v, name: decodeURIComponent(v.split('/').pop()) }]
  if (v.trim().startsWith('[') && v.includes('/files/')) {
    try {
      const a = JSON.parse(v).map(x => typeof x === 'string' ? { url: x } : x).filter(x => x && x.url)
      return a.length ? a.map(x => ({ url: x.url, name: x.name || decodeURIComponent(x.url.split('/').pop()) })) : null
    } catch (e) { return null }
  }
  return null
}
function displayField(value, key, type = null) {
  type = type || fieldTypeOf(key)
  // UX-V35-11: ô đánh dấu (has_… / is_…) không có trong form — hiện Có / Không
  if (!type && /^(has|is)_/.test(key) && (value == null || value === 0 || value === 1)) return value ? 'Có' : 'Không'
  if (value == null || value === '') return type && NUM_TYPES.has(type) ? '0' : '—'
  // UX-V55-03: email người dùng (người duyệt, người lập…) → họ tên
  if (typeof value === 'string' && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) return userFullName(value)
  // UX-R13-G4-05: danh sách email (Người nhận của cảnh báo) → họ tên
  if (typeof value === 'string' && /^[^\s@,]+@[^\s@,]+\.[^\s@,]+(\s*,\s*[^\s@,]+@[^\s@,]+\.[^\s@,]+)+$/.test(value)) return userFullNames(value)
  // UX-V12-04: độ giống (0–1) hiện phần trăm
  if (doctype.value === 'SC Item Request' && ['score', 'max_score'].includes(key) && typeof value === 'number') return `${Math.round(value * 100)}%`
  if (typeof value === 'string' && value.startsWith('Dispensing Request ')) return `Theo yêu cầu cấp phát ${value.slice(19)}`  // UX-V23-05
  if (/(^|_)year$/.test(key)) return String(value)  // UX-V21-05: năm 2027, không "2.027"
  // UX-R7-G2-06: số tiền (giá trị / thành tiền) làm tròn đồng; đơn giá giữ phần lẻ
  if (type && NUM_TYPES.has(type)) return type === 'Currency' ? fmtNumber(/rate|price|unit/.test(key) ? value : Math.round(Number(value) || 0)) : fmtQty(value)
  if (type === 'Check') return value ? 'Có' : 'Không'
  // UX-V17-05: giờ không in phần triệu giây (9:32:42.682996 → 09:32:42)
  if (typeof value === 'string' && (type === 'Time' || /_time$/.test(key)) && /^\d{1,2}:\d{2}(:\d{2})?(\.\d+)?$/.test(value)) {
    const [h, m, s] = value.split('.')[0].split(':'); return `${h.padStart(2, '0')}:${m}${s ? ':' + s : ''}`
  }
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}/.test(value)) return fmtDateTime(value)
  if (typeof value === 'string' && value.startsWith('[')) {
    try { const a = JSON.parse(value); if (Array.isArray(a)) return a.join(', ') } catch (e) { /* giữ nguyên */ }
  }
  if (typeof value === 'object') return JSON.stringify(value).slice(0, 100)
  if ((/_date$/.test(key) || /^\d{4}-\d{2}-\d{2}$/.test(value)) && value) return fmtDate(value)
  if (/_at$/.test(key) && value) return fmtDateTime(value)
  // UX-V20-07: chứng từ nháp đang trong quy trình duyệt — trường Trạng thái không ghi "Bản nháp" trái với đầu trang
  if (key === 'status' && doc.value?.docstatus === 0 && usesApproval.value && ['Chờ duyệt', 'Đã duyệt'].includes(doc.value.approval_status)
      && ['Draft', 'Nháp', 'Bản nháp'].includes(value)) return doc.value.approval_status === 'Chờ duyệt' ? 'Chờ duyệt' : 'Đã duyệt, chờ ghi sổ'
  if (STATUS_KEYS.has(key) && typeof value === 'string') return statusLabel(value, key)
  if (/value|amount|total|cost|rate/.test(key) && typeof value === 'number') {
    return fmtNumber(/rate|price|unit|qty|pct|percent/.test(key) ? value : Math.round(value))  // UX-R7-G2-06: tiền làm tròn đồng
  }
  if (key === 'fiscal_year') return String(value)
  if (key === 'supplier' && doc.value?.supplier_name && doc.value.supplier_name !== value) return `${doc.value.supplier_name} (${value})`  // UX-S03
  if (NUMERIC_KEYS.has(key)) return fmtQty(value)
  // UX-R10-G2-03: cột số lượng (book_qty của bảng Tồn sổ đợt kiểm kê…) không có kiểu trong schema — 1 là "1", không phải "Có"
  if (typeof value === 'number' && /qty|quantity|_count$|_pct$/.test(key)) return fmtQty(value)
  if (value === 1) return 'Có'
  if (value === 0) return ''
  if (typeof value === 'number') return fmtQty(value)  // U-05: 96 chứ không 96.0
  if (typeof value === 'string' && /^[A-Z][A-Za-z /()-]+$/.test(value)) return statusLabel(value, key)  // U-04; UX-R7-G2-06: cả "Expired/Discarded"
  return value
}
// Bảng con ở chế độ xem: theo cột của schema nếu có (đúng nhãn, đúng kiểu, đủ cột), không thì 8 khóa đầu
const CHILD_SKIP = ['doctype', 'parent', 'parentfield', 'parenttype', 'idx', 'owner', 'creation', 'modified', 'modified_by', 'docstatus', 'name']
const childCols = (child) => schema.value?.items?.field === child.key ? (schema.value.items.columns || [])
  : ((schema.value?.tables || []).find(t => t.field === child.key)?.columns || null)  // UX-S03: bảng con khác cũng theo schema
const childCol = (child, k) => (childCols(child) || []).find(c => c.name === k)

// UX-V14-09: chế độ xem — cột liên kết (nhà thầu, vật tư, dịch vụ…) hiện "Tên (mã)" thay cho mã trần
const linkNames = ref({})
async function loadLinkNames() {
  const want = {}
  const s = schema.value
  if (!s || !doc.value) return
  const tables = [s.items, ...(s.tables || [])].filter(Boolean)
  for (const t of tables) for (const c of t.columns || []) {
    if (c.type !== 'Link' || !LINK_NAME_FIELD[c.linkTo]) continue
    for (const r of doc.value[t.field] || []) if (r[c.name]) (want[c.linkTo] = want[c.linkTo] || new Set()).add(r[c.name])
  }
  const out = {}
  await Promise.all(Object.entries(want).map(async ([dt, set]) => {
    try {
      const rows = await call('frappe.client.get_list', { doctype: dt, fields: ['name', LINK_NAME_FIELD[dt]],
        filters: [['name', 'in', [...set]]], limit_page_length: 500 })
      out[dt] = Object.fromEntries((rows || []).map(r => [r.name, r[LINK_NAME_FIELD[dt]]]))
    } catch (e) { /* giữ mã */ }
  }))
  linkNames.value = out
}
watch(() => [doc.value?.name, doc.value?.modified, schema.value], () => { if (!editing.value) loadLinkNames() })
function displayCell(child, row, k) {
  const col = childCol(child, k)
  const v = row[k]
  const nm = col?.type === 'Link' && v ? linkNames.value[col.linkTo]?.[v] : null
  if (nm && nm !== v) return `${nm} (${v})`
  // UX-R4-G2-07 / R6-G2-08: ô lựa chọn hiện nhãn tiếng Việt của schema (giá trị lưu giữ nguyên, vd "Expired/Discarded")
  const opt = v != null && v !== '' && Array.isArray(col?.options) ? col.options.find(o => (o?.value ?? o) === v) : null
  if (opt && opt.label) return opt.label
  return displayField(v, k, col?.type)
}
// UX-LINKPEEK: ô Link ở chế độ xem → link bấm được (panel xem nhanh). Header: theo meta DocType; bảng con: theo cột schema hoặc meta
watch(doctype, (dt) => { if (dt) ensureLinkMeta(dt) }, { immediate: true })
function peekHead(key) {
  const v = doc.value?.[key]
  if (!v || typeof v !== 'string') return null
  const t = linkTarget(doctype.value, key, doc.value)
  return canPeek(t, v) ? t : null
}
function headLabel(f) {
  const d = displayField(f.value, f.key)
  return d === f.value ? linkLabel(peekHead(f.key), f.value) : d
}
function peekCell(child, row, k) {
  const v = row?.[k]
  if (!v || typeof v !== 'string') return null
  const col = childCol(child, k)
  const t = (col?.type === 'Link' && col.linkTo) || linkTarget(doctype.value, k, row, child.key)
  return canPeek(t, v) ? t : null
}
// UX-V37-07: cột "row" của bảng Tồn sổ (đợt kiểm kê) là mã dòng nội bộ — không hiện
const childKeys = (child) => childCols(child)?.map(c => c.name)
  || Object.keys(child.value[0] || {}).filter(k => !CHILD_SKIP.includes(k) && !(child.key === 'book_lines' && k === 'row')).slice(0, 8)
const childLabel = (child, k) => childCol(child, k)?.label || fieldLabel(k)
// Trường số nguyên — không hiển thị 1/0 thành Có/rỗng
const NUMERIC_KEYS = new Set(['step_no', 'priority', 'sla_hours', 'current_step', 'idx', 'uom_conversion_factor', 'conversion_factor', 'lead_time_days', 'min_shelf_life_days', 'bhyt_payment_rate',
  'version', 'expected_cases', 'receipt_count', 'fiscal_year', 'safety_stock_days', 'sc_safety_stock_days'])
</script>

<template>
  <div v-if="!cfg" class="sc-card p-10 text-center text-sc-text-muted">
    Loại chứng từ {{ doctype }} chưa có màn hình trên giao diện.
  </div>
  <div v-else-if="loading" class="sc-card p-10 text-center text-sc-text-muted">Đang tải...</div>
  <div v-else-if="!doc" class="sc-card p-10 text-center text-sc-text-muted">
    <div class="font-medium text-sc-text mb-1">{{ docLabel }} {{ name }}</div>
    {{ loadError || 'Không tìm thấy chứng từ này.' }}
  </div>
  <div v-else>
    <PageHeader sticky
      :title="isNew ? `Tạo ${docLabel}` : `${docLabel} ${doc.name || ''}`"
      :icon="cfg.icon" :code="cfg.moduleLabel || MODULES.find(m => m.id === cfg.module)?.name || ''"
      :subtitle="isNew ? 'Bản ghi mới — điền form và lưu' :
        `Cập nhật: ${doc.modified ? fmtDateTime(doc.modified) : ''}`">
      <template #actions>
        <button @click="backToList" class="sc-btn-secondary text-sm"><Icon name="chevron-left" :size="14" /> Danh sách</button>
        <PrintMenu v-if="!isNew && doc?.name" :doctype="doctype" :name="doc.name" />
        <span v-if="statusBadge && !isNew" :class="['sc-badge', statusBadge.cls]">{{ statusBadge.text }}</span>

        <template v-if="isNew">
          <span v-if="!can('create')" class="sc-badge sc-badge-warning">Vai trò của anh/chị không được lập {{ docLabel }}</span>
          <button v-if="schema && can('create')" @click="resetForm" :disabled="saving" class="sc-btn-secondary text-sm">
            <Icon name="rotate-cw" :size="14" /> Đặt lại
          </button>
          <button v-if="can('create')" @click="save" :disabled="saving" class="sc-btn-primary text-sm">
            <template v-if="saving">Đang lưu...</template>
            <template v-else><Icon name="save" :size="14" /> Lưu</template>
          </button>
        </template>
        <template v-else-if="editing">
          <!-- UX-V20-05: Xóa nháp nằm đầu thanh (viền đỏ), Lưu luôn ở góc phải như lúc tạo mới — bấm đúp không trúng Xóa -->
          <button v-if="!qiLocked && doc.docstatus === 0 && (can('delete') || (_access.doctypes?.[doctype]?.delete_own && doc.owner === auth.user?.name)) && !lockedForReviewer(doc) && (doctype !== 'SC Department Forecast' || doc.status === 'Nháp' || can('delete')) && (doctype !== 'SC Stock Count Campaign' || doc.status === 'Lập kế hoạch') && peDeleteOk(doc)" @click="doDeleteDraft" :disabled="saving"
            class="sc-btn-secondary text-sm danger-outline"
            :title="isSubmittable(doctype) ? 'Xóa bản nháp chưa duyệt' : 'Xóa bản ghi (chỉ được khi chưa có chứng từ liên quan)'">
            <Icon name="trash-2" :size="14" /> {{ isSubmittable(doctype) ? 'Xóa nháp' : 'Xóa' }}
          </button>
          <button v-if="can('write') || isNew" @click="load" class="sc-btn-secondary text-sm"><Icon name="refresh-ccw" :size="14" /> Hoàn tác</button>  <!-- UX-V44-10 -->
          <!-- U-07: luôn giữ nút (mờ khi còn thay đổi chưa lưu) để thanh nút không đổi chiều cao -->
          <button v-if="doc.docstatus === 0 && can('submit') && isSubmittable(doctype) && !NO_MANUAL_SUBMIT.includes(doctype) && !(['SC Stock Count Campaign', 'SC Inventory Count Sheet'].includes(doctype) && ['Đã hủy', 'Cancelled'].includes(doc.status)) && !(doctype === 'SC Inventory Count Sheet' && doc.campaign) && !(doctype === 'SC Stock Reconciliation' && doc.status === 'Rejected') && !srOwnPost && !(doctype === 'SC Receiving Inspection Record' && doc.status === 'Nháp') && (!usesApproval || doc.approval_status === 'Đã duyệt')" @click="doSubmit"
            :disabled="saving || dirty" class="bg-sc-success hover:bg-green-700 text-white px-4 py-2 rounded-md font-medium text-sm disabled:opacity-50 disabled:cursor-not-allowed"
            :title="dirty ? 'Lưu thay đổi trước' : (NO_CANCEL.includes(doctype) ? 'Ghi sổ xong không sửa, không hủy được.' : 'Chứng từ có hiệu lực ngay; sau đó không sửa được, muốn đổi phải Hủy chứng từ.')">
            <Icon name="check" :size="14" /> {{ doc.is_return && doctype === 'SC Purchase Receipt' ? 'Ghi xuất trả NCC' : submitLabel(doctype) }}
          </button>
          <button v-if="!qiLocked && can('write') && !(doctype === 'SC Stock Reconciliation' && doc?.status === 'Rejected') && !(srReviewer && !doc.requires_investigation)" @click="save" :disabled="saving" class="sc-btn-primary text-sm"><!-- UX-V70-13 -->
            <template v-if="saving">Đang lưu...</template>
            <template v-else><Icon name="save" :size="14" /> Lưu</template>
          </button>
        </template>
        <template v-else>
          <!-- UX-R8-G3-05: đã chuyển KTT ghi sổ lùi ngày — không còn nút Ghi sổ cho người lập -->
          <template v-if="bdPending">
            <span class="sc-badge sc-badge-warning self-center" :title="bdStatus?.requested_by ? `Chuyển bởi ${bdStatus.requested_by}` : ''">Chờ KTT ghi sổ lùi ngày</span>
            <!-- UX-R10-G3-06: khối Phê duyệt đã có "Rút lại để sửa" (approval.withdraw cũng đóng yêu cầu ghi lùi) → không hiện nút thứ hai -->
            <button v-if="bdStatus?.can_withdraw && !(apprInfo?.enabled && apprInfo?.can_withdraw && !apprInfo?.can_approve)" @click="withdrawBackdate" :disabled="saving" class="sc-btn-secondary text-sm">
              <Icon name="refresh-ccw" :size="14" /> Rút lại để sửa
            </button>
          </template>
          <!-- UX-V34-01: đã duyệt (không tự ghi sổ) — người có quyền ghi sổ bấm ở đây -->
          <button v-if="!bdPending && !approvalLocked && doc.docstatus === 0 && usesApproval && doc.approval_status === 'Đã duyệt' && can('submit') && isSubmittable(doctype)" @click="doSubmit"
            :disabled="saving" class="bg-sc-success hover:bg-green-700 text-white px-4 py-2 rounded-md font-medium text-sm">
            <Icon name="check" :size="14" /> {{ submitLabel(doctype) }}
          </button>
          <!-- Đã duyệt 3-tier nhưng chưa Submit → cho Submit kích hoạt -->
          <button v-if="!bdPending && approvalLocked && can('submit')" @click="doSubmit"
            :disabled="saving" class="bg-sc-success hover:bg-green-700 text-white px-4 py-2 rounded-md font-medium text-sm">
            <template v-if="saving">Đang gửi...</template>
            <template v-else><Icon name="upload" :size="14" /> {{ usesApproval ? submitLabel(doctype) : 'Kích hoạt' }}</template>
          </button>
          <!-- UX-V07: phiếu xác nhận nhận hàng không hủy (F28 — chênh lệch xử lý bằng điều chỉnh) → không hiện nút -->
          <!-- UX-V23-05: chứng từ đã hủy — lập bản sửa đổi để làm lại -->
          <button v-if="doc.docstatus === 2 && isSubmittable(doctype) && can('create') && doctype !== 'SC Inventory Count Sheet'" @click="doAmend" :disabled="saving" class="sc-btn-secondary text-sm">
            <Icon name="copy" :size="14" /> Tạo bản sửa đổi
          </button>
          <span v-if="doc.docstatus === 1 && can('cancel') && cancelBlockedMsg" class="self-center text-xs text-sc-text-muted/80 italic max-w-xs cursor-help select-none inline-flex items-center gap-1" :title="cancelBlockedMsg" @click="toast.warning(cancelBlockedMsg)"><Icon name="lock" :size="12" /> Không hủy được</span><!-- UX-R7-G2-06: chú thích mờ, không phải nút --><!-- UX-V71-07: bấm để xem lý do (điện thoại không có tooltip) -->
          <!-- UX-V73-10: không có quyền hủy → nói rõ ai hủy được thay vì im lặng -->
          <span v-if="doc.docstatus === 1 && !can('cancel') && can('write') && isSubmittable(doctype)" class="self-center text-xs text-sc-text-muted/80 italic max-w-xs cursor-help select-none inline-flex items-center gap-1"
            :title="NO_CANCEL_MSG" @click="toast.warning(NO_CANCEL_MSG)"><Icon name="lock" :size="12" /> Không có quyền hủy</span><!-- UX-R7-G2-06 -->
          <button v-if="doc.docstatus === 1 && can('cancel') && isSubmittable(doctype) && !NO_CANCEL.includes(doctype) && !cancelBlockedMsg" @click="doCancel"
            :disabled="saving" class="bg-sc-danger hover:bg-red-700 text-white px-4 py-2 rounded-md font-medium text-sm">
            Hủy
          </button>
        </template>
      </template>
    </PageHeader>

    <!-- Action panel — hiển thị cả khi draft-editing để user gọi action (vd Gửi duyệt FC) -->
    <ActionPanel v-if="!isNew && doc?.name" :doctype="doctype" :doc="doc" :dirty="dirty" @after="load" />

    <!-- F03: khối Phê duyệt dùng chung -->
    <ApprovalCard v-if="usesApproval && !isNew && doc?.name && !(doctype === 'SC Stock Count Campaign' && doc.status === 'Đã hủy')" :doctype="doctype" :name="doc.name"
      :reload-key="doc.modified" :dirty="dirty" @changed="load" @info="v => apprInfo = v" />

    <!-- Mã vạch quét được — SC Batch / Bin Location -->
    <BarcodeDisplay v-if="barcodeInfo" :value="barcodeInfo.value"
      :title="barcodeInfo.title" :subtitle="barcodeInfo.subtitle" />

    <!-- M10 Recall Notice: panel theo dõi thu hồi với inline edit per row -->
    <ReceiptDocsPanel id="chung-tu" v-if="doctype === 'SC Purchase Receipt' && !isNew && doc?.name && !doc.is_return && doc.docstatus < 2"
      :name="doc.name" :readonly="!can('write') || auth.isReadOnlyUser" @changed="load({ quiet: true })" />
    <RecallRecoveryPanel v-if="doctype === 'SC Recall Notice' && !isNew && doc?.name"
      :doctype="doctype" :doc="doc" @after="load" />

    <!-- M9 ICS: tổng quan kiểm kê + phiếu đếm in -->
    <IcsSummaryPanel v-if="doctype === 'SC Inventory Count Sheet' && !isNew && doc?.name"
      :doctype="doctype" :doc="doc" />

    <!-- M9 ICS: bảng nhập đếm nhanh (chỉ hiện khi draft) -->
    <CountEntryPanel v-if="doctype === 'SC Inventory Count Sheet' && !isNew && doc?.name && doc.docstatus === 0"
      :doctype="doctype" :doc="doc" @after="load" />

    <!-- M10 Investigation Report: scope hint + variance display -->
    <IrScopePanel v-if="doctype === 'SC Investigation Report' && !isNew && doc?.name"
      :doc="doc" />

    <!-- Bản đồ chỉ đường: Chuyển kho / Cấp phát / Vị trí lưu trữ -->
    <RouteGuidePanel v-if="!isNew && doc?.name" :doctype="doctype" :doc="doc" />

    <!-- Banner: HĐ đã duyệt 3-tier → khoá sửa -->
    <!-- UX-V10-02: chỉ cho HĐ theo luồng 3 bậc cũ; chứng từ dùng bộ máy duyệt F03 đã có khối Phê duyệt -->
    <div v-if="qiLocked" class="sc-card border-l-4 border-sc-success bg-green-50 px-4 py-3 mb-4 text-sm">
      <div class="font-semibold text-sc-navy"><Icon name="lock" :size="16" /> Phiếu KCS đã kết luận — đã khóa sửa</div>
      <div class="text-sc-text-muted mt-1">Kết quả đã lưu và áp vào lô. Chưa lập biên bản kiểm nhập: hội đồng vẫn sửa được kết quả từng lô trên biên bản. Đã có biên bản ký: muốn đổi kết quả thì hủy biên bản (phiếu về Chờ kiểm) rồi kiểm lại.</div>
    </div>
    <div v-if="approvalLocked && !usesApproval"
      class="sc-card border-l-4 border-sc-success bg-green-50 px-4 py-3 mb-4 text-sm">
      <div class="font-semibold text-sc-navy"><Icon name="lock" :size="16" /> Hợp đồng đã được duyệt — đã khoá sửa</div>
      <div class="text-sc-text-muted mt-1">
        HĐ đã qua đủ 3-tier (Kế toán → Quản lý → Lãnh đạo). Bấm <b>Kích hoạt</b> để kích hoạt,
        hoặc <b>Từ chối</b> để gửi lại Kế toán điều chỉnh.
      </div>
    </div>

    <template v-if="doctype === 'SC Patient Dispensing' && doc.docstatus === 0 && !doc.stock_entry && doc.items?.length"><!-- UX-V55-09: chỉ khi còn nháp; UX-R5-G1-01: phiếu lấy từ phiếu xuất đã ghi sổ thì lô đã chọn — không hướng dẫn FEFO lại -->
      <FefoPickGuide v-for="(it, i) in doc.items.filter(it => it.item && it.warehouse && it.qty)"
        :key="`fefo-${i}`" :item="it.item" :warehouse="it.warehouse" :qtyNeeded="it.qty" />
    </template>

    <!-- New / Edit mode → DocForm -->
    <!-- UX-U12: modal đặt TRƯỚC khối soạn/xem — trước đây nằm giữa v-if/v-else nên khối xem luôn hiện dưới form
         CR-03: modal Tạo nhanh bản ghi tham chiếu (NCC, Vật tư, Kho, BN, Khoa…) -->
    <QuickCreateModal v-if="quickCreate"
      :doctype="quickCreate.doctype" :prefill="quickCreate.prefill"
      @created="onQuickCreated" @close="quickCreate = null" />

    <template v-if="isNew || editing">
      <!-- Fetch upstream — chỉ hiện ở form New để pull data từ doc cha -->
      <FetchUpstream v-if="isNew" :target-doctype="doctype" @merge="onUpstreamMerge" />
      <!-- F22: quét GS1 điền dòng phiếu nhận / cấp phát -->
      <ScanBox v-if="['SC Purchase Receipt', 'SC Stock Entry', 'SC Patient Dispensing'].includes(doctype) && doc && !doc.is_return && !auth.isReadOnlyUser"
        :doctype="doctype" :doc="doc" />
      <!-- UX-V05: phiếu dự trù nháp không có dòng vì khoa chưa phát sinh sử dụng trong kỳ tham chiếu — nói rõ, không phải lỗi -->
      <div v-if="doctype === 'SC Department Forecast' && !isNew && !(doc.items || []).length"
        class="sc-card border-l-4 border-sc-warning bg-amber-50 px-4 py-3 mb-4 text-sm">
        Khoa chưa phát sinh sử dụng vật tư trong kỳ tham chiếu ({{ doc.period_type === 'Năm' ? '12 tháng' : '3 tháng' }} gần nhất)
        nên phiếu nháp chưa có dòng. Thêm vật tư cần dự trù vào bảng chi tiết, hoặc nhập số ca dự kiến để tính theo định mức.
      </div>
      <!-- UX-V70-03: yêu cầu cấp phát — kho cấp thiếu hàng dùng được (cả sau khi duyệt, trước khi lập phiếu xuất) -->
      <!-- UX-V78-03: khoa chưa gán Trưởng khoa — nói rõ vì sao không có nút Trưởng khoa duyệt -->
      <div v-if="doctype === 'SC Department Forecast' && doc?.docstatus === 0 && doc.status === 'Nháp' && doc.sc_head_missing === 1" role="note"
        class="sc-card border-l-4 border-sc-warning bg-amber-50 px-4 py-3 mb-4 text-sm">{{ /^khoa\s/i.test(doc.department || '') ? '' : 'Khoa ' }}{{ doc.department }} chưa được gán Trưởng khoa trong danh mục Khoa phòng nên chưa ai ở khoa bấm được "Trưởng khoa duyệt và gửi phòng VT". Báo CNTT gán Trưởng khoa, hoặc nhờ Trưởng phòng VT duyệt thay.</div>
      <!-- UX-V73-05: phiếu kho nháp có dòng Bỏ qua FEFO — báo trước người không phải Trưởng phòng là chỉ lưu được, chưa ghi sổ được -->
      <div v-if="doctype === 'SC Stock Entry' && doc?.docstatus === 0 && can('write') && (doc.items || []).some(r => r.fefo_override && r.batch) && !(auth.user?.name === 'Administrator' || (auth.user?.roles || []).some(x => ['SupplyCore Manager', 'System Manager'].includes(x.role || x)))" role="note"
        class="sc-card border-l-4 border-sc-warning bg-amber-50 px-4 py-3 mb-4 text-sm">Phiếu có dòng "Bỏ qua FEFO" — anh/chị lưu được, nhưng chỉ Trưởng phòng VT / Trưởng khoa Dược ghi sổ được. Lưu xong nhờ Trưởng phòng mở phiếu và bấm Ghi sổ kho.</div>
      <div v-if="doctype === 'SC Dispensing Request' && doc?.sc_stock_warning" role="alert"
        class="sc-card border-l-4 border-sc-warning bg-amber-50 px-4 py-3 mb-4 text-sm">{{ doc.sc_stock_warning }}</div>
      <!-- UX-V43-02: vai không có quyền sửa loại chứng từ này — form chỉ đọc, nói rõ ai hoàn thiện -->
      <div v-if="!isNew && !can('write') && doc?.docstatus === 0" class="sc-card border-l-4 border-sc-warning bg-amber-50 px-4 py-3 mb-4 text-sm">
        Vai trò của anh/chị chỉ xem {{ docLabel }} này. {{ doctype === 'Framework Contract' ? 'Trưởng phòng VT / Quản lý hợp đồng hoàn thiện số hợp đồng, bản scan, bảo đảm rồi trình duyệt.' : 'Người có quyền sửa sẽ hoàn thiện và trình duyệt.' }}
      </div>
      <DocForm ref="docFormRef" v-model="doc" :doctype="doctype" :editable-only="postApprovalFields" :readonly="(isNew && !can('create')) || (!isNew && !can('write')) || (doctype === 'SC Stock Reconciliation' && doc?.status === 'Rejected') || qiLocked" @submit="save" @create-new="onCreateNewLink" />
      <!-- UX-R05: bảng chọn tồn nằm DƯỚI form — trước đây chèn lên đầu trang làm cả form tụt ~700px khi chọn kho nguồn -->
      <WarehouseStockPanel v-if="['SC Transfer Request', 'SC Stock Entry'].includes(doctype) && doc.from_warehouse"
        :warehouse="doc.from_warehouse" :selectable="editing && doc.docstatus === 0 && can('write')"
        :title="editing && doc.docstatus === 0 && can('write') ? 'Chọn tồn kho nguồn — tích để điền vào bảng chi tiết' : 'Tồn kho nguồn'"
        @fill="onStockFill" />
      <div v-if="!schema" class="sc-card p-6 text-center">
        <p class="text-sc-text-muted">Form schema chưa được định nghĩa cho {{ doctype }}.</p>
      </div>
    </template>

    <!-- View mode (chỉ khi đã submit hoặc cancel — không phải draft) -->
    <template v-else>

      <!-- UX-V71-01: cảnh báo thiếu hàng dùng được trên yêu cầu cấp phát đã duyệt (giao diện xem chi tiết) -->
      <div v-if="doctype === 'SC Dispensing Request' && doc?.sc_stock_warning" role="alert"
        class="sc-card border-l-4 border-sc-warning bg-amber-50 px-4 py-3 mb-4 text-sm">{{ doc.sc_stock_warning }}</div>
      <!-- Framework Contract: bố cục riêng — hero + timeline + value tiles + items totals -->
      <FrameworkContractDetail v-if="doctype === 'Framework Contract'" :doc="doc" class="mb-4" />

      <!-- 11 doctype khác: config-driven generic detail view -->
      <DetailViewGeneric v-else-if="DETAIL_CONFIGS[doctype]"
        :doctype="doctype" :doc="doc" class="mb-4" />

      <template v-else>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
        <div class="sc-card p-5">
          <h3 class="font-semibold text-sc-navy mb-3">Thông tin chính</h3>
          <dl class="space-y-2 text-sm">
            <div v-for="f in fieldGroups.main.slice(0, 12)" :key="f.key"
              class="grid grid-cols-[140px_1fr] gap-2">
              <dt class="text-sc-text-muted truncate">{{ fieldLabel(f.key) }}</dt>
              <dd class="text-sc-text font-medium break-all">
                <!-- UX-V43-03: tệp đính kèm hiện thành liên kết mở được (người có quyền xem chứng từ) -->
                <template v-if="fileLinks(f.value)"><a v-for="(fl, k) in fileLinks(f.value)" :key="k" :href="fl.url" target="_blank" rel="noopener"
                  class="text-sc-royal hover:underline block"><Icon name="paperclip" :size="12" /> {{ fl.name }}</a></template>
                <PeekLink v-else-if="peekHead(f.key)" :doctype="peekHead(f.key)" :name="f.value" :label="headLabel(f)" />
                <template v-else>{{ displayField(f.value, f.key) }}</template>
              </dd>
            </div>
          </dl>
        </div>
        <div v-if="fieldGroups.main.length > 12" class="sc-card p-5">
          <h3 class="font-semibold text-sc-navy mb-3">Chi tiết khác</h3>
          <dl class="space-y-2 text-sm">
            <div v-for="f in fieldGroups.main.slice(12)" :key="f.key"
              class="grid grid-cols-[140px_1fr] gap-2">
              <dt class="text-sc-text-muted truncate">{{ fieldLabel(f.key) }}</dt>
              <dd class="text-sc-text font-medium break-all">
                <!-- UX-V43-03: tệp đính kèm hiện thành liên kết mở được (người có quyền xem chứng từ) -->
                <template v-if="fileLinks(f.value)"><a v-for="(fl, k) in fileLinks(f.value)" :key="k" :href="fl.url" target="_blank" rel="noopener"
                  class="text-sc-royal hover:underline block"><Icon name="paperclip" :size="12" /> {{ fl.name }}</a></template>
                <PeekLink v-else-if="peekHead(f.key)" :doctype="peekHead(f.key)" :name="f.value" :label="headLabel(f)" />
                <template v-else>{{ displayField(f.value, f.key) }}</template>
              </dd>
            </div>
          </dl>
        </div>
      </div>

      <div v-for="child in fieldGroups.items" :key="child.key" class="sc-card p-5 mb-4">
        <h3 class="font-semibold text-sc-navy mb-3">{{ fieldLabel(child.key) }}<template v-if="child.value.length || !emptyTextOf(child.key)"> ({{ child.value.length }})</template></h3>
        <div v-if="child.value.length === 0" class="text-sm text-sc-text-muted">{{ emptyTextOf(child.key) || 'Chưa có dòng nào' }}</div>
        <div v-else class="overflow-x-auto">
          <table class="sc-table">
            <thead>
              <tr>
                <th class="w-8">#</th>
                <th v-for="k in childKeys(child)" :key="k">
                  {{ childLabel(child, k) }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, idx) in child.value" :key="idx">
                <td class="text-sc-text-muted">{{ idx + 1 }}</td>
                <td v-for="k in childKeys(child)" :key="k"
                  :class="typeof row[k] === 'number' ? 'font-mono text-right' : ''">
                  <PeekLink v-if="peekCell(child, row, k)" :doctype="peekCell(child, row, k)" :name="row[k]" :label="displayCell(child, row, k)" />
                  <template v-else>{{ displayCell(child, row, k) }}</template>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      </template>
    </template>

    <!-- Lịch sử sửa (Version diffs) — thu gọn mặc định, mỗi log 1 dòng -->
    <div v-if="!isNew && doc?.name" class="sc-card mb-4">
      <button type="button" @click="toggleEditLog"
        class="w-full flex items-center justify-between px-5 py-3 hover:bg-sc-bg">
        <h3 class="font-semibold text-sc-navy">
          <span class="inline-block w-4"><Icon :name="editLogExpanded ? 'chevron-down' : 'chevron-right'" :size="14" /></span>
          <Icon name="history" :size="16" /> Lịch sử sửa<span v-if="editLogLoaded"> ({{ editLog.length }})</span>
        </h3>
        <span class="text-xs text-sc-text-muted">
          {{ editLogExpanded ? 'Bấm để thu gọn' : 'Bấm để xem' }}
        </span>
      </button>

      <div v-if="editLogExpanded" class="px-5 pb-4">
        <div v-if="editLogLoading" class="text-sm text-sc-text-muted py-2">Đang tải...</div>
        <div v-else-if="!editLog.length" class="text-sm text-sc-text-muted py-2">
          Chưa có lần sửa nào được ghi log.
        </div>
        <div v-else class="divide-y divide-sc-border">
          <div v-for="v in editLog" :key="v.name">
            <!-- Dòng tóm tắt — click mở/đóng chi tiết -->
            <button type="button" @click="toggleVersion(v.name)"
              class="w-full flex items-start gap-2 py-2 text-left hover:bg-sc-bg">
              <span class="text-sc-text-muted text-xs mt-0.5 w-3">
                <Icon :name="expandedVersions.has(v.name) ? 'chevron-down' : 'chevron-right'" :size="12" />
              </span>
              <span class="flex-1 min-w-0">
                <span class="text-sm text-sc-text">{{ changeSummary(v) }}</span>
                <span class="block text-xs text-sc-text-muted">
                  {{ v.owner }} · {{ fmtLogTime(v.creation) }}
                </span>
              </span>
            </button>
            <!-- Chi tiết field-level — chỉ khi mở -->
            <table v-if="expandedVersions.has(v.name)"
              class="w-full text-xs mb-2 ml-5">
              <tbody>
                <tr v-for="(c, i) in v.changed" :key="i" class="border-b border-sc-border">
                  <td class="py-1 pr-2 text-sc-text-muted align-top" style="width: 32%">
                    {{ fieldDisplay(c.field) }}
                  </td>
                  <td class="py-1 pr-2 text-sc-danger line-through align-top" style="width: 30%">
                    {{ fmtVal(c.old) }}
                  </td>
                  <td class="py-1 text-sc-success font-medium align-top">
                    <Icon name="arrow-right" :size="14" /> {{ fmtVal(c.new) }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>

    <!-- Related records (reverse lookups) — luôn hiển thị nếu doc tồn tại -->
    <RelatedDocs v-if="!isNew && doc?.name" :doctype="doctype" :name="doc.name" />
  </div>
</template>
