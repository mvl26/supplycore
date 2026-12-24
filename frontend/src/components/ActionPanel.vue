<script setup>
import { fieldLabel } from '../i18n'
// UX-R3-G2-13: ô kết quả — đối tượng lồng (vd theo mức độ) thành "khóa: giá trị", số theo kiểu Việt
const _cell = (v) => v == null || v === '' ? '—'
  : typeof v === 'number' ? v.toLocaleString('vi-VN', { maximumFractionDigits: 3 })
  : typeof v === 'object' ? (Array.isArray(v) ? v.join(', ') : Object.entries(v).map(([a, b]) => `${fieldLabel(a)}: ${b}`).join('; '))
  : v
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ACTIONS } from '../actions'
import { runDocMethod, call } from '../api'
import { useToastStore } from '../stores/toast'
import { useAccessStore } from '../stores/access'
import { useAuthStore } from '../stores/auth'
import Modal from './Modal.vue'
import FieldInput from './FieldInput.vue'
import FormField from './FormField.vue'
import Icon from './Icon.vue'
import { fmtVND } from '../utils'

const router = useRouter()

const props = defineProps({
  doctype: String,
  doc: Object,
  dirty: { type: Boolean, default: false },  // UX-V74-01: form còn thay đổi chưa lưu
})
const emit = defineEmits(['after'])

const toast = useToastStore()
const running = ref(false)
const selected = ref(null)
const args = ref({})
const result = ref(null)
const resultLabel = ref('')
const showResult = ref(false)
const pendingAfter = ref(null)  // emit('after') bị hoãn tới khi đóng modal kết quả

// Action method nào trả về data nhiều → cần show kết quả cho user
const RESULT_ACTIONS = new Set([
  'get_reconciliation_minutes_data',
  'get_investigation_minutes_data',
  'get_count_sheet_print_data',
  'run_audit_trail',
  'compare_stock',
  'detect_anomalies',
  'audit_dispensings_in_period',
  'verify_audit_integrity',
  'create_purchase_orders',
  'get_po_suggestion',
])

function closeResult() {
  showResult.value = false
  // Giờ mới emit('after') để parent reload doc (an toàn — modal đã đóng)
  if (pendingAfter.value) {
    emit('after', pendingAfter.value, result.value)
    pendingAfter.value = null
  }
}

function goToDoc(dt, name) {
  showResult.value = false
  pendingAfter.value = null
  router.push(`/doc/${encodeURIComponent(dt)}/${encodeURIComponent(name)}`)
}

const access = useAccessStore()
const auth = useAuthStore()
// F02: ẩn nút duyệt với người lập (BR01) và nút thao tác kho ngoài phạm vi (BR04) — server vẫn kiểm tra
function allowedByScope(a, d) {
  const me = auth.user?.name
  if (a.selfApproval && me && me !== 'Administrator' && d.owner === me) return false
  if (a.scopeWarehouse) {
    const whs = access.scope?.warehouses
    if (Array.isArray(whs) && !whs.includes(d[a.scopeWarehouse])) return false
  }
  return true
}
const visible = computed(() => {
  const list = ACTIONS[props.doctype] || []
  const d = props.doc || {}
  // UX-W04: action.roles — chỉ hiện cho người có một trong các vai trò (Administrator luôn thấy)
  const roles = auth.user?.roles || []
  const roleOk = (a) => !a.roles || auth.user?.name === 'Administrator' || a.roles.some(r => roles.includes(r))
  // UX-V34-07: vai chỉ xem (Kiểm toán) chỉ thấy nút xem / in / tải; Thông báo thu hồi cần quyền sửa
  const BASE = ['All', 'Guest', 'Desk User', 'SupplyCore User', 'Employee']
  const own = roles.map(r => r.role || r).filter(r => !BASE.includes(r))
  const readOnlyUser = own.length > 0 && own.every(r => r === 'SupplyCore Auditor')
  const VIEW = /^(get_|preview|print|verify_|compare_|detect_|run_audit|check_|load_)/
  const viewOnly = (a) => !!a.download || !!a.route || (a.method && VIEW.test(a.method))
  const writeOk = (a) => viewOnly(a) || (!readOnlyUser
    && (props.doctype !== 'SC Recall Notice' || access.canDoctype(props.doctype, 'write')))
  // UX-V44-08: gói thầu thuộc kế hoạch đã hủy — chỉ còn nút xem / in
  const frozen = !!d.sc_plan_cancelled
  // UX-R13-G1-05: action.needPerm = [doctype, quyền] — chỉ hiện khi người xem có quyền đó theo DocPerm (vd tạo SC Item)
  const permOk = (a) => !a.needPerm || auth.user?.name === 'Administrator' || access.canDoctype(a.needPerm[0], a.needPerm[1] || 'read')
  return list.filter(a => (!a.when || a.when(d, auth.user?.name)) && roleOk(a) && permOk(a) && allowedByScope(a, d) && writeOk(a) && (!frozen || viewOnly(a)))
})

