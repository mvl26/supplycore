<script setup>
// F03 — khối Phê duyệt dùng chung: các bậc, nút Trình duyệt / Duyệt / Từ chối, lịch sử duyệt.
// Quyền thao tác do server tính (approval.info) — client chỉ hiển thị.
import { ref, watch, computed } from 'vue'
import { approval as api, getDoc } from '../api'
import { useToastStore } from '../stores/toast'
import Icon from './Icon.vue'
import Modal from './Modal.vue'
import { fmtVND, fmtDateTime } from '../utils'
import { askConfirm } from '../stores/confirm'
import { useApprovalStore } from '../stores/approval'
import { useRouter } from 'vue-router'

const props = defineProps({
  doctype: { type: String, required: true },
  name: { type: String, required: true },
  compact: { type: Boolean, default: false },   // mobile: ẩn lịch sử dài
  reloadKey: { type: [String, Number], default: '' },
  dirty: { type: Boolean, default: false },   // UX-V50-02: biểu mẫu còn thay đổi chưa lưu
})
const emit = defineEmits(['changed', 'info'])
const toast = useToastStore()
const router = useRouter()

const info = ref(null)
const busy = ref(false)
const dialog = ref(null)       // 'approve' | 'reject'
const comment = ref('')

async function load() {
  try { info.value = await api.info(props.doctype, props.name) } catch { info.value = null }
  emit('info', info.value)  // UX-R10-G3-06
}
watch(() => [props.doctype, props.name, props.reloadKey], load, { immediate: true })

const STATUS_CLASS = { 'Nháp': 'b', 'Chờ duyệt': 'o', 'Đã duyệt': 'g', 'Từ chối': 'r' }
const ACTION_ICON = { 'Trình duyệt': 'send', 'Duyệt': 'check-circle', 'Từ chối': 'x-circle', 'Trả lại': 'rotate-cw', 'Ủy quyền': 'users' }
const ROLE_LABEL = {
  'SupplyCore Manager': 'Trưởng phòng VT / Trưởng khoa Dược (QL)', 'SupplyCore Executive': 'Giám đốc (GĐ)',
  'SupplyCore Accountant': 'Kế toán', 'SupplyCore Purchaser': 'Mua sắm',
  'SupplyCore Council Member': 'Hội đồng', 'SupplyCore Storekeeper': 'Thủ kho', 'SupplyCore Ward Staff': 'Điều dưỡng khoa',
  'QC Officer': 'Kiểm nhập (QC)', 'SupplyCore Auditor': 'Kiểm soát', 'Chemical Safety Officer': 'An toàn hóa chất', 'SupplyCore Chemical Safety': 'An toàn hóa chất', 'SupplyCore Chief Accountant': 'Kế toán trưởng',
}
const roleLabel = (r) => ROLE_LABEL[r] || r

function stepState(s) {
  const st = info.value?.status
  if (st === 'Đã duyệt') return 'done'
  if (st === 'Chờ duyệt') {
    if (s.step_no < info.value.current_step) return 'done'
    if (s.step_no === info.value.current_step) return 'now'
  }
  if (st === 'Từ chối' && s.step_no === info.value.current_step) return 'rej'
  return ''
}
const fmtAmount = (s) => {
  if (s.forced) return 'bắt buộc theo loại đơn (khẩn cấp / ngoài hợp đồng), không theo số tiền'  // UX-V38-07
  if (!s.amount_from && !s.amount_to) return ''
  if (s.amount_from && s.amount_to) return `${fmtVND(s.amount_from)} – dưới ${fmtVND(s.amount_to)}`
  return s.amount_from ? `từ ${fmtVND(s.amount_from)}` : `dưới ${fmtVND(s.amount_to)}`
}

