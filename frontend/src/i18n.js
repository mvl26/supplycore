import { reactive } from 'vue'
// Dịch field-key (snake_case từ backend) sang nhãn tiếng Việt.
// Dùng cho phần xem chi tiết DocView khi không có schema label sẵn.

const FIELD_LABEL = {
  value: 'Giá trị', balance_qty: 'Tồn sau', qty_change: 'SL thay đổi',  // UX-V17-05
  substitute_for: 'Thay cho',
  confirmed_on: 'Xác nhận lúc',
  confirmed: 'Đã xác nhận',
  dissent: 'Bảo lưu ý kiến',
  opinion: 'Ý kiến',
  role_in_council: 'Vai trò trong hội đồng',
  member: 'Thành viên',
  return_receipt: 'Phiếu trả NCC',
  conclusion: 'Kết luận',
  // UX-R06: phiếu xác nhận nhận hàng
  received_on: 'Lúc nhận', supplier_invoice_no: 'Số HĐ NCC', chem_safety_confirmed_on: 'ATHC xác nhận lúc', has_chemical: 'Có hóa chất', has_hazardous: 'Có hóa chất nguy hiểm', received_by: 'Người nhận', stock_entries: 'Phiếu kho phát sinh', in_transit_wh: 'Kho đang chuyển', shortage_resolved_by: 'Người xử lý phần thiếu', stock_entry: 'Phiếu kho',
  // Generic
  status: 'Trạng thái', docstatus: 'Trạng thái CT',
  name: 'Mã', doctype: 'Loại CT', idx: 'Thứ tự',
  owner: 'Người tạo', creation: 'Ngày tạo',
  modified: 'Cập nhật', modified_by: 'Người sửa',
  posting_time: 'Giờ hạch toán', creator: 'Người tạo', ip_address: 'Địa chỉ IP',  // UX-R4-G2-07: cột Audit trail
  comment: 'Ghi chú', remark: 'Diễn giải', remarks: 'Diễn giải',
  // Item / Master
  item: 'Vật tư', item_code: 'Mã vật tư', item_name: 'Tên vật tư',
  item_group: 'Nhóm vật tư', uom: 'ĐVT', stock_uom: 'ĐVT tồn',
  is_stock_item: 'Có tồn kho', has_batch_no: 'Có lô',
  safety_stock: 'Tồn an toàn', reorder_level: 'Mức đặt hàng',
  description: 'Mô tả', disabled: 'Vô hiệu',
  // Warehouse
  warehouse: 'Kho', warehouse_name: 'Tên kho', warehouse_type: 'Loại kho',
  parent_warehouse: 'Kho cha', from_warehouse: 'Kho nguồn',
  to_warehouse: 'Kho đích', target_bin: 'Bin đích',
  bin_location: 'Vị trí (Bin)', is_group: 'Là nhóm',
  barcode: 'Barcode', bin_code: 'Mã vị trí', batch_id: 'Mã lô',
  // Supplier
  supplier: 'Nhà cung cấp', supplier_name: 'Tên NCC',
  supplier_batch_no: 'Số lô NCC', tax_id: 'MST',
  email_id: 'Email', mobile_no: 'Điện thoại',
  // Dates
  transaction_date: 'Ngày chứng từ', posting_date: 'Ngày hạch toán',
  schedule_date: 'Ngày cần', request_date: 'Ngày yêu cầu',
  inspection_date: 'Ngày kiểm', dispensing_date: 'Ngày cấp phát',
  invoice_date: 'Ngày HĐ', payment_date: 'Ngày thanh toán',
  recall_date: 'Ngày thu hồi', investigation_date: 'Ngày điều tra',
  contract_date: 'Ngày ký HĐ', valid_from: 'Hiệu lực từ', valid_to: 'Hiệu lực đến',
  manufacturing_date: 'Ngày SX', expiry_date: 'Hạn dùng',
  alert_date: 'Thời điểm CB',
  // Money
  total_value: 'Tổng giá trị', remaining_value: 'Còn lại',
  grand_total: 'Tổng', total_amount: 'Tổng tiền',
  outstanding_amount: 'Còn nợ', amount: 'Số tiền',
  unit_price: 'Đơn giá', rate: 'Đơn giá', total_cost: 'Tổng chi phí',
  patient_pays: 'BN trả', bhyt_covered: 'BHYT chi trả',
  ceiling_price: 'Giá trần', payment_rate: 'Tỷ lệ TT', payment_terms: 'Điều khoản TT',
  payment_method: 'Phương thức TT', debit: 'Nợ', credit: 'Có',
  // Quantities
  qty: 'Số lượng', received_qty: 'SL đã nhận', billed_qty: 'SL đã HĐ',
  qty_change: 'Δ SL', balance_qty: 'Tồn',
  total_qty: 'Tổng SL', total_affected_qty: 'SL ảnh hưởng',
  recovered_qty: 'SL thu hồi', variance_qty: 'Δ SL',
  variance_value: 'Δ giá trị',
  total_difference_qty: 'Δ Tổng SL', total_difference_value: 'Δ Tổng GT',
  valuation_rate: 'Giá vốn',
  // Contract
  contract_number: 'Số HĐ',
  // PO/PR/MR
  purchase_order: 'Đơn mua', purchase_receipt: 'Phiếu nhập',
  material_request: 'YC vật tư', request_type: 'Loại YC',
  is_return: 'Là trả hàng',
  // QC
  qc_required: 'Cần KCS', qc_status: 'KCS', overall_status: 'Kết quả',
  manual_inspection: 'Kiểm thủ công',
  pr_item_ref: 'Dòng phiếu nhập', inspected_by: 'Người kiểm',
  action_taken: 'Hành động', equipment_unavailable: 'Thiếu thiết bị',
  equipment_note: 'Ghi chú thiết bị', specification: 'Tiêu chí',
  is_critical: 'Trọng yếu', failure_reason: 'Lý do không đạt',
  checklist_template: 'Bộ tiêu chuẩn', reading_value: 'Kết quả đo',
  // Planning / refs
  estimated_unit_cost: 'Đơn giá ước tính', estimated_amount: 'Thành tiền ước tính',
  framework_contract_ref: 'HĐ khung (tham chiếu)', procurement_plan: 'Kế hoạch mua sắm',
  received_date: 'Ngày nhập kho',
  // Batch
  batch: 'Lô', batch_no: 'Mã lô', blocked: 'Khóa',
  // Patient / BHYT
  patient: 'Bệnh nhân', patient_name: 'Tên BN', ward: 'Khoa',
  gender: 'Giới tính', dob: 'Ngày sinh',
  bhyt_card_no: 'Số thẻ BHYT', bhyt_type: 'Loại BHYT',
  bhyt_payment_rate: 'Tỷ lệ BHYT', bhyt_code: 'Mã BHYT',
  bhyt_name: 'Tên BHYT', bhyt_group: 'Nhóm BHYT', bhyt_amount: 'Số tiền BHYT',
  ceiling_overage: 'Vượt trần', is_active: 'Hiệu lực',
  // Department
  department: 'Khoa phòng', department_name: 'Tên khoa',
  department_code: 'Mã khoa', department_type: 'Loại khoa',
  current_department: 'Khoa hiện tại',
  // Alert
  alert_type: 'Loại CB', title: 'Tiêu đề', severity: 'Mức độ',
  resolved: 'Đã xử lý', escalated: 'Đã đẩy lên',
  assigned_to: 'Phụ trách', frequency: 'Tần suất', enabled: 'Bật',
  reference_doctype: 'Loại CT tham chiếu', reference_name: 'Mã CT tham chiếu',
  channel_email: 'Kênh Email', channel_inapp: 'Kênh trong app', channel_sms: 'Kênh SMS',
  // Investigation
  investigation_type: 'Loại điều tra', variance_reason: 'Lý do chênh lệch',
  recall_type: 'Loại thu hồi', filter_user: 'Lọc theo người dùng',
  // Approval
  approval_stage: 'Bước duyệt', manager_approved_by: 'Manager duyệt',
  manager_approved_at: 'Manager duyệt lúc',
  executive_approved_by: 'GĐ duyệt', executive_approved_at: 'GĐ duyệt lúc',
  rejection_reason: 'Lý do từ chối',
  // Counting
  count_type: 'Loại kiểm', requires_investigation: 'Cần điều tra',
  voucher_type: 'Loại CT', voucher_no: 'Số CT',
  account: 'Tài khoản', account_code: 'Mã TK', account_name: 'Tên TK',
  account_type: 'Loại TK', entry_type: 'Loại bút toán',
  // Misc
  is_cancelled: 'Đã hủy', must_be_whole_number: 'Số nguyên',
  parent_group: 'Nhóm cha', group_name: 'Tên nhóm',
  uom_name: 'Tên ĐVT', fefo_override: 'Bỏ qua FEFO',
  purpose: 'Mục đích',
  // Currency / contract refs
  currency: 'Tiền tệ', framework_contract: 'Hợp đồng khung',
  has_price_variance: 'Có chênh giá', sent_to_supplier_at: 'Gửi NCC lúc',
  // Misc
  items: 'Chi tiết', readings: 'Chỉ tiêu kiểm', tests: 'Phép thử',
  is_return: 'Là trả hàng', posting_date: 'Ngày hạch toán',
  // F05 — hội đồng
  council_type: 'Loại hội đồng', council_name: 'Tên hội đồng', decision_no: 'Số quyết định',
  decision_date: 'Ngày quyết định', valid_from: 'Hiệu lực từ', valid_to: 'Hiệu lực đến',
  is_year_end: 'Kiểm kê cuối năm', decision_file: 'Tệp quyết định', members: 'Thành viên',
  position: 'Chức danh', council_role: 'Vai trò', required_signature: 'Bắt buộc ký', replaced_by: 'Thay thế bởi',
  // F03 — bộ máy duyệt
  rule_name: 'Tên quy tắc', document_type: 'Chứng từ', priority: 'Ưu tiên',
  condition_amount_field: 'Trường số tiền', condition_python: 'Điều kiện thêm',
  condition_item_groups: 'Áp cho nhóm hàng', condition_warehouses: 'Áp cho kho', steps: 'Các bậc duyệt',
  step_no: 'Bậc', amount_from: 'Từ số tiền', amount_to: 'Đến dưới', use_item_group_scope: 'Theo nhóm hàng',
  require_comment_on_reject: 'Bắt buộc lý do từ chối', sla_hours: 'SLA (giờ)',
  approval_status: 'Trạng thái duyệt', current_step: 'Bậc hiện tại', approval_rule: 'Quy tắc duyệt',
  approval_log: 'Lịch sử duyệt', on_behalf_of: 'Thay mặt', delegator: 'Người ủy quyền',
  delegate: 'Người được ủy quyền', delegator_name: 'Họ tên người ủy quyền', delegate_name: 'Họ tên người được ủy quyền',
}