const viewOnlyAction = (a) => !!a.download || !!a.route || (a.method && /^(print|preview|get_|view|download|export)/.test(a.method))
function openAction(a) {
  if (props.dirty && (a.method || a.apiMethod) && !a.allowDirty && !viewOnlyAction(a)) {  // UX-V74-01
    toast.error('Còn thay đổi chưa lưu — bấm Lưu (và sửa lỗi nếu có) trước khi bấm "' + a.label + '".')
    return
  }
  // Nút tải tệp / mở URL (vd: xuất Excel) — mở tab mới
  if (a.download) {
    const u = typeof a.download === 'function' ? a.download(props.doc || {}) : a.download
    if (u) window.open(u, '_blank')
    return
  }
  // Nút navigate thuần — không call server, chỉ router.push
  if (a.route) {
    const r = typeof a.route === 'function' ? a.route(props.doc || {}) : a.route
    if (r) router.push(r)
    return
  }
  // UX-V24-02: args có thể là hàm theo chứng từ (vd mỗi dòng một ô SL duyệt)
  const argList = typeof a.args === 'function' ? a.args(props.doc || {}) : a.args
  if ((argList && argList.length) || a.note) {  // UX-S01/S04: hành động có lời báo trước → mở hộp xác nhận
    selected.value = { ...a, args: argList }
    args.value = {}
    ;(argList || []).forEach(f => { args.value[f.key] = (typeof f.default === 'function' ? f.default(props.doc || {}) : f.default) ?? '' })
  } else {
    runAction(a, {})
  }
}