let _okMsg = 'Đã duyệt'
async function run(fn, okMsg) {
  busy.value = true
  try {
    info.value = await fn()
    emit('info', info.value)  // UX-R10-G3-06
    // UX-D15-03: duyệt xong nhưng ghi sổ không được — chứng từ quay về Chờ duyệt, báo lỗi thay vì "Đã duyệt"
    // UX-R4-G4-07: dùng đúng câu máy chủ (một lần, cùng đuôi gợi ý) — máy chủ đã bỏ thông báo trùng
    if (info.value?.post_error) toast.error(info.value.post_error_text || `Chưa ghi sổ được: ${info.value.post_error}. Sửa lỗi rồi duyệt lại.`)
    // UX-R6-R6-G3-01: duyệt xong nhưng ngày chứng từ lùi quá giới hạn → chờ Kế toán trưởng ghi sổ kèm lý do
    else if (info.value?.backdate_handoff) toast.warning('Đã duyệt — ngày chứng từ lùi quá giới hạn, đã chuyển Kế toán trưởng ghi sổ (nhập lý do ghi lùi ngày).')
    else toast.success(typeof okMsg === 'function' ? okMsg() : okMsg)
    dialog.value = null
    comment.value = ''
    emit('changed', info.value)
    useApprovalStore().refresh()  // UX-V21-05: số "Chờ tôi duyệt" trên menu giảm ngay
  } catch (e) {
    toast.error(e.message)
  } finally { busy.value = false }
}
const submitForApproval = () => {
  // UX-V50-02: không trình bản đã lưu trước đó khi màn hình đang hiện số khác
  if (props.dirty) { toast.error('Còn thay đổi chưa lưu — bấm Lưu (và sửa lỗi nếu có) trước khi trình duyệt.'); return }
  return run(() => api.submit(props.doctype, props.name),  // UX-V102-04: miễn duyệt → ghi sổ ngay
    () => ['Đã duyệt', 'Approved'].includes(info.value?.status) ? 'Đã duyệt và ghi sổ' : 'Đã trình duyệt')
}
async function withdraw() {
  const sent = info.value?.post_submit
  if (!await askConfirm({ title: info.value?.status === 'Từ chối' ? 'Sửa để trình lại?' : 'Rút lại để sửa?', message: sent
      ? 'Bản đã trình được hủy và hệ thống lập bản sửa đổi nháp để sửa; sửa xong trình duyệt lại từ bậc 1.'
      : 'Chứng từ về Nháp; các lượt duyệt đã có không còn hiệu lực, sửa xong phải trình duyệt lại từ bậc 1.', confirmText: 'Rút lại' })) return
  await run(() => api.withdraw(props.doctype, props.name), sent ? 'Đã rút lại — mở bản sửa đổi nháp' : 'Đã rút lại — chứng từ về Nháp')
  // UX-V23-04: chứng từ duyệt sau khi gửi → mở bản sửa đổi nháp
  if (info.value?.amended_to) router.push(`/doc/${encodeURIComponent(props.doctype)}/${encodeURIComponent(info.value.amended_to)}`)
}
function confirmDialog() {
  if (dialog.value === 'return') {
    if (!comment.value.trim()) { toast.error('Nhập lý do trả về'); return }
    return run(() => api.returnToOwner(props.doctype, props.name, comment.value), 'Đã trả về người lập')
  }
  if (dialog.value === 'reject') {
    if (info.value.require_comment_on_reject && !comment.value.trim()) { toast.error('Nhập lý do từ chối'); return }
    return run(() => api.reject(props.doctype, props.name, comment.value, info.value?.current_step), 'Đã từ chối')
  }
  // UX-V79: đơn mua duyệt bậc cuối — nói rõ đã gửi NCC hay chưa (máy chưa cấu hình email thì chưa gửi)
  _okMsg = 'Đã duyệt'
  return run(async () => {
    const r = await api.approve(props.doctype, props.name, comment.value, info.value?.current_step)
    if (props.doctype === 'SC Purchase Order') {
      try {
        const po = await getDoc(props.doctype, props.name)
        if (po?.docstatus === 1) _okMsg = po.sent_to_supplier_at ? 'Đã duyệt và gửi đơn cho NCC' : 'Đã duyệt — đơn CHƯA gửi NCC (chưa cấu hình email): in đơn gửi NCC hoặc bấm Gửi đơn cho NCC khi có email'
      } catch (e) { /* chỉ để chọn câu báo */ }
    }
    return r
  }, () => _okMsg)
}
const lastLogs = computed(() => {
  const l = info.value?.log || []
  return props.compact ? l.slice(-3) : l
})
</script>