// Nhãn lấy từ DocType meta (schema tự sinh) — dùng khi FIELD_LABEL chưa có
export const DYNAMIC_LABEL = reactive({})
export function registerLabels(schema) {
  const put = (f) => { if (f?.name && f.label && !FIELD_LABEL[f.name]) DYNAMIC_LABEL[f.name] = f.label }
  for (const s of schema?.sections || []) (s.fields || []).forEach(put)
  for (const t of [schema?.items, ...(schema?.tables || [])]) {
    if (!t) continue
    put({ name: t.field, label: t.label });
    (t.columns || []).forEach(put)
  }
}

export function fieldLabel(key) {
  if (key == null) return ''
  if (FIELD_LABEL[key]) return FIELD_LABEL[key]
  if (DYNAMIC_LABEL[key]) return DYNAMIC_LABEL[key]
  return key.replace(/_/g, ' ')
}

// Nhãn tiếng Việt cho DocType (dùng ở placeholder dropdown, tiêu đề…) — F03
const DOCTYPE_LABEL = {
  'SC Recall Notice': 'Thông báo thu hồi',  // UX-V25-02
  'SC Alert': 'Cảnh báo',  // UX-R6-R6-G4-05
  'SC Stock Ledger Entry': 'Sổ kho',  // UX-R13-G2-04
  'Bin Location': 'Vị trí kệ', 'SC Stock Reconciliation': 'Phiếu điều chỉnh tồn', 'SC Inventory Count Sheet': 'Phiếu kiểm kê',  // UX-Q09
  'SC Supplier': 'Nhà cung cấp', 'Framework Contract': 'Hợp đồng khung',
  'SC Item': 'Vật tư', 'SC Code Format Rule': 'Quy tắc định dạng mã', 'SC Storage Condition': 'Điều kiện bảo quản', 'SC Supplier Doc Type': 'Loại giấy tờ NCC', 'SC Supplier Quotation': 'Báo giá NCC', 'SC Quotation Comparison': 'So sánh báo giá', 'SC Batch Status Change': 'Phiếu đổi trạng thái lô', 'SC Receipt Doc Type': 'Loại chứng từ nhận hàng', 'SC Receiving Inspection Record': 'Biên bản kiểm nhập', 'SC Disposal Request': 'Đề nghị hủy', 'SC Period Closing': 'Khóa kỳ', 'SC Transfer Receipt': 'Xác nhận nhận chuyển kho', 'SC Item Request': 'Đề nghị mã vật tư', 'SC Transfer Request': 'Yêu cầu chuyển kho', 'SC Dispensing Request': 'Yêu cầu cấp phát', 'SC Patient Dispensing': 'Cấp phát người bệnh', 'SC Stock Entry': 'Phiếu kho', 'SC Supplier Onboarding': 'Thẩm định NCC', 'SC Tender Plan': 'Kế hoạch lựa chọn nhà thầu', 'SC Tender Package': 'Gói thầu', 'SC Award Decision': 'Kết quả lựa chọn nhà thầu', 'SC Contract Amendment': 'Phụ lục hợp đồng', 'SC Department Forecast': 'Dự trù của khoa', 'SC Scan Log': 'Nhật ký quét mã', 'SC Stock Count Campaign': 'Đợt kiểm kê', 'SC Cabinet Par Level': 'Cơ số tủ trực', 'SC E-Invoice Inbox': 'Hóa đơn điện tử đầu vào', 'SC Payment Request': 'Đề nghị thanh toán', 'SC Supplier Reconciliation': 'Biên bản đối chiếu công nợ', 'SC VEN Review': 'Đợt rà soát VEN', 'SC Supplier Scorecard': 'Phiếu đánh giá NCC', 'SC Medical Service': 'Dịch vụ kỹ thuật', 'SC Consumption Norm': 'Định mức tiêu hao', 'SC Consumption Record': 'Tiêu hao theo lượt khám (HIS)', 'SC Journal Export': 'Phiếu xuất bút toán', 'SC Chemical Incident': 'Sự cố hóa chất', 'SC ABC Analysis': 'Phân tích ABC-VEN', 'SC Chemical Regulation List': 'Danh mục hóa chất theo văn bản', 'SC GHS Class': 'Nhóm nguy hại GHS', 'SC Account Mapping': 'Ánh xạ tài khoản kế toán', 'SC Integration Source': 'Nguồn tích hợp HIS', 'SC Integration Log': 'Nhật ký tích hợp HIS', 'SC Supplier Scorecard Template': 'Mẫu đánh giá NCC', 'SC Supplier Item Alias': 'Ánh xạ tên hàng NCC', 'SC Cabinet Replenishment': 'Phiếu bù tủ trực', 'SC Monitoring Point': 'Điểm đo nhiệt độ', 'SC Environment Reading': 'Lần đo nhiệt độ, độ ẩm', 'SC Environment Incident': 'Sự cố nhiệt độ, độ ẩm', 'SC Forecast Consolidation': 'Tổng hợp dự trù', 'SC Item Group': 'Nhóm vật tư', 'SC UOM': 'Đơn vị tính',
  'SC Warehouse': 'Kho', 'SC Batch': 'Lô', 'SC Department': 'Khoa phòng',
  'SC Patient': 'Bệnh nhân', 'SC Material Request': 'Yêu cầu vật tư',
  'SC Purchase Order': 'Đơn mua hàng', 'SC Purchase Receipt': 'Phiếu nhập',
  'SC Quality Inspection': 'Phiếu KCS', 'SC Purchase Invoice': 'Hoá đơn mua',
  'SC Payment Entry': 'Phiếu chi', 'Procurement Plan': 'Kế hoạch mua sắm',
  'Release Order': 'Lệnh xuất', 'SC GL Account': 'Tài khoản', 'User': 'Người dùng',
  'SC Council': 'Hội đồng', 'SC Approval Rule': 'Quy tắc duyệt', 'SC Approval Delegation': 'Ủy quyền duyệt',
}