async function runAction(a, argsObj) {
  // UX-V74-01: lệnh chạy trên bản đã lưu — còn thay đổi chưa lưu thì dừng, tránh mất số vừa nhập mà không báo
  if (props.dirty && (a.method || a.apiMethod) && !a.allowDirty && !viewOnlyAction(a)) {
    toast.error('Còn thay đổi chưa lưu — bấm Lưu (và sửa lỗi nếu có) trước khi bấm "' + a.label + '".')
    return
  }
  running.value = true
  result.value = null
  try {
    let r
    if (a.apiMethod) {
      // Module-level whitelisted function — supplycore.<module>.<func>
      // apiNameArg = key để inject doc name vào payload; null/''/undefined → bỏ qua
      const argKey = a.apiNameArg === undefined ? 'name' : a.apiNameArg
      const payload = { ...argsObj }
      if (argKey && props.doc?.name) payload[argKey] = props.doc.name
      const msg2 = await call(a.apiMethod, payload)
      r = { message: msg2 }
    } else {
      r = await runDocMethod(props.doctype, props.doc.name, a.method, argsObj)
    }
    const msg = r?.message ?? r
    result.value = typeof msg === 'object' ? msg : { result: msg }
    toast.success(typeof a.successMsg === 'function' ? a.successMsg(result.value) : `Đã thực hiện: ${a.label}`)  // UX-R2-G2-07
    selected.value = null

    // Show result modal cho method trả về data
    const methodKey = a.method || (a.apiMethod || '').split('.').pop()
    const isResultAction = RESULT_ACTIONS.has(methodKey)
      && result.value && typeof result.value === 'object'
    // UX-R6-R6-G4-05: hành động có leaveTo (vd giao cảnh báo cho người khác, mất quyền xem) → rời trang, không tải lại chứng từ
    const leave = typeof a.leaveTo === 'function' ? a.leaveTo(result.value) : a.leaveTo
    if (leave) {
      router.push(leave)
      return
    }
    if (isResultAction) {
      resultLabel.value = a.label
      showResult.value = true
      // Hoãn emit('after') — nếu emit ngay, parent reload doc làm ActionPanel
      // unmount → modal kết quả biến mất. Emit khi user đóng modal.
      pendingAfter.value = a
    } else {
      emit('after', a, result.value)
    }

    // Auto-navigate nếu action có navigateOnSuccess
    if (a.navigateOnSuccess && result.value) {
      const nav = a.navigateOnSuccess
      // UX-R5-G4-02: hàm trả về tên chứng từ (chuỗi) cũng mở được chứng từ vừa tạo
      // UX-R6-R6-G4-02: hàm trả chuỗi được bọc thành { result } → lấy result khi không có khóa nav.from
      const target = typeof result.value === 'string' ? result.value : (result.value[nav.from] ?? result.value.result)
      if (nav.type === 'doc' && nav.from && target) {
        setTimeout(() => {
          router.push(`/doc/${encodeURIComponent(nav.dt)}/${encodeURIComponent(target)}`)
        }, 600)
      }
    }
    // UX-V54-08: thao tác tạo chứng từ (danh sách tên trả về) — mở chứng từ vừa tạo
    else if (a.openCreated && Array.isArray(r?.message ?? r) && (r?.message ?? r).length) {
      const names = (r?.message ?? r).map(x => x?.name || x)
      const dt = encodeURIComponent(a.openCreated)
      setTimeout(() => {
        router.push(names.length === 1 ? `/doc/${dt}/${encodeURIComponent(names[0])}`
          : `/list/${dt}?f=${encodeURIComponent(JSON.stringify([['name', 'in', names]]))}&fl=${encodeURIComponent('Vừa tạo')}`)
      }, 600)
    }
    // UX-V48-09: tạo đơn mua từ đề nghị — mở đơn vừa tạo (nhiều đơn: danh sách đơn mua)
    else if (Array.isArray(result.value?.created_pos) && result.value.created_pos.length) {
      const pos = result.value.created_pos.map(x => x?.name || x)
      setTimeout(() => {
        router.push(pos.length === 1 ? `/doc/SC%20Purchase%20Order/${encodeURIComponent(pos[0])}`
          : `/list/SC%20Purchase%20Order?f=${encodeURIComponent(JSON.stringify([['name', 'in', pos]]))}&fl=${encodeURIComponent('Đơn mua vừa tạo')}`)
      }, 600)
    }
    // Auto-navigate cho các method có URL field trả về
    else if (result.value?.url) {
      const url = result.value.url
      const m = url.match(/\/supplycore\/(doc|list)\/([^/]+)(?:\/(.+))?/)
      if (m) {
        setTimeout(() => {
          router.push(`/${m[1]}/${m[2]}${m[3] ? '/' + m[3] : ''}`)
        }, 600)
      }
    }
  } catch (e) {
    toast.error(e.message)
  } finally {
    running.value = false
  }
}

// UX-R10-G3-08: ô bắt buộc còn trống (kể cả chỉ có khoảng trắng) → nút Xác nhận mờ (vd lý do mở lại kỳ)
const missingRequired = computed(() => (selected.value?.args || []).some(f => f.required
  && (args.value[f.key] == null || String(args.value[f.key]).trim() === '')))