<template>
  <section v-if="info?.enabled" class="sc-appr" aria-label="Phê duyệt">
    <header>
      <h3><Icon name="approve" :size="18" /> Phê duyệt</h3>
      <!-- UX-V64-08: chứng từ đã hủy — không hiện "Đã duyệt" như còn hiệu lực -->
      <span v-if="info.docstatus === 2" class="sc-pill">Đã duyệt — chứng từ đã hủy</span>
      <!-- UX-R10-G3-12: trả lại người lập sửa → "Đã trả lại" (không "Từ chối" như bị bác hẳn) -->
      <span v-else class="sc-pill" :class="info.returned ? 'o' : STATUS_CLASS[info.status]">{{ info.returned ? 'Đã trả lại' : info.status }}</span>
      <span v-if="info.rule" class="muted">Quy tắc: {{ info.rule }}</span>
      <div class="acts">
        <button v-if="info.can_submit_for_approval" class="sc-btn-primary text-sm" :disabled="busy" @click="submitForApproval">
          <Icon name="send" :size="14" /> {{ info.status === 'Từ chối' ? 'Trình lại' : 'Trình duyệt' }}
        </button>
        <!-- UX-V15-02: người lập rút lại để sửa (khóa nội dung khi đang duyệt) -->
        <button v-if="info.can_withdraw && !info.can_approve" class="sc-btn-secondary text-sm" :disabled="busy" @click="withdraw">
          <Icon name="rotate-cw" :size="14" /> {{ info.status === 'Từ chối' ? 'Sửa để trình lại' : 'Rút lại để sửa' }}
        </button>
        <!-- UX-V10-01: đã duyệt nhưng chưa ghi sổ được → trả về người lập sửa hoặc xóa -->
        <button v-if="info.can_return" class="sc-btn-secondary text-sm danger" :disabled="busy" @click="dialog = 'return'">
          <Icon name="rotate-cw" :size="14" /> Trả về người lập
        </button>
        <template v-if="info.can_approve">
          <button class="sc-btn-primary text-sm" :disabled="busy" @click="dialog = 'approve'">
            <Icon name="check" :size="14" /> Duyệt
          </button>
          <button class="sc-btn-secondary text-sm danger" :disabled="busy" @click="dialog = 'reject'">
            <Icon name="x" :size="14" /> Từ chối
          </button>
        </template>
      </div>
    </header>

    <div v-for="w in info.warnings || []" :key="w" class="warn"><Icon name="alert-triangle" :size="14" /> {{ w }}</div>
    <p v-if="info.status === 'Chờ duyệt' && !info.can_approve && info.reason" class="why">
      <Icon name="info" :size="14" /> {{ info.reason }}
    </p>
    <p v-if="info.on_behalf_of && info.can_approve" class="why">
      <Icon name="users" :size="14" /> Anh/chị duyệt thay {{ info.on_behalf_of }} (ủy quyền)
    </p>

    <ol v-if="info.steps?.length" class="steps">
      <li v-for="s in info.steps" :key="s.step_no" :class="stepState(s)">
        <span class="n">{{ s.step_no }}</span>
        <div>
          <b>{{ roleLabel(s.role) }}</b>
          <small>{{ [fmtAmount(s), s.sla_hours ? `SLA ${s.sla_hours} giờ` : ''].filter(Boolean).join(' · ') }}</small>
        </div>
      </li>
    </ol>
    <!-- UX-R10-G3-11: luồng duyệt chưa xác định được (vd hóa đơn chưa chọn thuế suất) — không hiện bậc tạm -->
    <p v-else-if="info.preview_pending" class="muted">{{ info.preview_pending }}</p>
    <p v-else-if="info.status === 'Nháp'" class="muted">Không có quy tắc duyệt áp dụng — chứng từ được duyệt ngay khi trình.</p>
    <p v-if="(info.status === 'Nháp' || (['SC Dispensing Request', 'SC Transfer Request'].includes(doctype) && info.status === 'Chờ duyệt')) && info.auto_submit && info.steps?.length" class="muted small"><!-- UX-V88-06 -->
      <!-- UX-V87-04: yêu cầu cấp phát / chuyển kho — duyệt xong chưa trừ kho -->
      <template v-if="['SC Dispensing Request', 'SC Transfer Request'].includes(doctype)">Duyệt xong bậc cuối, yêu cầu tự chuyển sang Đã duyệt; kho còn phải lập {{ doctype === 'SC Dispensing Request' ? 'phiếu xuất' : 'phiếu chuyển' }} và ghi sổ kho thì mới trừ tồn.</template>
      <template v-else>Duyệt xong bậc cuối, hệ thống tự ghi sổ.</template>
    </p>

    <div v-if="lastLogs.length" class="log">
      <h4>Lịch sử duyệt</h4>
      <ul>
        <li v-for="(l, i) in lastLogs" :key="i" :class="l.action === 'Từ chối' ? 'rej' : ''">
          <Icon :name="ACTION_ICON[l.action] || 'dot'" :size="14" />
          <div>
            <b>{{ l.action }}</b><template v-if="l.step_no"> · bậc {{ l.step_no }}</template>
            — {{ l.user_name || l.user }}
            <small>{{ fmtDateTime(l.at) }}</small>
            <p v-if="l.comment">{{ l.comment }}</p>
          </div>
        </li>
      </ul>
    </div>

    <Modal :open="!!dialog" :title="dialog === 'return' ? 'Trả về người lập' : dialog === 'reject' ? 'Từ chối chứng từ' : 'Duyệt chứng từ'" @close="dialog = null">
      <p v-if="dialog === 'return'" class="muted mb-2">Chứng từ về trạng thái Từ chối: người lập sửa rồi trình lại, hoặc xóa nháp.</p>
      <label class="sc-label" for="appr-cmt">
        {{ dialog === 'return' ? 'Lý do trả về' : dialog === 'reject' ? 'Lý do từ chối' : 'Ý kiến (không bắt buộc)' }}
        <span v-if="dialog === 'return' || (dialog === 'reject' && info.require_comment_on_reject)" class="text-sc-danger">*</span>
      </label>
      <textarea id="appr-cmt" v-model="comment" rows="3" class="sc-input w-full" />
      <template #footer>
        <button class="sc-btn-secondary text-sm" @click="dialog = null">Quay lại</button>
        <button class="text-sm" :class="dialog !== 'approve' ? 'bg-sc-danger hover:bg-red-700 text-white px-4 py-2 rounded-md font-medium' : 'sc-btn-primary'" :disabled="busy" @click="confirmDialog">
          {{ busy ? 'Đang xử lý…' : (dialog === 'return' ? 'Trả về' : dialog === 'reject' ? 'Từ chối' : 'Duyệt') }}
        </button>
      </template>
    </Modal>
  </section>