// UX-Q08: số trong câu báo của máy chủ viết theo kiểu Việt như trên lưới: 2,000,000 → 2.000.000; 66.7% → 66,7%;
// 30.0% → 30%; 5.000.000,00 → 5.000.000. Không đụng mã chứng từ (SC-PR-2026-01398) và ngày (16/12/2026).
export function vnNumbers(txt) {
  if (!txt) return txt
  return String(txt)
    .replace(/(^|[^\w.,\-/])(\d{1,3}(?:,\d{3})+)(\.\d+)?(?![\w,]|\.\d)/g, (_m, pre, int, dec) => {
      const d = dec && !/^\.0+$/.test(dec) ? ',' + dec.slice(1).replace(/0+$/, '') : ''
      return pre + int.replace(/,/g, '.') + d
    })
    .replace(/(^|[^\w.,\-/])(\d+)\.(\d+)(?=\s?%)/g, (_m, pre, a, b) => (/^0+$/.test(b) ? pre + a : pre + a + ',' + b.replace(/0+$/, '')))
    .replace(/(\d{1,3}(?:\.\d{3})+),00(?!\d)/g, '$1')
}

// UX-P06: thay tên kỹ thuật "SC Xxx" trong câu báo của máy chủ bằng tên tiếng Việt (tên dài thay trước)
let _dtKeys = null
export function humanizeDoctypes(txt) {
  if (!txt) return txt
  _dtKeys = _dtKeys || Object.keys(DOCTYPE_LABEL).filter(k => /^SC /.test(k)).sort((a, b) => b.length - a.length)
  let out = String(txt)
  for (const k of _dtKeys) if (out.includes(k)) out = out.split(k).join(DOCTYPE_LABEL[k])
  return stripBaCodes(out)
}