function confirmModal() {
  if (!selected.value) return
  // Validate required
  for (const f of selected.value.args || []) {
    if (f.required && (args.value[f.key] === '' || args.value[f.key] == null)) {
      toast.warning(`Vui lòng nhập ${f.label}`)
      return
    }
  }
  runAction(selected.value, args.value)
}

const btnClass = {
  primary:   'sc-btn-primary',
  secondary: 'sc-btn-secondary',
  success:   'bg-sc-success hover:bg-green-700 text-white px-4 py-2 rounded-md font-medium',
  warning:   'bg-sc-warning hover:bg-amber-600 text-white px-4 py-2 rounded-md font-medium',
  danger:    'bg-sc-danger hover:bg-red-700 text-white px-4 py-2 rounded-md font-medium',
}
</script>

<template>
  <div v-if="visible.length" class="sc-card p-5 mb-4">
    <h3 class="font-semibold text-sc-navy mb-3 flex items-center gap-2">
      <Icon name="zap" :size="18" /> Hành động khả dụng
    </h3>
    <div class="flex flex-wrap gap-2">
      <button v-for="a in visible" :key="a.method || a.apiMethod || a.label"
        @click="openAction(a)" :disabled="running"
        :class="[btnClass[a.variant] || 'sc-btn-secondary',
                 'inline-flex items-center gap-1.5 text-sm disabled:opacity-50']">
        <Icon v-if="a.icon" :name="a.icon" :size="15" />
        {{ a.label }}
      </button>
    </div>
  </div>

  <Modal :open="!!selected" :title="selected ? selected.label : ''" size="md"
    @close="selected = null">
    <div class="space-y-3">
      <div v-if="selected?.note" class="text-sm text-sc-text bg-amber-50 border border-amber-200 rounded-md p-3 whitespace-pre-line">{{
        typeof selected.note === 'function' ? selected.note(doc || {}) : selected.note }}</div>
      <template v-for="f in selected?.args || []" :key="f.key">
        <!-- UX-V43-04: tham số tệp (bản scan) dùng ô đính kèm riêng tư -->
        <FormField v-if="f.type === 'attach'" :field="{ name: f.key, label: f.label, type: 'Attach', required: f.required }"
          :model-value="args[f.key]" @update:model-value="v => args[f.key] = v" />
        <FormField v-else-if="f.type === 'link'" :field="{ name: f.key, label: f.label, type: 'Link', linkTo: f.linkTo, required: f.required }"
          :model-value="args[f.key]" @update:model-value="v => args[f.key] = v" />
        <FieldInput v-else v-model="args[f.key]"
          :label="f.label" :type="f.type || 'text'"
          :options="typeof f.options === 'function' ? f.options(doc || {}) : f.options" :required="f.required" :hint="f.hint" />
      </template>
    </div>
    <template #footer>
      <button @click="selected = null" class="sc-btn-secondary text-sm">Quay lại</button>
      <button @click="confirmModal" :disabled="running || missingRequired" :title="missingRequired ? 'Nhập đủ các ô bắt buộc' : ''"
        :class="[btnClass[selected?.variant] || 'sc-btn-primary', 'text-sm']">
        {{ running ? 'Đang chạy...' : 'Xác nhận' }}
      </button>
    </template>
  </Modal>

  <!-- Result viewer modal — hiển thị kết quả structured của action data-rich -->
  <Modal :open="showResult" :title="`Kết quả: ${resultLabel}`" size="lg"
    @close="closeResult">
    <div v-if="result" class="space-y-3 text-sm">
      <!-- Anomalies / findings array -->
      <div v-if="result.anomalies && Array.isArray(result.anomalies)">
        <div class="font-semibold mb-2 flex items-center gap-2"><Icon name="alert-triangle" :size="16" /> Bất thường phát hiện ({{ result.anomalies.length }})</div>
        <div v-if="!result.anomalies.length" class="text-sc-text-muted italic">
          Không có bất thường nào.
        </div>
        <div v-else class="space-y-2">
          <div v-for="(a, i) in result.anomalies" :key="i"
            class="border-l-4 border-amber-500 bg-amber-50 p-2 rounded">
            <div class="font-medium text-amber-900">{{ a.type || a.kind || 'Anomaly' }}</div>
            <div class="text-xs text-amber-800 mt-1">
              <template v-for="(v, k) in a" :key="k">
                <div v-if="k !== 'type' && k !== 'kind'"><strong>{{ k }}:</strong> {{ v }}</div>
              </template>
            </div>
          </div>
        </div>
      </div>

      <!-- Audit trail entries -->
      <div v-else-if="result.entries && Array.isArray(result.entries)">
        <div class="font-semibold mb-2 flex items-center gap-2"><Icon name="clipboard-list" :size="16" /> Audit Trail — {{ result.entries.length }} entries</div>
        <div class="bg-sc-bg p-2 rounded text-xs grid grid-cols-3 gap-2 mb-2">
          <div>Tổng: <strong>{{ result.total_entries ?? result.entries.length }}</strong></div>
          <div>Suspicious: <strong>{{ result.suspicious_count ?? 0 }}</strong></div>
          <div>Users: <strong>{{ result.unique_users ?? '—' }}</strong></div>
        </div>
        <div class="max-h-96 overflow-y-auto">
          <table class="text-xs w-full">
            <thead class="bg-sc-bg sticky top-0">
              <tr>
                <th class="p-1 text-left">Thời gian</th>
                <th class="p-1 text-left">Người dùng</th>
                <th class="p-1 text-left">Thao tác</th>
                <th class="p-1 text-left">Chứng từ</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(e, i) in result.entries.slice(0, 200)" :key="i" class="border-t">
                <td class="p-1 font-mono">{{ e.timestamp || e.creation }}</td>
                <td class="p-1">{{ e.user || e.owner }}</td>
                <td class="p-1">{{ e.action || e.event }}</td>
                <td class="p-1 font-mono">{{ e.doctype }} {{ e.docname || e.name }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Stock comparison -->
      <div v-else-if="result.theoretical_qty != null || result.variance_qty != null">
        <div class="font-semibold mb-2 flex items-center gap-2"><Icon name="git-compare" :size="16" /> So sánh tồn kho</div>
        <div class="grid grid-cols-2 gap-3">
          <div class="border rounded p-2">
            <div class="text-xs text-sc-text-muted">SL lý thuyết</div>
            <div class="text-lg font-mono font-bold">{{ result.theoretical_qty }}</div>
          </div>
          <div class="border rounded p-2">
            <div class="text-xs text-sc-text-muted">SL thực tế</div>
            <div class="text-lg font-mono font-bold">{{ result.actual_qty }}</div>
          </div>
          <div class="border rounded p-2" :class="result.variance_qty != 0 ? 'border-red-300 bg-red-50' : ''">
            <div class="text-xs text-sc-text-muted">Chênh lệch SL</div>
            <div class="text-lg font-mono font-bold"
              :class="result.variance_qty != 0 ? 'text-red-700' : ''">
              {{ result.variance_qty > 0 ? '+' : '' }}{{ result.variance_qty }}
            </div>
          </div>
          <div class="border rounded p-2" :class="result.variance_value != 0 ? 'border-red-300 bg-red-50' : ''">
            <div class="text-xs text-sc-text-muted">Chênh lệch giá trị</div>
            <div class="text-lg font-mono font-bold"
              :class="result.variance_value != 0 ? 'text-red-700' : ''">
              {{ fmtVND(result.variance_value || 0) }}
            </div>
          </div>
        </div>
      </div>

      <!-- Minutes data (biên bản) -->
      <div v-else-if="result.title || result.header_title">
        <div class="font-semibold text-base mb-2">{{ result.title || result.header_title }}</div>
        <div v-if="result.summary" class="bg-sc-bg p-3 rounded mb-3">
          <div class="grid grid-cols-2 gap-2 text-xs">
            <template v-for="(v, k) in result.summary" :key="k">
              <div class="text-sc-text-muted">{{ k }}:</div>
              <div class="font-mono">{{ v }}</div>
            </template>
          </div>
        </div>
        <div v-if="result.rows || result.items" class="overflow-x-auto">
          <table class="text-xs w-full">
            <thead class="bg-sc-bg">
              <tr>
                <th v-for="k in Object.keys((result.rows || result.items)[0] || {})" :key="k"
                  class="p-1 text-left">{{ k }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in (result.rows || result.items).slice(0, 100)" :key="i" class="border-t">
                <td v-for="k in Object.keys(row)" :key="k"
                  class="p-1 whitespace-nowrap">{{ row[k] }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Recovery / Dispensing audit summary -->
      <div v-else-if="result.audited != null || result.notified != null || result.recipients != null">
        <div class="font-semibold mb-2 flex items-center gap-2"><Icon name="bar-chart" :size="16" /> Tổng hợp</div>
        <div class="grid grid-cols-2 gap-2">
          <div v-for="(v, k) in result" :key="k" class="border rounded p-2">
            <div class="text-xs text-sc-text-muted">{{ k }}</div>
            <div class="font-mono">{{ Array.isArray(v) ? v.length + ' items' : (typeof v === 'object' ? JSON.stringify(v).slice(0, 80) : v) }}</div>
          </div>
        </div>
      </div>

      <!-- Tạo PO từ MR — hiển thị mọi PO đã tạo + item từng PO + unmatched -->
      <div v-else-if="result.groups && Array.isArray(result.groups)">
        <div class="bg-sc-bg p-3 rounded mb-3 grid grid-cols-2 gap-2 text-xs">
          <div>Dòng yêu cầu: <strong>{{ result.summary?.mr_items ?? '—' }}</strong></div>
          <div>Đã đưa vào PO: <strong>{{ result.summary?.grouped_items ?? '—' }}</strong></div>
          <div>Số PO tạo: <strong>{{ result.created_pos?.length ?? 0 }}</strong></div>
          <div :class="result.summary?.unmatched_items ? 'text-sc-danger font-semibold' : ''">
            Chưa khớp hợp đồng khung: <strong>{{ result.summary?.unmatched_items ?? 0 }}</strong>
          </div>
        </div>

        <div v-if="!result.created_pos?.length" class="text-sm text-sc-text-muted italic mb-3">
          Chưa tạo PO nào (xem preview bên dưới).
        </div>

        <div class="space-y-3">
          <div v-for="(g, gi) in result.groups" :key="gi"
            class="border border-sc-border rounded">
            <div class="bg-sc-bg px-3 py-2 flex items-center justify-between">
              <div class="text-sm">
                <button v-if="g.po_name" type="button"
                  @click="goToDoc('SC Purchase Order', g.po_name)"
                  class="font-mono font-semibold text-sc-royal hover:underline">
                  {{ g.po_name }}
                </button>
                <span v-else class="font-mono text-sc-text-muted">(chưa tạo)</span>
                <span class="text-xs text-sc-text-muted ml-2">
                  NCC {{ g.supplier_name || g.supplier }} · HĐ khung {{ g.framework_contract }}
                </span>
              </div>
              <span class="text-xs font-mono">
                {{ fmtVND(g.subtotal || 0) }}
              </span>
            </div>
            <table class="text-xs w-full">
              <thead class="text-sc-text-muted">
                <tr>
                  <th class="p-1.5 text-left">Vật tư</th>
                  <th class="p-1.5 text-right">SL</th>
                  <th class="p-1.5 text-left">ĐVT</th>
                  <th class="p-1.5 text-right">Đơn giá</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(it, ii) in g.items" :key="ii" class="border-t border-sc-border">
                  <td class="p-1.5 font-mono">{{ it.item }}</td>
                  <td class="p-1.5 text-right">{{ it.qty }}</td>
                  <td class="p-1.5">{{ it.uom }}</td>
                  <td class="p-1.5 text-right">{{ fmtVND(it.rate || 0) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div v-if="result.unmatched_items?.length"
          class="mt-3 border-l-4 border-amber-500 bg-amber-50 p-2 rounded">
          <div class="font-semibold text-amber-900 text-sm mb-1">
            ⚠ {{ result.unmatched_items.length }} vật tư chưa có hợp đồng khung phù hợp — chưa vào đơn mua
          </div>
          <div v-for="(u, ui) in result.unmatched_items" :key="ui"
            class="text-xs text-amber-800">
            {{ u.item }} (SL {{ u.qty }} {{ u.uom }}) — {{ u.reason }}
          </div>
        </div>
      </div>

      <!-- UX-V68-04: kết quả có danh sách dòng (vd dữ liệu in phiếu kiểm kê) → bảng dễ đọc -->
      <div v-else-if="Array.isArray(result?.items) && result.items.length && typeof result.items[0] === 'object'" class="overflow-x-auto">
        <table class="text-xs w-full">
          <thead class="text-sc-text-muted">
            <tr><th class="p-1.5 text-left">#</th>
              <th v-for="k in Object.keys(result.items[0])" :key="k" class="p-1.5 text-left">{{ fieldLabel(k) }}</th></tr>
          </thead>
          <tbody>
            <tr v-for="(it, ii) in result.items" :key="ii" class="border-t border-sc-border">
              <td class="p-1.5 text-sc-text-muted">{{ ii + 1 }}</td>
              <td v-for="k in Object.keys(result.items[0])" :key="k" class="p-1.5">{{ it[k] ?? '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <!-- UX-R3-G2-13: kết quả là danh sách dòng (vd Audit Trail) → bảng -->
      <div v-else-if="Array.isArray(result) && result.length && typeof result[0] === 'object'" class="overflow-x-auto max-h-[60vh]">
        <div class="text-xs text-sc-text-muted mb-1">{{ result.length }} dòng</div>
        <table class="text-xs w-full">
          <thead class="text-sc-text-muted">
            <tr><th class="p-1.5 text-left">#</th>
              <th v-for="k in Object.keys(result[0])" :key="k" class="p-1.5 text-left">{{ fieldLabel(k) }}</th></tr>
          </thead>
          <tbody>
            <tr v-for="(it, ii) in result" :key="ii" class="border-t border-sc-border">
              <td class="p-1.5 text-sc-text-muted">{{ ii + 1 }}</td>
              <td v-for="k in Object.keys(result[0])" :key="k" class="p-1.5">{{ _cell(it[k]) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else-if="Array.isArray(result) && !result.length" class="text-sm text-sc-text-muted">Không có dòng nào.</div>
      <!-- UX-R3-G2-13: kết quả là các chỉ số (vd Phát hiện bất thường) → bảng hai cột -->
      <table v-else-if="result && typeof result === 'object' && !Array.isArray(result)" class="text-sm w-full">
        <tbody>
          <tr v-for="(v, k) in result" :key="k" class="border-t border-sc-border">
            <td class="p-1.5 text-sc-text-muted">{{ fieldLabel(k) }}</td>
            <td class="p-1.5">{{ _cell(v) }}</td>
          </tr>
        </tbody>
      </table>
      <!-- Generic fallback: pretty JSON -->
      <details v-else>
        <summary class="cursor-pointer text-sc-text-muted text-xs">Xem raw JSON</summary>
        <pre class="text-xs bg-gray-50 p-2 rounded overflow-x-auto mt-2">{{ JSON.stringify(result, null, 2) }}</pre>
      </details>
    </div>
    <template #footer>
      <button @click="closeResult" class="sc-btn-primary text-sm">Đóng</button>
    </template>
  </Modal>
</template>