</template>

<style scoped>
.sc-appr { background: rgb(var(--c-surface)); border: 1px solid rgb(var(--c-border)); border-radius: 12px; padding: 16px 18px; margin-bottom: 16px; }
header { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
h3 { display: flex; gap: 8px; align-items: center; font-weight: 600; font-size: 15px; margin: 0; }
.acts { margin-left: auto; display: flex; gap: 8px; }
.danger { color: rgb(var(--c-danger)); }
.muted { color: rgb(var(--c-text-muted)); font-size: 13px; }
.small { font-size: 12px; margin-top: 6px; }
.warn { display: flex; gap: 6px; align-items: flex-start; margin-top: 10px; font-size: 13px; padding: 8px 10px; border-radius: 8px;
  background: rgb(var(--c-warning) / .1); color: rgb(var(--c-text)); border: 1px solid rgb(var(--c-warning) / .4); }
.why { display: flex; gap: 6px; align-items: center; margin-top: 10px; font-size: 13px; color: rgb(var(--c-text-muted)); }
.steps { display: flex; flex-wrap: wrap; gap: 8px; list-style: none; padding: 0; margin: 14px 0 0; }
.steps li { display: flex; gap: 10px; align-items: center; padding: 8px 12px; border: 1px solid rgb(var(--c-border)); border-radius: 10px; min-width: 180px; }
.steps li small { display: block; color: rgb(var(--c-text-muted)); font-size: 12px; }
.steps .n { width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center; font-size: 12px; font-weight: 600; background: rgb(var(--c-border)); }
.steps li.done { border-color: rgb(var(--c-success) / .5); }
.steps li.done .n { background: rgb(var(--c-success)); color: #fff; }
.steps li.now { border-color: rgb(var(--c-warning) / .7); background: rgb(var(--c-warning) / .08); }
.steps li.now .n { background: rgb(var(--c-warning)); color: #fff; }
.steps li.rej .n { background: rgb(var(--c-danger)); color: #fff; }
.log { margin-top: 14px; border-top: 1px solid rgb(var(--c-border)); padding-top: 10px; }
.log h4 { font-size: 13px; font-weight: 600; margin: 0 0 6px; }
.log ul { list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }
.log li { display: flex; gap: 8px; font-size: 13px; }
.log li small { color: rgb(var(--c-text-muted)); margin-left: 6px; }
.log li p { margin: 2px 0 0; color: rgb(var(--c-text-muted)); }
.log li.rej b { color: rgb(var(--c-danger)); }
</style>