// UX-R8-G2-05: Frappe v16 escape câu báo (">" → "&gt;") — câu hiện bằng {{ }} (văn bản) nên giải mã lại thực thể HTML
// UX-R12-G3-06: thêm &apos; (frappe escape_html dùng &apos; cho dấu ') — trước đây hiện nguyên "&apos;"
const _ENT = { '&gt;': '>', '&lt;': '<', '&amp;': '&', '&quot;': '"', '&#39;': "'", '&#x27;': "'", '&#34;': '"', '&nbsp;': ' ', '&apos;': "'" }
export function decodeEntities(txt) {
  if (!txt) return txt
  // hai lượt: "&amp;gt;" (escape hai lần) → "&gt;" → ">"
  let s = String(txt)
  for (let i = 0; i < 2 && /&(?:gt|lt|amp|quot|nbsp|apos|#39|#x27|#34);/.test(s); i++) {
    s = s.replace(/&(?:gt|lt|amp|quot|nbsp|apos|#39|#x27|#34);/g, (m) => _ENT[m])
  }
  return s
}

// UX-V14-09: mã mục tài liệu BA (F30, F17-BR03, AC02…) không hiện cho người dùng — "(F14)" bỏ hẳn, ", F30)" bỏ phần mã
const _BA = '(?:F|BR|AC|UC)\\d{2}(?:-[A-Z]*\\d+)?'
const _BA_PAREN = new RegExp(`\\s*\\(\\s*${_BA}(?:\\s*[,/]\\s*${_BA})*\\s*\\)`, 'g')
const _BA_TAIL = new RegExp(`,\\s*${_BA}(?=\\))`, 'g')
const _BA_TITLE = new RegExp(`^${_BA}$`)
export function stripBaCodes(txt) {
  if (!txt) return txt
  const s = String(txt)
  if (_BA_TITLE.test(s.trim())) return ''
  return moveErrCodes(s.replace(_BA_PAREN, '').replace(_BA_TAIL, ''))
}

// UX-R9-G2-08: mã lỗi máy chủ "SC-E-MIN-MAX: câu báo" không đứng đầu toast — đưa xuống cuối dạng "(Mã: …)"
// như các lỗi đã ánh xạ (friendlyError), người dùng đọc câu tiếng Việt trước, mã chỉ để báo hỗ trợ
export function moveErrCodes(txt) {
  if (!txt) return txt
  return String(txt).replace(/(^|\n)[ \t]*(SC-E-[A-Z0-9][A-Z0-9-]*)\s*:\s*([^\n]+)/g,
    (_m, pre, code, rest) => `${pre}${rest.trim()} (Mã: ${code})`)
}

export function doctypeLabel(dt) {
  if (!dt) return ''
  return DOCTYPE_LABEL[dt] || dt.replace(/^SC /, '')
}

// U-04: tên vai trò tiếng Việt theo bảng 0.4 đặc tả
export const ROLE_LABEL = {
  'SupplyCore Executive': 'Giám đốc', 'SupplyCore Manager': 'Trưởng phòng VT / Trưởng khoa Dược (QL)',
  'SupplyCore Chief Accountant': 'Kế toán trưởng', 'SupplyCore Accountant': 'Kế toán',
  'SupplyCore Purchaser': 'Nhân viên cung ứng', 'SupplyCore Tender Officer': 'Tổ đấu thầu',
  'SupplyCore Storekeeper': 'Thủ kho', 'Warehouse Officer': 'Nhân viên kho', 'QC Officer': 'KCS (kiểm tra chất lượng)',
  'SupplyCore Council Member': 'Thành viên hội đồng', 'SupplyCore Ward Staff': 'Khoa lâm sàng',
  'Department Requester': 'Người yêu cầu (khoa/phòng)', 'Pharmacy Officer': 'Dược sĩ', 'BHYT Officer': 'Cán bộ BHYT',
  'SupplyCore Chemical Safety': 'An toàn hóa chất', 'SupplyCore Integration': 'Tài khoản tích hợp',
  'SupplyCore Auditor': 'Kiểm soát nội bộ', 'SupplyCore Item Master': 'Quản lý danh mục', 'SupplyCore User': 'Người dùng',
  'System Manager': 'Quản trị hệ thống',
}
export const roleLabel = (r) => ROLE_LABEL[r] || r
