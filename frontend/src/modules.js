import { doctypeLabel, roleLabel } from './i18n'
// 11 modules + DocType registry với column/field schema riêng

export const MODULES = [
  { id: 'm0',  code: 'M0',  name: 'Dữ liệu nền',          icon: 'database',         route: '/m0',  group: 'Thiết lập' },
  { id: 'm1',  code: 'M1',  name: 'Hợp đồng',             icon: 'file-text',        route: '/m1',  group: 'Chiến lược' },
  { id: 'm2',  code: 'M2',  name: 'Kế hoạch & Mua',       icon: 'shopping-cart',    route: '/m2',  group: 'Chiến lược' },
  { id: 'm3',  code: 'M3',  name: 'Tiếp nhận',            icon: 'truck',            route: '/m3',  group: 'Vận hành' },
  { id: 'm4',  code: 'M4',  name: 'Quản lý kho',          icon: 'warehouse',        route: '/m4',  group: 'Vận hành' },
  { id: 'm5',  code: 'M5',  name: 'Quản lý lô vật tư',    icon: 'layers',           route: '/m5',  group: 'Vận hành' },
  { id: 'm6',  code: 'M6',  name: 'Xuất nhập chuyển kho', icon: 'arrow-left-right', route: '/m6',  group: 'Vận hành' },
  { id: 'm7',  code: 'M7',  name: 'Cấp phát',             icon: 'syringe',          route: '/m7',  group: 'Vận hành' },
  { id: 'm8',  code: 'M8',  name: 'Kế toán',              icon: 'wallet',           route: '/m8',  group: 'Tài chính' },
  { id: 'm9',  code: 'M9',  name: 'Kiểm kê',              icon: 'clipboard-check',  route: '/m9',  group: 'Chất lượng' },
  { id: 'm10', code: 'M10', name: 'Truy xuất & Thu hồi',  icon: 'file-search',      route: '/m10', group: 'Chất lượng' },
  { id: 'm11', code: 'M11', name: 'Dashboard & Cảnh báo', icon: 'bar-chart',        route: '/m11', group: 'Báo cáo' },
]

// Status → badge class mapping
export const STATUS_BADGE = {
  Draft: 'sc-badge-neutral', Pending: 'sc-badge-warning',
  'Review Requested': 'sc-badge-warning',  // UX-R7-G2-04: phiếu điều chỉnh tồn đã gửi duyệt
  Submitted: 'sc-badge-info', Approved: 'sc-badge-success',
  Rejected: 'sc-badge-critical', Cancelled: 'sc-badge-neutral',
  Active: 'sc-badge-success', Expired: 'sc-badge-warning', Exhausted: 'sc-badge-critical',
  Terminated: 'sc-badge-critical',
  Issued: 'sc-badge-info', 'In Progress': 'sc-badge-warning',
  Completed: 'sc-badge-success', Resolved: 'sc-badge-success',
  Investigating: 'sc-badge-warning', Closed: 'sc-badge-neutral',
  Paid: 'sc-badge-success', Unpaid: 'sc-badge-warning',
  Accepted: 'sc-badge-success',
  Critical: 'sc-badge-critical', Warning: 'sc-badge-warning', Info: 'sc-badge-info',
  Pending: 'sc-badge-warning', 'Sent to Supplier': 'sc-badge-info',
  'Partially Received': 'sc-badge-warning', 'Partially Issued': 'sc-badge-warning', Received: 'sc-badge-success',
  'Material Receipt': 'sc-badge-success', 'Material Issue': 'sc-badge-warning',
  'Material Transfer': 'sc-badge-info',
  Pass: 'sc-badge-success', Fail: 'sc-badge-critical', 'Partial Pass': 'sc-badge-warning',
  Conditional: 'sc-badge-warning',
  Open: 'sc-badge-warning', 'On Hold': 'sc-badge-warning',
  High: 'sc-badge-critical', Medium: 'sc-badge-warning', Low: 'sc-badge-info',
  // F03 approval_status (giá trị tiếng Việt)
  'Hiệu lực': 'sc-badge-success', 'Hết hiệu lực': 'sc-badge-neutral', 'Thay thế': 'sc-badge-neutral',
  'Đủ': 'sc-badge-success', 'Thiếu': 'sc-badge-warning', 'Sắp hết hạn': 'sc-badge-warning', 'Hết hạn': 'sc-badge-critical',
  'Hủy': 'sc-badge-neutral',
  'Chờ xác minh': 'sc-badge-warning', 'Đã xác minh': 'sc-badge-success',
  'Còn hiệu lực': 'sc-badge-success', 'Bị thu hồi': 'sc-badge-critical', 'Tạm đình chỉ': 'sc-badge-warning',
  'Nháp': 'sc-badge-neutral', 'Chờ duyệt': 'sc-badge-warning', 'Đã duyệt': 'sc-badge-success', 'Từ chối': 'sc-badge-critical',
  'Đã trả lại để sửa': 'sc-badge-warning',  // UX-R11-G3-R10-G3-12
}

// Status / option enum → Vietnamese label mapping. Backend stores English keys;
// frontend displays Vietnamese. Used by DataTable badge column và DocView status.
export const STATUS_LABEL = {
  // UX-T05: trạng thái chứng từ nhận hàng — "Thiếu chặn" đọc như đang chặn dù công tắc chặn tắt
  'Thiếu chặn': 'Thiếu chứng từ bắt buộc', 'Thiếu được phép bổ sung': 'Thiếu — được bổ sung sau', 'Đủ': 'Đủ chứng từ',
  // Docstatus / workflow
  Draft: 'Nháp', Pending: 'Chờ duyệt', Submitted: 'Đã ghi sổ',
  'Review Requested': 'Đã gửi duyệt',  // UX-R7-G2-04
  Approved: 'Đã duyệt', Rejected: 'Từ chối', Cancelled: 'Đã hủy',
  Active: 'Hiệu lực', Expired: 'Hết hạn', Exhausted: 'Hết hạn mức', Terminated: 'Kết thúc', Liquidated: 'Đã thanh lý',
  Issued: 'Đã phát hành', 'In Progress': 'Đang xử lý', 'In Transit': 'Đang chuyển', 'Partly Paid': 'Thanh toán một phần',
  Completed: 'Hoàn tất', Resolved: 'Đã xử lý',
  Generated: 'Đã tạo yêu cầu vật tư',  // UX-R3-G2-13: Kế hoạch mua sắm / kiểm nhập
  Empty: 'Trống', 'In Use': 'Đang dùng', Full: 'Đầy',  // UX-V17-05: vị trí lưu trữ
  Investigating: 'Đang điều tra', Closed: 'Đã đóng',
  Paid: 'Đã thanh toán', Unpaid: 'Chưa thanh toán',
  // QC outcomes
  Accepted: 'Đạt', Pass: 'Đạt', Fail: 'Không đạt',
  'Partial Pass': 'Đạt một phần', Conditional: 'Có điều kiện',
  // Severity
  Critical: 'Nghiêm trọng', High: 'Cao', Medium: 'Trung bình',
  Low: 'Thấp', Warning: 'Cảnh báo', Info: 'Thông tin',
  // PO flow
  'Sent to Supplier': 'Đã gửi NCC',
  'Partially Received': 'Nhận một phần', Received: 'Đã nhận',
  // Stock Entry types
  'Material Receipt': 'Nhập kho', 'Material Issue': 'Xuất kho',
  'Material Transfer': 'Chuyển kho', Manufacture: 'Sản xuất', Repack: 'Đóng gói lại',
  // MR request types + MR status
  Purchase: 'Mua', 'Material Transfer Request': 'Yêu cầu chuyển kho',
  Ordered: 'Đã đặt mua', Partial: 'Một phần',
  // Alert action results
  Open: 'Đang mở', Acknowledged: 'Đã ghi nhận', 'Acted Upon': 'Đã xử lý',
  Dismissed: 'Bỏ qua', Escalated: 'Đã đẩy lên',
  // Warehouse types
  Main: 'Kho chính', Department: 'Kho khoa', Quarantine: 'Cách ly',
  Damaged: 'Hỏng', Sample: 'Mẫu',
  // Recall severity
  'Class I (Critical)': 'Mức I (Nghiêm trọng)',
  'Class II (High)': 'Mức II (Cao)',
  'Class III (Low)': 'Mức III (Thấp)',
  Voluntary: 'Tự nguyện', Mandatory: 'Bắt buộc', Precautionary: 'Phòng ngừa',
  // Count types
  Full: 'Toàn bộ', Cycle: 'Định kỳ', Adhoc: 'Đột xuất',
  // Investigation types
  'Stock Loss': 'Mất hàng', Discrepancy: 'Chênh lệch',
  Fraud: 'Gian lận', 'System Error': 'Lỗi hệ thống',
  // Payment methods
  'Bank Transfer': 'Chuyển khoản', Cash: 'Tiền mặt', Cheque: 'Séc', Check: 'Séc', 'Credit Card': 'Thẻ tín dụng',
  // Variance reason
  'Counting Error': 'Sai lệch kiểm đếm', Damage: 'Hư hỏng',
  // UX-Q09: phiếu kiểm kê
  Counted: 'Đếm xong', Reconciled: 'Đã điều chỉnh tồn', 'All Items': 'Toàn bộ vật tư', 'By Item Group': 'Theo nhóm vật tư', 'By Zone': 'Theo khu vực kệ',
  Theft: 'Mất cắp', Expiry: 'Hết hạn',
  // Alert frequency
  Realtime: 'Thời gian thực', Hourly: 'Theo giờ',
  Daily: 'Hàng ngày', Weekly: 'Hàng tuần',
  // Days of week
  Mon: 'T2', Tue: 'T3', Wed: 'T4', Thu: 'T5',
  Fri: 'T6', Sat: 'T7', Sun: 'CN',
  // Department types
  Clinical: 'Lâm sàng', Surgical: 'Ngoại khoa', Lab: 'Xét nghiệm',
  Pharmacy: 'Nhà thuốc', Admin: 'Hành chính', Other: 'Khác',
}

// Doctypes có docstatus / submittable workflow.
// "Gửi duyệt" button chỉ hiển thị cho các doctype trong set này (BUG-003).
export const SUBMITTABLE_DOCTYPES = new Set([
  'Framework Contract', 'Release Order', 'Procurement Plan',
  'SC Material Request', 'SC Purchase Order', 'SC Purchase Receipt',
  'SC Stock Entry',
  'SC Transfer Request', 'SC Dispensing Request', 'SC Patient Dispensing',
  'SC Inventory Count Sheet', 'SC Stock Reconciliation',
  'SC Recall Notice', 'SC Investigation Report',
  'SC Purchase Invoice', 'SC Payment Entry',
  // Medcons F03–F29: doctype submit được (chứng từ dùng duyệt F03 chỉ hiện nút khi đã duyệt)
  'SC Award Decision', 'SC Batch Status Change', 'SC Cabinet Par Level', 'SC Cabinet Replenishment', 'SC Contract Amendment',
  'SC Council', 'SC Department Forecast', 'SC Disposal Request', 'SC Environment Incident', 'SC Forecast Consolidation',
  'SC Item Request', 'SC Period Closing', 'SC Quotation Comparison', 'SC Receiving Inspection Record', 'SC Stock Count Campaign',
  'SC Supplier Onboarding', 'SC Supplier Quotation', 'SC Tender Plan', 'SC Transfer Receipt', 'SC Payment Request', 'SC Supplier Reconciliation', 'SC VEN Review', 'SC Supplier Scorecard', 'SC Consumption Norm', 'SC Consumption Record', 'SC Journal Export', 'SC ABC Analysis',
])

export function isSubmittable(doctype) {
  return SUBMITTABLE_DOCTYPES.has(doctype)
}

// QA-BUG-M3-01: Per-field label override — cùng value 'Pending' có thể
// hiển thị khác nhau tùy field (qc_status → 'Chờ QC', không phải 'Chờ duyệt').
const FIELD_STATUS_LABEL = {
  code_field: { common_code: 'Mã dùng chung', bhyt_code: 'Mã BHYT' },  // UX-V12-03
  qc_status: { Pending: 'Chờ KCS', Pass: 'Đạt', Fail: 'Không đạt', 'Partial Pass': 'Đạt một phần', Accepted: 'Đạt', Rejected: 'Không đạt', Conditional: 'Đạt có điều kiện' },  // UX-V87-06
  overall_status: { Pending: 'Chờ KCS', Accepted: 'Đạt', Rejected: 'Không đạt', Conditional: 'Đạt có điều kiện', 'On Hold': 'Tạm giữ' },  // UX-V86-05  // SC Quality Inspection
  approval_stage: { Pending: 'Chờ phê duyệt' },
  return_status: { 'Pending Supplier Response': 'Chờ NCC phản hồi', Refunded: 'Đã hoàn tiền', Replaced: 'Đã đổi hàng', Closed: 'Đã trừ nợ / đóng' },  // UX-R4-G3-07
  // UX-P08: đối chiếu 3 bên (đơn mua – phiếu nhập – hóa đơn)
  // UX-V51-04: cấp duyệt (phiếu chi, hóa đơn)
  approval_level: { Manager: 'Trưởng phòng', Executive: 'Giám đốc' },
  approval_required_by: { Manager: 'Trưởng phòng', Executive: 'Giám đốc' },
  // UX-V8-03: loại cảnh báo hiện tiếng Việt thay mã kỹ thuật
  alert_type: {
    low_stock: 'Dưới tồn an toàn', expiring_batch: 'Lô sắp hết hạn', contract_expiring: 'HĐ sắp hết hạn', contract_expiry: 'HĐ sắp hết hạn',
    fc_remaining_low: 'HĐ khung sắp hết số lượng', overdue_payment: 'Quá hạn thanh toán', qc_pending: 'Chờ kiểm nhập',
    recall_outstanding: 'Thu hồi chưa xử lý', env_missed_reading: 'Bỏ đo nhiệt độ', env_out_of_range: 'Nhiệt độ/độ ẩm vượt ngưỡng',
    po_emergency_unsourced: 'Mua khẩn cấp chưa có nguồn', transfer_unconfirmed: 'Chuyển kho chưa xác nhận nhận',
    receipt_doc_missing: 'Thiếu chứng từ nhận hàng', transfer_discrepancy: 'Chuyển kho lệch số lượng',
    supplier_review_due: 'Đến hạn đánh giá NCC', norm_exceeded: 'Vượt định mức tiêu hao', invoice_due: 'Hóa đơn đến hạn trả',
    import_license_expiring: 'Giấy phép nhập khẩu sắp hết hạn', his_mapping_error: 'Lỗi ánh xạ HIS',
    bhyt_code_expiring: 'Mã BHYT sắp hết hiệu lực', supplier_suspend_proposed: 'Đề xuất tạm ngừng NCC',
    supplier_recon_diff: 'Lệch đối chiếu công nợ', po_supplier_ack: 'NCC phản hồi đơn hàng', po_no_response: 'NCC chưa phản hồi đơn hàng',
    po_send_failed: 'Gửi đơn cho NCC thất bại', pending_inspection: 'Quá hạn kiểm nhập', item_request_unratified: 'Mã vật tư chưa phê chuẩn',
    inspection_rejected: 'Kiểm nhập không đạt', disposal_suggestion: 'Đề xuất hủy', dept_budget: 'Vượt ngân sách khoa',
    ven_no_contract: 'Thuốc/VT thiết yếu chưa có HĐ', registration_revoked: 'Số đăng ký bị thu hồi', forecast_overdue: 'Dự trù quá hạn',
    chem_threshold: 'Vượt ngưỡng tồn hóa chất', chem_incident: 'Sự cố hóa chất', cabinet_over_par: 'Tủ trực vượt cơ số',
    approval_overdue: 'Quá hạn duyệt',
    // UX-R8-G4-02: các loại cảnh báo do scheduler / nghiệp vụ sinh còn hiện mã kỹ thuật
    supplier_doc_expiry: 'Giấy tờ NCC sắp / đã hết hạn', urgent_request_sla: 'Yêu cầu khẩn quá hạn xử lý',
    sds_outdated: 'SDS hóa chất đã cũ', registration_revoked_po: 'Đơn mua có số đăng ký bị thu hồi',
    forecast_due_soon: 'Dự trù sắp đến hạn',
  },
  // UX-R2-G2-06: nguyên nhân chênh lệch kiểm kê — giá trị tiếng Anh cũ hiển thị tiếng Việt
  reason: { Theft: 'Thất thoát', Damage: 'Hư hỏng', 'System Error': 'Lỗi hệ thống', 'Counting Error': 'Đếm sai',
            'Expired/Discarded': 'Hết hạn / loại bỏ', 'Receiving Error': 'Sai khi nhận hàng', Other: 'Khác' },
  // UX-R2-G2-03: Kế hoạch mua sắm
  period_type: { Monthly: 'Tháng', Quarterly: 'Quý', Yearly: 'Năm', Adhoc: 'Đột xuất' },
  three_way_match_status: { Pending: 'Chờ đối chiếu', Match: 'Khớp', Mismatch: 'Lệch', 'Force Approved': 'Duyệt bỏ qua lệch',
                            'Not Applicable': 'Không áp dụng' },
}

// U-04: giá trị chọn tiếng Anh còn lộ ra ở danh sách / trang xem
Object.assign(STATUS_LABEL, { Warning: 'Cảnh báo', Info: 'Thông tin', Acknowledged: 'Đã ghi nhận', 'Acted Upon': 'Đã xử lý',
  Dismissed: 'Bỏ qua', Escalated: 'Chuyển cấp trên' })  // UX-V47-06
Object.assign(STATUS_LABEL, { Notified: 'Đã thông báo', Recovered: 'Đã thu hồi', Destroyed: 'Đã hủy', 'Used (No Recovery)': 'Đã dùng (không thu hồi được)' })  // UX-V34-12
Object.assign(STATUS_LABEL, { Routine: 'Thường quy', 'Patient-Specific': 'Theo bệnh nhân', Replenishment: 'Bổ sung',
  'Return to Main': 'Trả về kho chính' })
// UX-R6-G1-08: trạng thái cấp phát nhiều lần + mục đích khẩn còn hiện tiếng Anh
Object.assign(STATUS_LABEL, { 'Partially Issued': 'Cấp một phần', Urgent: 'Khẩn cấp' })
// UX-R7-G1-02: trạng thái Yêu cầu cấp phát (Dispensed… còn tiếng Anh ở đầu trang / danh sách)
Object.assign(STATUS_LABEL, { Dispensed: 'Đã cấp cho người bệnh' })
export const DR_STATUS_LABEL = { Draft: 'Nháp', Pending: 'Chờ duyệt', Approved: 'Đã duyệt', 'Partially Issued': 'Cấp một phần',
  Issued: 'Đã cấp đủ', Dispensed: 'Đã cấp cho người bệnh', Cancelled: 'Đã hủy' }
FIELD_STATUS_LABEL.purpose = { ...(FIELD_STATUS_LABEL.purpose || {}), Urgent: 'Khẩn / cấp cứu', Routine: 'Thường quy', 'Patient-Specific': 'Theo bệnh nhân' }

const DOCTYPE_KEYS = new Set(['document_type', 'reference_doctype', 'ref_doctype', 'voucher_type', 'action_doctype'])
export function statusLabel(value, fieldKey) {
  if (value == null || value === '') return ''
  if (DOCTYPE_KEYS.has(fieldKey)) return doctypeLabel(value)   // UX-V8-03
  if (fieldKey === 'role' || fieldKey === 'approver_role') return roleLabel(value)
  if (fieldKey && FIELD_STATUS_LABEL[fieldKey]?.[value]) {
    return FIELD_STATUS_LABEL[fieldKey][value]
  }
  return STATUS_LABEL[value] ?? value
}

// DocType schema — fields cho List + Form + actions
export const DT = {
  // === M0 Master Data ===
  'SC Item': {
    module: 'm0', label: 'Vật tư', icon: 'pill',
    listColumns: [
      { key: 'name', label: 'Mã VT', mono: true },
      { key: 'item_name', label: 'Tên' },
      { key: 'item_group', label: 'Nhóm' },
      { key: 'uom', label: 'ĐVT' },
      { key: 'is_stock_item', label: 'Tồn kho', type: 'check' },
      { key: 'item_type', label: 'Loại hàng' },
      { key: 'registration_status', label: 'Số lưu hành', type: 'badge' },
      { key: 'has_batch_no', label: 'Có lô', type: 'check' },
      { key: 'sc_ven_class', label: 'VEN', type: 'badge', badgeMap: { V: 'sc-badge-critical', E: 'sc-badge-warning', N: 'sc-badge-neutral', 'Chưa phân loại': 'sc-badge-neutral' } },
      { key: 'safety_stock', label: 'Tồn an toàn', type: 'int', align: 'right' },
      { key: 'disabled', label: 'Vô hiệu', type: 'check' },
    ],
    listFields: ['name', 'item_code', 'item_name', 'item_group', 'uom', 'item_type', 'registration_status',
                  'is_stock_item', 'has_batch_no', 'sc_ven_class', 'safety_stock', 'reorder_level', 'disabled'],
  },
  'SC Item Group': {
    module: 'm0', label: 'Nhóm vật tư', icon: 'folder',
    listColumns: [
      { key: 'name', label: 'Tên nhóm' },
      { key: 'parent_group', label: 'Nhóm cha' },
      { key: 'is_group', label: 'Là nhóm', type: 'check' },
    ],
    listFields: ['name', 'group_name', 'parent_group', 'is_group'],
  },
  'SC UOM': {
    module: 'm0', label: 'Đơn vị tính', icon: 'ruler',
    listColumns: [
      { key: 'name', label: 'Mã ĐVT' },
      { key: 'uom_name', label: 'Tên ĐVT' },
      { key: 'must_be_whole_number', label: 'Số nguyên', type: 'check' },
    ],
    listFields: ['name', 'uom_name', 'must_be_whole_number'],
  },
  'SC Supplier': {
    module: 'm0', moduleLabel: 'Nhà cung cấp', label: 'Nhà cung cấp', icon: 'building-2',
    listColumns: [
      { key: 'name', label: 'Mã NCC', mono: true },
      { key: 'supplier_name', label: 'Tên NCC' },
      { key: 'tax_id', label: 'MST', mono: true },
      { key: 'email_id', label: 'Email' },
      { key: 'mobile_no', label: 'Điện thoại' },
      { key: 'sc_supplier_status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'sc_doc_status', label: 'Hồ sơ', type: 'badge' },
      { key: 'sc_scorecard_grade', label: 'Hạng', type: 'badge', badgeMap: { A: 'sc-badge-success', B: 'sc-badge-info', C: 'sc-badge-warning', D: 'sc-badge-critical' } },
      { key: 'disabled', label: 'Vô hiệu', type: 'check' },
    ],
    listFields: ['name', 'supplier_name', 'tax_id', 'email_id', 'mobile_no', 'sc_supplier_status', 'sc_doc_status', 'sc_scorecard_grade', 'sc_is_blocked', 'disabled'],
  },
  'SC Warehouse': {
    module: 'm0', label: 'Kho', icon: 'warehouse',
    listColumns: [
      { key: 'name', label: 'Tên kho' },
      { key: 'warehouse_type', label: 'Loại' },
      { key: 'parent_warehouse', label: 'Kho cha' },
      { key: 'is_group', label: 'Nhóm', type: 'check' },
      { key: 'disabled', label: 'Vô hiệu', type: 'check' },
    ],
    listFields: ['name', 'warehouse_name', 'warehouse_type', 'parent_warehouse',
                  'is_group', 'disabled'],
  },
  'Bin Location': {
    module: 'm0', extraModules: ['m4'], label: 'Vị trí lưu trữ', icon: 'map-pin',
    listColumns: [
      { key: 'name', label: 'Mã vị trí', mono: true },
      { key: 'warehouse', label: 'Kho' },
      { key: 'bin_code', label: 'Mã vị trí', mono: true },
      { key: 'barcode', label: 'Mã vạch', mono: true },
      { key: 'zone', label: 'Khu' },
      { key: 'aisle', label: 'Hàng' },
      { key: 'rack', label: 'Kệ' },
      { key: 'shelf', label: 'Tầng' },
      { key: 'level', label: 'Mức' },
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: { Empty: 'sc-badge-neutral', 'In Use': 'sc-badge-info', Full: 'sc-badge-warning' } },
      { key: 'is_quarantine', label: 'Cách ly', type: 'check' },
      { key: 'enabled', label: 'Hiệu lực', type: 'check' },
    ],
    listFields: ['name', 'warehouse', 'bin_code', 'barcode', 'zone', 'aisle', 'rack',
                  'shelf', 'level', 'status', 'occupancy_pct',
                  'is_quarantine', 'temperature_controlled', 'enabled'],
    defaultOrderBy: 'warehouse asc, bin_code asc',
  },
  'SC Department': {
    module: 'm0', label: 'Khoa phòng', icon: 'building',
    listColumns: [
      { key: 'name', label: 'Tên khoa' },
      { key: 'department_code', label: 'Mã', mono: true },
      { key: 'department_type', label: 'Loại' },
      { key: 'disabled', label: 'Vô hiệu', type: 'check' },
    ],
    listFields: ['name', 'department_name', 'department_code', 'department_type', 'disabled'],
  },
  // UX-V15-03 (F31-BR01): danh mục chỉ đọc, không hiện họ tên / ngày sinh / số thẻ — người bệnh do HIS quản lý
  'SC Patient': {
    module: 'm0', label: 'Bệnh nhân (mã từ HIS)', icon: 'heart-pulse', readonly: true,
    listColumns: [
      { key: 'name', label: 'Mã BN', mono: true },
      { key: 'bhyt_type', label: 'Loại BHYT' },
      { key: 'bhyt_payment_rate', label: 'Tỷ lệ BHYT' },
      { key: 'current_department', label: 'Khoa' },
    ],
    listFields: ['name', 'bhyt_type', 'bhyt_payment_rate', 'current_department', 'disabled'],
  },
  'SC BHYT Code Config': {
    module: 'm0', label: 'Mã BHYT', icon: 'tag',
    listColumns: [
      { key: 'name', label: 'Mã', mono: true },
      { key: 'bhyt_code', label: 'Mã BHYT' },
      { key: 'bhyt_name', label: 'Tên BHYT' },
      { key: 'bhyt_group', label: 'Nhóm' },
      { key: 'payment_rate', label: 'Tỷ lệ %', type: 'int', align: 'right' },
      { key: 'ceiling_price', label: 'Giá trần', type: 'currency', align: 'right' },
      { key: 'is_active', label: 'Hiệu lực', type: 'check' },
    ],
    listFields: ['name', 'bhyt_code', 'bhyt_name', 'bhyt_group', 'payment_rate',
                  'ceiling_price', 'item', 'item_group', 'is_active'],
  },
  'SC GL Account': {
    module: 'm0', label: 'TK kế toán', icon: 'book',
    listColumns: [
      { key: 'name', label: 'TK', mono: true },
      { key: 'account_code', label: 'Số TK' },
      { key: 'account_name', label: 'Tên' },
      { key: 'account_type', label: 'Loại' },
      { key: 'is_group', label: 'Nhóm', type: 'check' },
    ],
    listFields: ['name', 'account_code', 'account_name', 'account_type', 'is_group', 'disabled'],
  },

  // === M1 ===
  'Framework Contract': {
    module: 'm1', label: 'Hợp đồng khung', icon: 'file-text',
    listColumns: [
      { key: 'name', label: 'Mã HĐ', mono: true },
      { key: 'contract_number', label: 'Số HĐ' },
      { key: 'supplier_name', label: 'NCC' },
      { key: 'valid_from', label: 'Từ', type: 'date' },
      { key: 'valid_to', label: 'Đến', type: 'date' },
      { key: 'total_value', label: 'Tổng', type: 'currency', align: 'right' },
      { key: 'remaining_value', label: 'Còn lại', type: 'currency', align: 'right' },
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
    ],
    // Gộp 2 cột Từ/Đến thành 1 dải filter (period overlap) trong panel "Lọc cột"
    dateRangePairs: [
      { start: 'valid_from', end: 'valid_to', label: 'Hiệu lực HĐ' },
      { key: 'approval_status', label: 'Duyệt', type: 'badge', badgeMap: STATUS_BADGE },
    ],
    listFields: ['name', 'contract_number', 'supplier_name', 'valid_from', 'valid_to',
                  'total_value', 'remaining_value', 'status', 'docstatus', 'approval_status'],
    formSections: [
      { title: 'Thông tin chung', fields: [
        ['supplier', 'Link', { required: true, link_to: 'SC Supplier' }],
        ['contract_number', 'Data', { required: true }],
        ['contract_date', 'Date', { required: true }],
        ['valid_from', 'Date', { required: true }],
        ['valid_to', 'Date', { required: true }],
      ]},
      { title: 'Giá trị', fields: [
        ['total_value', 'Currency', { required: true }],
        ['remaining_value', 'Currency', { readonly: true }],
        ['payment_terms', 'Data'],
      ]},
    ],
    actions: ['submit_for_review', 'manager_approve', 'executive_approve', 'reject'],
  },

  // === M2 ===
  'SC Material Request': {
    module: 'm2', label: 'Yêu cầu vật tư', icon: 'shopping-cart',
    listColumns: [
      { key: 'name', label: 'Mã MR', mono: true },
      { key: 'transaction_date', label: 'Ngày', type: 'date' },
      { key: 'request_type', label: 'Loại', translate: true },
      { key: 'warehouse', label: 'Kho' },
      { key: 'schedule_date', label: 'Ngày cần', type: 'date' },
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'approval_status', label: 'Duyệt', type: 'badge', badgeMap: STATUS_BADGE },
    ],
    listFields: ['name', 'transaction_date', 'request_type', 'warehouse', 'schedule_date', 'status', 'docstatus', 'approval_status'],
  },
  'SC Purchase Order': {
    module: 'm2', label: 'Đơn mua hàng', icon: 'clipboard-list',
    listColumns: [
      { key: 'name', label: 'Mã PO', mono: true },
      { key: 'transaction_date', label: 'Ngày', type: 'date' },
      { key: 'supplier_name', label: 'NCC' },
      { key: 'framework_contract', label: 'HĐ khung', mono: true },
      { key: 'material_request', label: 'YCVT', mono: true },
      { key: 'schedule_date', label: 'Ngày giao', type: 'date' },
      { key: 'grand_total', label: 'Tổng', type: 'currency', align: 'right' },
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'approval_status', label: 'Duyệt', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'sc_supplier_ack', label: 'Phản hồi NCC', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'sc_promised_date', label: 'NCC hẹn giao', type: 'date' },
    ],
    listFields: ['name', 'transaction_date', 'supplier', 'supplier_name', 'framework_contract',
                  'material_request', 'schedule_date', 'grand_total', 'status', 'docstatus', 'approval_status',
                  'sc_supplier_ack', 'sc_promised_date'],
    actions: ['submit', 'cancel', 'send_to_supplier'],
  },

  // === M3 ===
  'SC Purchase Receipt': {
    module: 'm3', label: 'Phiếu nhập', icon: 'package-check',
    listColumns: [
      { key: 'name', label: 'Mã PR', mono: true },
      { key: 'posting_date', label: 'Ngày', type: 'date' },
      { key: 'supplier_name', label: 'NCC' },
      { key: 'purchase_order', label: 'PO', mono: true },
      { key: 'is_return', label: 'Trả', type: 'check' },
      { key: 'qc_status', label: 'KCS', type: 'badge', badgeMap: STATUS_BADGE, value: (r) => r.docstatus === 2 ? null : r.qc_status },
      { key: 'sc_doc_complete', label: 'Hồ sơ', type: 'badge', badgeMap: STATUS_BADGE, value: (r) => r.docstatus === 2 ? null : r.sc_doc_complete },
      // UX-V58-03: phân biệt chứng từ đã hủy / nháp
      { key: 'docstatus', label: 'Chứng từ', type: 'badge', value: (r) => ['Nháp', 'Đã ghi sổ', 'Đã hủy'][r.docstatus] || '',
        badgeMap: { 'Nháp': 'sc-badge-neutral', 'Đã ghi sổ': 'sc-badge-success', 'Đã hủy': 'sc-badge-critical' } },
    ],
    listFields: ['name', 'posting_date', 'supplier', 'supplier_name', 'purchase_order', 'is_return', 'qc_status', 'sc_doc_complete', 'docstatus'],
    actions: ['submit', 'cancel', 'make_debit_note', 'make_credit_note'],
  },
  'SC Quality Inspection': {
    module: 'm3', label: 'Kiểm tra QC', icon: 'flask-conical',
    listColumns: [
      { key: 'name', label: 'Mã QI', mono: true },
      { key: 'inspection_date', label: 'Ngày', type: 'date' },
      { key: 'purchase_receipt', label: 'PR', mono: true },
      { key: 'item', label: 'Vật tư' },
      { key: 'supplier_name', label: 'NCC' },
      { key: 'overall_status', label: 'Kết quả', type: 'badge', badgeMap: STATUS_BADGE },
    ],
    listFields: ['name', 'inspection_date', 'purchase_receipt', 'item', 'supplier', 'supplier_name', 'overall_status', 'docstatus'],
  },

  // === M4 ===
  'SC Warehouse': {
    module: 'm4', label: 'Kho', icon: 'warehouse',
    listColumns: [
      { key: 'name', label: 'Tên kho' },
      { key: 'warehouse_type', label: 'Loại' },
      { key: 'is_group', label: 'Nhóm', type: 'check' },
      { key: 'disabled', label: 'Vô hiệu', type: 'check' },
    ],
    listFields: ['name', 'warehouse_name', 'warehouse_type', 'is_group', 'disabled'],
  },
  'SC Stock Ledger Entry': {
    module: 'm4', label: 'Sổ kho', icon: 'list', readonly: true,  // V-04: chỉ sinh từ chứng từ
    listColumns: [
      { key: 'name', label: 'Số dòng sổ', mono: true },
      { key: 'posting_date', label: 'Ngày', type: 'date' },
      { key: 'item', label: 'Vật tư' },
      { key: 'warehouse', label: 'Kho' },
      { key: 'batch', label: 'Lô', mono: true },
      { key: 'qty_change', label: 'Δ SL', type: 'int', align: 'right' },
      { key: 'balance_qty', label: 'Tồn', type: 'int', align: 'right' },
      { key: 'voucher_type', label: 'CT' },
      { key: 'voucher_no', label: 'Số CT', mono: true },
    ],
    listFields: ['name', 'posting_date', 'item', 'warehouse', 'batch', 'qty_change',
                  'balance_qty', 'voucher_type', 'voucher_no', 'is_cancelled'],
  },
  'SC Batch': {
    module: 'm4', label: 'Lô', icon: 'layers',
    listColumns: [
      { key: 'name', label: 'Mã lô', mono: true },
      { key: 'barcode', label: 'Barcode', mono: true },
      { key: 'item', label: 'Vật tư' },
      { key: 'supplier_batch_no', label: 'Số lô NCC' },
      { key: 'manufacturing_date', label: 'SX', type: 'date' },
      { key: 'expiry_date', label: 'Hạn dùng', type: 'date' },
      { key: 'qc_status', label: 'KCS', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'sc_batch_status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
    ],
    dateRangePairs: [
      { start: 'manufacturing_date', end: 'expiry_date', label: 'Vòng đời lô (SX → HD)' },
    ],
    listFields: ['name', 'barcode', 'item', 'supplier_batch_no', 'manufacturing_date', 'expiry_date',
                  'qc_status', 'blocked', 'supplier', 'sc_batch_status'],
  },

  // === M6 ===
  'SC Transfer Request': {
    module: 'm6', label: 'Yêu cầu chuyển kho', icon: 'arrow-left-right',
    listColumns: [
      { key: 'name', label: 'Mã TR', mono: true },
      { key: 'request_date', label: 'Ngày', type: 'date' },
      { key: 'from_warehouse', label: 'Từ' },
      { key: 'to_warehouse', label: 'Đến' },
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'sc_receive_status', label: 'Nhận', type: 'badge', badgeMap: STATUS_BADGE },
    ],
    listFields: ['name', 'request_date', 'from_warehouse', 'to_warehouse', 'status', 'sc_receive_status', 'docstatus'],
  },
  'SC Stock Entry': {
    module: 'm6', label: 'Phiếu kho', icon: 'arrow-left-right',  // UX-V23-05: gồm xuất, nhập, chuyển kho
    listColumns: [
      { key: 'name', label: 'Số phiếu', mono: true },
      { key: 'posting_date', label: 'Ngày', type: 'date' },
      { key: 'entry_type', label: 'Loại', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'from_warehouse', label: 'Từ' },
      { key: 'to_warehouse', label: 'Đến' },
      { key: 'total_qty', label: 'Tổng SL', type: 'int', align: 'right' },
      // UX-V58-03: phân biệt chứng từ đã hủy / nháp
      { key: 'docstatus', label: 'Chứng từ', type: 'badge', value: (r) => ['Nháp', 'Đã ghi sổ', 'Đã hủy'][r.docstatus] || '',
        badgeMap: { 'Nháp': 'sc-badge-neutral', 'Đã ghi sổ': 'sc-badge-success', 'Đã hủy': 'sc-badge-critical' } },
    ],
    listFields: ['name', 'posting_date', 'entry_type', 'from_warehouse', 'to_warehouse',
                  'total_qty', 'total_value', 'docstatus'],
  },

  // === M7 ===
  'SC Dispensing Request': {
    module: 'm7', label: 'Yêu cầu cấp phát', icon: 'clipboard-plus',
    listColumns: [
      { key: 'name', label: 'Số phiếu', mono: true },
      { key: 'request_date', label: 'Ngày', type: 'date' },
      { key: 'department', label: 'Khoa' },
      { key: 'from_warehouse', label: 'Kho' },
      { key: 'purpose', label: 'Mục đích', translate: true },
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE,
        labels: { ...DR_STATUS_LABEL, /* UX-R7-G1-02 */ 'Chờ duyệt': 'Chờ duyệt', 'Từ chối': 'Bị từ chối' },
        // UX-V32-05: nháp đang trong quy trình duyệt hiện theo bước duyệt
        value: (r) => (r.docstatus === 0 && ['Chờ duyệt', 'Từ chối', 'Đã trả lại để sửa'].includes(r.approval_status)) ? r.approval_status : r.status },  // UX-V30-07, UX-R11-G3-R10-G3-12
    ],
    listFields: ['name', 'request_date', 'department', 'from_warehouse', 'purpose', 'status', 'docstatus', 'approval_status'],
  },
  'SC Patient Dispensing': {
    module: 'm7', label: 'Cấp phát BN', icon: 'syringe',
    listColumns: [
      { key: 'name', label: 'Mã PD', mono: true },
      { key: 'dispensing_date', label: 'Ngày', type: 'date' },
      { key: 'patient', label: 'BN', mono: true },
      { key: 'encounter_id', label: 'Mã lượt KCB', mono: true },
      { key: 'ward', label: 'Khoa' },
      { key: 'total_cost', label: 'Tổng', type: 'currency', align: 'right' },
      { key: 'patient_pays', label: 'BN trả', type: 'currency', align: 'right' },
    ],
    listFields: ['name', 'dispensing_date', 'patient', 'encounter_id', 'ward',
                  'total_cost', 'patient_pays', 'docstatus'],
  },

  // === M8 ===
  'SC Purchase Invoice': {
    module: 'm8', label: 'Hóa đơn mua', icon: 'receipt',
    listColumns: [
      { key: 'name', label: 'Mã PI', mono: true },
      { key: 'invoice_date', label: 'Ngày HĐ', type: 'date' },
      { key: 'supplier_name', label: 'NCC' },  // UX-P08: tên NCC thay cho mã
      { key: 'purchase_receipt', label: 'Phiếu nhập', mono: true },
      // UX-V36-05: giấy báo nợ (trả hàng) hiện số âm — giảm công nợ
      { key: 'grand_total', label: 'Tổng', type: 'currency', align: 'right', value: (r) => r.is_debit_note ? -Math.abs(r.grand_total || 0) : r.grand_total },
      { key: 'outstanding_amount', label: 'Còn lại', type: 'currency', align: 'right', value: (r) => (r.is_debit_note || r.docstatus === 2) ? null : r.outstanding_amount },  // UX-V54-10, V58-09 (đã hủy)
      { key: 'three_way_match_status', label: 'Đối chiếu 3 bên', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'payment_hold', label: 'Khoá TT', type: 'check' },
      // UX-V31-01/04: cùng nhãn với trang chi tiết hóa đơn
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE,
        value: (r) => (r.is_debit_note && r.docstatus === 1) ? 'DebitNote' : r.status,  // UX-V53-01
        labels: { Draft: 'Nháp', 'Pending Approval': 'Chờ duyệt', Approved: 'Chờ thanh toán', 'Partly Paid': 'Thanh toán một phần',
                  Paid: 'Đã thanh toán', Overdue: 'Quá hạn', Cancelled: 'Đã hủy', DebitNote: 'Giảm công nợ' } },
      { key: 'approval_status', label: 'Duyệt', type: 'badge', badgeMap: STATUS_BADGE },
    ],
    listFields: ['name', 'invoice_date', 'supplier', 'supplier_name', 'purchase_receipt', 'grand_total', 'is_debit_note',
                  'outstanding_amount', 'three_way_match_status', 'payment_hold',
                  'status', 'docstatus', 'approval_status'],
  },
  'SC Payment Entry': {
    module: 'm8', label: 'Phiếu chi', icon: 'credit-card',
    listColumns: [
      { key: 'name', label: 'Mã PE', mono: true },
      { key: 'payment_date', label: 'Ngày', type: 'date' },
      { key: 'supplier_name', label: 'NCC' },  // UX-V90: tên NCC, không hiện mã
      { key: 'amount', label: 'Số tiền', type: 'currency', align: 'right' },
      { key: 'payment_method', label: 'Phương thức' },
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'approval_status', label: 'Duyệt', type: 'badge', badgeMap: STATUS_BADGE },
    ],
    listFields: ['name', 'payment_date', 'supplier', 'supplier_name', 'amount', 'payment_method', 'status', 'docstatus', 'approval_status'],
  },
  'SC GL Entry': {
    module: 'm8', label: 'Bút toán GL', icon: 'book',
    listColumns: [
      { key: 'name', label: 'GL', mono: true },
      { key: 'posting_date', label: 'Ngày', type: 'date' },
      { key: 'account', label: 'TK' },
      { key: 'debit', label: 'Nợ', type: 'currency', align: 'right' },
      { key: 'credit', label: 'Có', type: 'currency', align: 'right' },
      { key: 'voucher_no', label: 'Chứng từ', mono: true },
    ],
    listFields: ['name', 'posting_date', 'account', 'debit', 'credit', 'voucher_no', 'voucher_type'],
  },

  // === M9 ===
  'SC Inventory Count Sheet': {
    module: 'm9', label: 'Phiếu kiểm kê', icon: 'clipboard-list',
    listColumns: [
      { key: 'name', label: 'Số phiếu', mono: true },
      { key: 'count_date', label: 'Ngày', type: 'date' },
      { key: 'warehouse', label: 'Kho' },
      { key: 'count_scope', label: 'Phạm vi', translate: true },
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
    ],
    listFields: ['name', 'count_date', 'warehouse', 'count_scope', 'status', 'docstatus'],
  },
  'SC Stock Reconciliation': {
    module: 'm9', label: 'Phiếu điều chỉnh tồn', icon: 'git-compare',
    listColumns: [
      { key: 'name', label: 'Số phiếu', mono: true },
      { key: 'posting_date', label: 'Ngày', type: 'date' },
      { key: 'warehouse', label: 'Kho' },
      { key: 'total_difference_qty', label: 'Δ SL', type: 'int', align: 'right' },
      { key: 'total_difference_value', label: 'Δ Giá trị', type: 'currency', align: 'right' },
      { key: 'requires_investigation', label: 'Điều tra', type: 'check' },
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
    ],
    listFields: ['name', 'posting_date', 'warehouse', 'total_difference_qty',
                  'total_difference_value', 'requires_investigation', 'status', 'docstatus'],
  },

  // === M10 ===
  'SC Recall Notice': {
    module: 'm10', label: 'Thu hồi', icon: 'siren',
    listColumns: [
      { key: 'name', label: 'RCL', mono: true },
      { key: 'recall_date', label: 'Ngày', type: 'date' },
      { key: 'item', label: 'Vật tư' },
      { key: 'batch_no', label: 'Lô', mono: true },
      { key: 'severity', label: 'Mức độ', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
    ],
    listFields: ['name', 'recall_date', 'item', 'batch_no', 'severity', 'status',
                  'total_affected_qty', 'recovered_qty', 'docstatus'],
  },
  'SC Investigation Report': {
    module: 'm10', label: 'Điều tra', icon: 'file-search',
    listColumns: [
      { key: 'name', label: 'INV', mono: true },
      { key: 'investigation_date', label: 'Ngày', type: 'date' },
      { key: 'investigation_type', label: 'Loại' },
      { key: 'item', label: 'Vật tư' },
      { key: 'variance_qty', label: 'Δ SL', type: 'int', align: 'right' },
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
    ],
    listFields: ['name', 'investigation_date', 'investigation_type', 'item',
                  'variance_qty', 'variance_value', 'status', 'docstatus'],
  },

  // === M11 ===
  'SC Alert': {
    module: 'm11', label: 'Cảnh báo', icon: 'bell',
    listColumns: [
      { key: 'alert_date', label: 'Thời điểm', type: 'datetime' },
      { key: 'severity', label: 'Mức', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'alert_type', label: 'Loại', translate: true },
      { key: 'title', label: 'Tiêu đề' },
      { key: 'resolved', label: 'Xử lý', type: 'check' },
      { key: 'escalated', label: 'Đẩy lên', type: 'check' },
    ],
    listFields: ['name', 'alert_date', 'severity', 'alert_type', 'title',
                  'resolved', 'escalated', 'assigned_to', 'reference_doctype', 'reference_name'],
  },
  // Trợ lý AI: phiếu đề nghị thay đổi phần mềm (UX-V65-08)
  'SC Change Request': {
    module: 'm11', moduleLabel: 'Quản trị', label: 'Đề nghị thay đổi phần mềm', icon: 'message-square',  // UX-V66-08
    listColumns: [
      { key: 'name', label: 'Số phiếu', mono: true },
      { key: 'title', label: 'Tiêu đề' },
      { key: 'recommendation', label: 'Kết luận của trợ lý' },
      { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'requested_by_name', label: 'Người đề nghị' },  // UX-V66-07
      { key: 'creation', label: 'Ngày lập', type: 'date' },
    ],
    listFields: ['name', 'title', 'recommendation', 'status', 'requested_by_name', 'creation', 'area'],
  },
  'SC Alert Rule': {
    module: 'm11', label: 'Cấu hình rule', icon: 'sliders',
    listColumns: [
      { key: 'name', label: 'AR', mono: true },
      { key: 'title', label: 'Tiêu đề' },
      { key: 'alert_type', label: 'Loại', translate: true },
      { key: 'severity', label: 'Mức', type: 'badge', badgeMap: STATUS_BADGE },
      { key: 'frequency', label: 'Tần suất' },
      { key: 'enabled', label: 'Bật', type: 'check' },
    ],
    listFields: ['name', 'title', 'alert_type', 'severity', 'frequency', 'enabled',
                  'channel_email', 'channel_inapp', 'channel_sms'],
  },
}

// F05 — Hội đồng
DT['SC Council'] = {
  module: 'm9', label: 'Hội đồng', icon: 'users',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true },
    { key: 'council_type', label: 'Loại' },
    { key: 'council_name', label: 'Tên hội đồng' },
    { key: 'decision_no', label: 'Số QĐ' },
    { key: 'valid_from', label: 'Hiệu lực từ', type: 'date' },
    { key: 'valid_to', label: 'Đến', type: 'date' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'council_type', 'council_name', 'decision_no', 'valid_from', 'valid_to', 'status', 'docstatus', 'approval_status'],
}

// F03 — bộ máy duyệt (đăng ký để DocList/DocView mở được)
DT['SC Approval Rule'] = {
  module: 'm0', label: 'Quy tắc duyệt', icon: 'approve',
  listColumns: [
    { key: 'name', label: 'Quy tắc' },
    { key: 'document_type', label: 'Chứng từ', translate: true },
    { key: 'priority', label: 'Ưu tiên', align: 'right' },
    { key: 'enabled', label: 'Hiệu lực', type: 'check' },
  ],
  listFields: ['name', 'document_type', 'priority', 'enabled'],
}
DT['SC Approval Delegation'] = {
  module: 'm11', label: 'Ủy quyền duyệt', icon: 'users',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true },
    { key: 'delegator_name', label: 'Người ủy quyền' },
    { key: 'delegate_name', label: 'Người được ủy quyền' },
    { key: 'from_date', label: 'Từ ngày', type: 'date' },
    { key: 'to_date', label: 'Đến ngày', type: 'date' },
    { key: 'enabled', label: 'Hiệu lực', type: 'check' },
  ],
  listFields: ['name', 'delegator', 'delegator_name', 'delegate', 'delegate_name', 'from_date', 'to_date', 'enabled'],
}

// DocType list per module — 1 doctype có thể ở nhiều module qua extraModules
export const MODULE_DOCTYPES = (() => {
  const m = {}
  Object.entries(DT).forEach(([dt, cfg]) => {
    const mods = [cfg.module, ...(cfg.extraModules || [])]
    for (const mod of mods) {
      m[mod] = m[mod] || []
      m[mod].push({ dt, label: cfg.label, icon: cfg.icon })
    }
  })
  // M5 Quản lý lô vật tư: SC Batch sắp xếp theo HSD (FEFO) làm view chính
  if (!m['m5']) m['m5'] = []
  m['m5'].push(
    { dt: 'SC Batch', label: 'Danh sách lô vật tư', icon: 'clock',
      defaultOrderBy: 'expiry_date asc',
      defaultFilters: [['blocked', '=', 0]] },
  )
  return m
})()

// F07 — quy tắc định dạng mã dùng chung / mã BHYT
DT['SC Code Format Rule'] = {
  module: 'm0', label: 'Quy tắc định dạng mã', icon: 'sliders',
  listColumns: [
    { key: 'name', label: 'Quy tắc' },
    { key: 'code_field', label: 'Áp dụng cho', translate: true },
    { key: 'regex', label: 'Biểu thức', mono: true },
    { key: 'effective_from', label: 'Hiệu lực từ', type: 'date' },
    { key: 'enabled', label: 'Đang dùng', type: 'check' },
  ],
  listFields: ['name', 'code_field', 'regex', 'effective_from', 'effective_to', 'enabled'],
}

// F08 — điều kiện bảo quản
DT['SC Storage Condition'] = {
  module: 'm0', label: 'Điều kiện bảo quản', icon: 'thermometer',
  listColumns: [
    { key: 'name', label: 'Điều kiện' },
    { key: 'temp_min', label: 'Từ (°C)', align: 'right' },
    { key: 'temp_max', label: 'Đến (°C)', align: 'right' },
    { key: 'cold_chain', label: 'Dây chuyền lạnh', type: 'check' },
    { key: 'protect_from_light', label: 'Tránh sáng', type: 'check' },
  ],
  listFields: ['name', 'temp_min', 'temp_max', 'humidity_max', 'cold_chain', 'protect_from_light'],
}

// F11 — loại giấy tờ NCC
DT['SC Supplier Doc Type'] = {
  module: 'm0', label: 'Loại giấy tờ NCC', icon: 'file-text',
  listColumns: [
    { key: 'name', label: 'Loại giấy tờ' },
    { key: 'applies_to', label: 'Áp dụng cho' },
    { key: 'is_mandatory', label: 'Bắt buộc', type: 'check' },
    { key: 'has_expiry', label: 'Có hạn', type: 'check' },
    { key: 'warn_days', label: 'Báo trước (ngày)', align: 'right' },
  ],
  listFields: ['name', 'applies_to', 'is_mandatory', 'has_expiry', 'warn_days'],
}

// F17 — báo giá, so sánh báo giá (mua ngoài thầu)
DT['SC Supplier Quotation'] = {
  module: 'm2', label: 'Báo giá NCC', icon: 'file-text',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true },
    { key: 'supplier_name', label: 'NCC' },
    { key: 'purchase_method', label: 'Hình thức' },
    { key: 'quotation_date', label: 'Ngày', type: 'date' },
    { key: 'valid_till', label: 'Hiệu lực đến', type: 'date' },
    { key: 'grand_total', label: 'Tổng tiền', type: 'currency', align: 'right' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'supplier', 'supplier_name', 'purchase_method', 'quotation_date', 'valid_till', 'grand_total',
               'status', 'docstatus', 'approval_status'],
}
DT['SC Quotation Comparison'] = {
  module: 'm2', label: 'So sánh báo giá', icon: 'scale',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true },
    { key: 'title', label: 'Nội dung' },
    { key: 'comparison_date', label: 'Ngày', type: 'date' },
    { key: 'selected_supplier', label: 'NCC được chọn' },
  ],
  listFields: ['name', 'title', 'comparison_date', 'selected_supplier', 'selected_quotation', 'docstatus'],
}
DT['SC Batch Status Change'] = {
  module: 'm4', label: 'Phiếu đổi trạng thái lô', icon: 'shield',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true },
    { key: 'batch', label: 'Lô', mono: true },
    { key: 'item', label: 'Vật tư' },
    { key: 'from_status', label: 'Từ', type: 'badge', badgeMap: STATUS_BADGE },
    { key: 'to_status', label: 'Sang', type: 'badge', badgeMap: STATUS_BADGE },
    { key: 'warehouse', label: 'Kho' },
  ],
  listFields: ['name', 'batch', 'item', 'from_status', 'to_status', 'warehouse', 'docstatus'],
}
Object.assign(STATUS_BADGE, {
  'Chờ kiểm nhập': 'sc-badge-warning', 'Khả dụng': 'sc-badge-success', 'Biệt trữ': 'sc-badge-warning',
  'Đủ': 'sc-badge-success', 'Thiếu được phép bổ sung': 'sc-badge-warning', 'Thiếu chặn': 'sc-badge-critical',
  'Tạm khóa': 'sc-badge-critical', 'Thu hồi': 'sc-badge-critical', 'Chờ hủy': 'sc-badge-critical', 'Đã hủy': 'sc-badge-neutral',
})
DT['SC Receipt Doc Type'] = {
  module: 'm3', label: 'Loại chứng từ nhận hàng', icon: 'file-text',
  listColumns: [
    { key: 'doc_name', label: 'Chứng từ' },
    { key: 'apply_rule', label: 'Áp dụng' },
    { key: 'level', label: 'Mức' },
    { key: 'is_blocking', label: 'Chặn nhập kho', type: 'check' },
    { key: 'allow_later_days', label: 'Bổ sung sau (ngày)', align: 'right' },
    { key: 'enabled', label: 'Đang dùng', type: 'check' },
  ],
  listFields: ['name', 'doc_name', 'apply_rule', 'level', 'is_blocking', 'allow_later_days', 'enabled'],
}
DT['SC Receiving Inspection Record'] = {
  module: 'm3', label: 'Biên bản kiểm nhập', icon: 'check',
  listColumns: [
    { key: 'name', label: 'Số biên bản', mono: true },
    { key: 'inspection_date', label: 'Ngày', type: 'date' },
    { key: 'supplier_name', label: 'NCC' },
    { key: 'conclusion', label: 'Kết luận', type: 'badge', badgeMap: STATUS_BADGE },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'inspection_date', 'supplier', 'supplier_name', 'conclusion', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Đạt': 'sc-badge-success', 'Đạt một phần': 'sc-badge-warning', 'Không đạt': 'sc-badge-critical',
  'Chờ xác nhận hội đồng': 'sc-badge-warning', 'Đã ký': 'sc-badge-success' })
DT['SC Disposal Request'] = {
  module: 'm4', label: 'Đề nghị hủy', icon: 'alert-triangle',
  listColumns: [
    { key: 'name', label: 'Số', mono: true },
    { key: 'request_date', label: 'Ngày', type: 'date' },
    { key: 'warehouse', label: 'Kho' },
    { key: 'reason_type', label: 'Lý do' },
    { key: 'total_amount', label: 'Giá trị', type: 'currency', align: 'right' },
    // UX-V39-05: "Đã hủy" (đã ghi sổ tiêu hủy) hiển thị "Đã tiêu hủy"; chứng từ bị hủy hiện "Hủy chứng từ"
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE,
      value: (r) => r.docstatus === 2 ? 'Hủy chứng từ' : r.status, labels: { 'Đã hủy': 'Đã tiêu hủy' } },
  ],
  listFields: ['name', 'request_date', 'warehouse', 'reason_type', 'total_amount', 'status', 'docstatus', 'approval_status'],
}
Object.assign(STATUS_BADGE, { 'Chờ trả NCC': 'sc-badge-warning', 'Đã trả NCC': 'sc-badge-success', 'Chờ thẩm định': 'sc-badge-warning', 'Chờ phê duyệt': 'sc-badge-warning', 'Đã hủy': 'sc-badge-neutral',
  'Hủy chứng từ': 'sc-badge-neutral' })
DT['SC Period Closing'] = {  // UX-R10-G3-08: khóa kỳ toàn viện (kế toán trưởng) — không phải "Khóa kỳ kho" của Quản lý kho
  module: 'm8', label: 'Khóa kỳ', icon: 'shield',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true },
    { key: 'period_type', label: 'Loại kỳ' },
    { key: 'from_date', label: 'Từ', type: 'date' },
    { key: 'to_date', label: 'Đến', type: 'date' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'period_type', 'from_date', 'to_date', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Đã khóa': 'sc-badge-critical', 'Mở lại': 'sc-badge-warning', 'Mở': 'sc-badge-neutral' })
DT['SC Transfer Receipt'] = {
  module: 'm6', label: 'Xác nhận nhận chuyển kho', icon: 'check',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true },
    { key: 'transfer', label: 'Phiếu chuyển', mono: true },
    { key: 'to_warehouse', label: 'Kho nhận' },
    { key: 'received_on', label: 'Lúc nhận', type: 'date' },
    { key: 'result', label: 'Kết quả', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'transfer', 'to_warehouse', 'received_on', 'result', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Chờ nhận': 'sc-badge-warning', 'Đã nhận đủ': 'sc-badge-success', 'Nhận có chênh lệch': 'sc-badge-warning' })
DT['SC Item Request'] = {
  module: 'm0', label: 'Đề nghị mã vật tư', icon: 'tag',
  listColumns: [
    { key: 'name', label: 'Số phiếu', mono: true },
    { key: 'request_type', label: 'Loại' },
    { key: 'proposed_name', label: 'Tên đề xuất' },
    { key: 'requested_by_dept', label: 'Khoa' },
    { key: 'max_score', label: 'Trùng', type: 'number' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'request_type', 'proposed_name', 'requested_by_dept', 'max_score', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Chờ chuẩn hóa': 'sc-badge-info', 'Chờ hội đồng': 'sc-badge-warning', 'Yêu cầu bổ sung': 'sc-badge-warning',
  'Dùng mã hiện có': 'sc-badge-neutral' })
DT['SC Supplier Onboarding'] = {
  module: 'm1', moduleLabel: 'Nhà cung cấp', label: 'Thẩm định NCC', icon: 'shield',  // UX-V11-06: nhãn đầu form không ghi "Hợp đồng"
  listColumns: [
    { key: 'name', label: 'Số hồ sơ', mono: true },
    { key: 'supplier_name', label: 'Nhà cung cấp' },
    { key: 'source', label: 'Nguồn' },
    { key: 'recommendation', label: 'Kiến nghị' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'supplier_name', 'source', 'recommendation', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Đề nghị': 'sc-badge-info', 'Đang thẩm định': 'sc-badge-warning', 'Tạm ngừng': 'sc-badge-warning',
  'Ngừng': 'sc-badge-critical' })
DT['SC Tender Plan'] = {
  module: 'm1', label: 'Kế hoạch lựa chọn nhà thầu', icon: 'file-text',
  listColumns: [
    { key: 'name', label: 'Số', mono: true },
    { key: 'plan_name', label: 'Tên kế hoạch' },
    { key: 'fiscal_year', label: 'Năm' },
    { key: 'total_value', label: 'Giá trị', type: 'currency' },
    { key: 'packages_value', label: 'Tổng giá gói', type: 'currency' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'plan_name', 'fiscal_year', 'total_value', 'packages_value', 'status', 'docstatus'],
}
DT['SC Tender Package'] = {
  module: 'm1', moduleLabel: 'Đấu thầu & HĐ khung', label: 'Gói thầu', icon: 'file-text',  // UX-V69-13
  listColumns: [
    { key: 'name', label: 'Mã', mono: true },
    { key: 'package_code', label: 'Mã gói' },
    { key: 'package_name', label: 'Tên gói' },
    { key: 'selection_method', label: 'Hình thức' },
    { key: 'package_value', label: 'Giá gói', type: 'currency' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'package_code', 'package_name', 'selection_method', 'package_value', 'status', 'tender_plan'],
}
Object.assign(STATUS_BADGE, { 'Dự kiến': 'sc-badge-neutral', 'Đã phê duyệt KHLCNT': 'sc-badge-info', 'Đã phát hành hồ sơ': 'sc-badge-info',
  'Đang đánh giá': 'sc-badge-warning', 'Có kết quả': 'sc-badge-success', 'Hủy thầu': 'sc-badge-critical', 'Đã phê duyệt': 'sc-badge-success' })
DT['SC Award Decision'] = {
  module: 'm1', label: 'Kết quả lựa chọn nhà thầu', icon: 'check',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true },
    { key: 'decision_no', label: 'Số QĐ' },
    { key: 'decision_date', label: 'Ngày QĐ', type: 'date' },
    { key: 'package_name', label: 'Gói thầu' },
    { key: 'total_amount', label: 'Tổng giá trúng', type: 'currency' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'decision_no', 'decision_date', 'package_name', 'total_amount', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Đã ghi nhận': 'sc-badge-success' })
DT['SC Contract Amendment'] = {
  module: 'm1', label: 'Phụ lục hợp đồng', icon: 'file-text',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true },
    { key: 'amendment_no', label: 'Số phụ lục' },
    { key: 'framework_contract', label: 'Hợp đồng', mono: true },
    { key: 'amendment_type', label: 'Loại' },
    { key: 'effective_date', label: 'Hiệu lực', type: 'date' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'amendment_no', 'framework_contract', 'amendment_type', 'effective_date', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Có hiệu lực': 'sc-badge-success', 'Liquidated': 'sc-badge-neutral' })
DT['SC Department Forecast'] = {
  module: 'm2', label: 'Dự trù của khoa', icon: 'file-text',
  listColumns: [
    { key: 'name', label: 'Số phiếu', mono: true },
    { key: 'department', label: 'Khoa' },
    { key: 'period_type', label: 'Loại' },
    { key: 'fiscal_year', label: 'Năm' },
    { key: 'total_amount', label: 'Tiền dự kiến', type: 'currency' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'department', 'period_type', 'fiscal_year', 'total_amount', 'status', 'docstatus'],
}
DT['SC Forecast Consolidation'] = {
  module: 'm2', label: 'Tổng hợp dự trù', icon: 'bar-chart',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true },
    { key: 'title', label: 'Đợt' },
    { key: 'fiscal_year', label: 'Năm' },
    { key: 'deadline', label: 'Hạn nộp', type: 'date' },
    { key: 'total_amount', label: 'Đề xuất mua', type: 'currency' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'title', 'fiscal_year', 'deadline', 'total_amount', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Trưởng khoa duyệt': 'sc-badge-info', 'Đã gửi phòng VT': 'sc-badge-info', 'Đã điều chỉnh': 'sc-badge-warning',
  'Đã tạo kế hoạch': 'sc-badge-success' })
Object.assign(STATUS_BADGE, { 'Chưa phản hồi': 'sc-badge-warning', 'Xác nhận đủ': 'sc-badge-success',
  'Xác nhận một phần': 'sc-badge-warning', 'Từ chối': 'sc-badge-critical' })
DT['SC Scan Log'] = {
  module: 'm4', label: 'Nhật ký quét mã', icon: 'scan',
  listColumns: [
    { key: 'scanned_at', label: 'Thời điểm', type: 'datetime' },
    { key: 'user', label: 'Người quét' },
    { key: 'context', label: 'Nghiệp vụ' },
    { key: 'item', label: 'Vật tư', mono: true },
    { key: 'batch_no', label: 'Lô' },
    { key: 'serial_no', label: 'Seri' },
    { key: 'reference_name', label: 'Chứng từ', mono: true },
    { key: 'result', label: 'Kết quả', type: 'badge', badgeMap: { OK: 'sc-badge-success', 'Cảnh báo': 'sc-badge-warning', 'Lỗi': 'sc-badge-critical' } },
  ],
  listFields: ['name', 'scanned_at', 'user', 'context', 'item', 'batch_no', 'serial_no', 'reference_name', 'result'],
  readonly: true,
}
DT['SC Monitoring Point'] = {
  module: 'm4', label: 'Điểm đo nhiệt độ', icon: 'thermometer',
  listColumns: [
    { key: 'point_name', label: 'Điểm đo' }, { key: 'warehouse', label: 'Kho' }, { key: 'point_type', label: 'Loại' },
    { key: 'reading_times', label: 'Giờ đo' }, { key: 'last_temperature', label: '°C gần nhất' },
    { key: 'last_reading_time', label: 'Lúc', type: 'datetime' },
  ],
  listFields: ['name', 'point_name', 'warehouse', 'point_type', 'reading_times', 'last_temperature', 'last_reading_time'],
}
DT['SC Environment Reading'] = {
  module: 'm4', label: 'Lần đo nhiệt độ, độ ẩm', icon: 'thermometer',
  listColumns: [
    { key: 'reading_time', label: 'Thời điểm', type: 'datetime' }, { key: 'point', label: 'Điểm đo' },
    { key: 'temperature', label: '°C' }, { key: 'humidity', label: '%RH' }, { key: 'source', label: 'Nguồn' },
    { key: 'out_of_range', label: 'Ngoài ngưỡng', type: 'check' }, { key: 'incident', label: 'Sự cố', mono: true },
  ],
  listFields: ['name', 'reading_time', 'point', 'temperature', 'humidity', 'source', 'out_of_range', 'incident'],
}
DT['SC Environment Incident'] = {
  module: 'm4', label: 'Sự cố nhiệt độ, độ ẩm', icon: 'siren',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'point', label: 'Điểm đo' }, { key: 'start_time', label: 'Bắt đầu', type: 'datetime' },
    { key: 'max_deviation', label: 'Lệch lớn nhất' }, { key: 'decision', label: 'Quyết định' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'point', 'start_time', 'max_deviation', 'decision', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Mở': 'sc-badge-critical', 'Đã xử lý': 'sc-badge-success' })
DT['SC Stock Count Campaign'] = {
  module: 'm9', label: 'Đợt kiểm kê', icon: 'clipboard-check',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'title', label: 'Đợt' }, { key: 'campaign_type', label: 'Loại' },
    { key: 'cutoff_time', label: 'Chốt sổ', type: 'datetime' }, { key: 'counted_lines', label: 'Đã đếm' }, { key: 'total_lines', label: 'Tổng' },
    { key: 'recount_lines', label: 'Chờ đếm lại' },  // UX-V48-03
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'title', 'campaign_type', 'cutoff_time', 'counted_lines', 'total_lines', 'recount_lines', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Lập kế hoạch': 'sc-badge-neutral', 'Đang đếm': 'sc-badge-info', 'Đếm lại': 'sc-badge-warning',
  'Chờ ký biên bản': 'sc-badge-warning', 'Chờ duyệt xử lý': 'sc-badge-warning', 'Hoàn tất': 'sc-badge-success' })
DT['SC Cabinet Par Level'] = {
  module: 'm6', label: 'Cơ số tủ trực', icon: 'layers',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'cabinet', label: 'Tủ trực' }, { key: 'department', label: 'Khoa' },
    { key: 'effective_from', label: 'Hiệu lực từ', type: 'date' }, { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'cabinet', 'department', 'effective_from', 'status', 'docstatus'],
}
DT['SC Cabinet Replenishment'] = {
  module: 'm6', label: 'Phiếu bù tủ trực', icon: 'refresh-ccw',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'cabinet', label: 'Tủ trực' }, { key: 'posting_date', label: 'Ngày', type: 'date' },
    { key: 'mode', label: 'Hình thức' }, { key: 'total_replenish_qty', label: 'Tổng SL bù' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'cabinet', 'posting_date', 'mode', 'total_replenish_qty', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Chờ hiệu lực': 'sc-badge-info', 'Hết hiệu lực': 'sc-badge-neutral', 'Chờ cấp': 'sc-badge-warning',
  'Đang chuyển': 'sc-badge-info', 'Đã nhận': 'sc-badge-success' })
DT['SC E-Invoice Inbox'] = {
  module: 'm8', label: 'Hóa đơn điện tử đầu vào', icon: 'receipt',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'seller_name', label: 'Người bán' }, { key: 'invoice_series', label: 'Ký hiệu' },
    { key: 'invoice_no', label: 'Số' }, { key: 'invoice_date', label: 'Ngày', type: 'date' }, { key: 'total', label: 'Tổng', type: 'currency' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'seller_name', 'invoice_series', 'invoice_no', 'invoice_date', 'total', 'status'],
}
DT['SC Supplier Item Alias'] = {
  module: 'm8', label: 'Ánh xạ tên hàng NCC', icon: 'link',
  listColumns: [{ key: 'supplier', label: 'NCC' }, { key: 'seller_item_name', label: 'Tên hàng NCC' }, { key: 'item', label: 'Vật tư' }, { key: 'hits', label: 'Số lần dùng' }],
  listFields: ['name', 'supplier', 'seller_item_name', 'item', 'hits'],
}
Object.assign(STATUS_BADGE, { 'Đã khớp': 'sc-badge-info', 'Chênh lệch': 'sc-badge-warning', 'Đã tạo hóa đơn': 'sc-badge-success', 'Từ chối': 'sc-badge-critical' })
DT['SC Payment Request'] = {
  module: 'm8', label: 'Đề nghị thanh toán', icon: 'banknote',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'supplier_name', label: 'NCC' }, { key: 'request_type', label: 'Loại' },
    { key: 'request_date', label: 'Ngày', type: 'date' }, { key: 'net_total', label: 'Số tiền chi', type: 'currency' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE, labels: { 'Từ chối': 'Bị từ chối' },
      value: (r) => (r.docstatus === 0 && ['Từ chối', 'Đã trả lại để sửa'].includes(r.approval_status)) ? r.approval_status : r.status },  // UX-V102-03, UX-R11-G3-R10-G3-12
  ],
  listFields: ['name', 'supplier_name', 'request_type', 'request_date', 'net_total', 'status', 'docstatus', 'approval_status'],
}
Object.assign(STATUS_BADGE, { 'Chờ KTT': 'sc-badge-warning', 'Chờ GĐ': 'sc-badge-warning', 'Đã chi một phần': 'sc-badge-info', 'Đã chi': 'sc-badge-success', 'Hủy': 'sc-badge-neutral' })
DT['SC Supplier Reconciliation'] = {
  module: 'm8', label: 'Đối chiếu công nợ NCC', icon: 'scale',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'supplier_name', label: 'NCC' }, { key: 'to_date', label: 'Đến ngày', type: 'date' },
    { key: 'closing', label: 'Số dư BV', type: 'currency' }, { key: 'difference', label: 'Chênh lệch', type: 'currency' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'supplier_name', 'to_date', 'closing', 'difference', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Đã gửi NCC': 'sc-badge-info', 'NCC đã xác nhận': 'sc-badge-success', 'Có chênh lệch': 'sc-badge-warning', 'Đã chốt': 'sc-badge-success', 'Đã thay thế': 'sc-badge-neutral' })
DT['SC VEN Review'] = {
  module: 'm0', label: 'Rà soát VEN', icon: 'layers',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'title', label: 'Nội dung' }, { key: 'review_date', label: 'Ngày', type: 'date' },
    { key: 'summary', label: 'Thay đổi' }, { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'title', 'review_date', 'summary', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Đã áp dụng': 'sc-badge-success' })
DT['SC Supplier Scorecard'] = {
  module: 'm0', moduleLabel: 'Nhà cung cấp', label: 'Phiếu đánh giá NCC', icon: 'star',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'supplier_name', label: 'NCC' }, { key: 'period_to', label: 'Đến ngày', type: 'date' },
    { key: 'total_score', label: 'Điểm', align: 'right' },
    { key: 'grade', label: 'Hạng', type: 'badge', badgeMap: { A: 'sc-badge-success', B: 'sc-badge-info', C: 'sc-badge-warning', D: 'sc-badge-critical', 'Không đủ dữ liệu': 'sc-badge-neutral' } },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'supplier_name', 'period_to', 'total_score', 'grade', 'status', 'docstatus'],
}
DT['SC Supplier Scorecard Template'] = {
  module: 'm0', label: 'Mẫu đánh giá NCC', icon: 'list',
  listColumns: [{ key: 'name', label: 'Tên mẫu' }, { key: 'is_default', label: 'Mặc định', type: 'check' }],
  listFields: ['name', 'is_default'],
}
DT['SC Medical Service'] = {
  module: 'm2', label: 'Dịch vụ kỹ thuật', icon: 'clipboard-check',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'service_name', label: 'Tên dịch vụ' }, { key: 'bhyt_code', label: 'Mã BHYT', mono: true },
    { key: 'department', label: 'Khoa' }, { key: 'active_norm', label: 'Định mức hiệu lực', mono: true },
  ],
  listFields: ['name', 'service_name', 'bhyt_code', 'department', 'active_norm'],
}
DT['SC Consumption Norm'] = {
  module: 'm2', label: 'Định mức tiêu hao', icon: 'layers',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'service_name', label: 'Dịch vụ' }, { key: 'version', label: 'PB', align: 'right' },
    { key: 'effective_from', label: 'Hiệu lực từ', type: 'date' }, { key: 'effective_to', label: 'Đến', type: 'date' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'service_name', 'version', 'effective_from', 'effective_to', 'status', 'docstatus'],
}

// F31 — Tiêu hao theo lượt khám từ HIS (không lưu thông tin cá nhân)
DT['SC Consumption Record'] = {
  module: 'm7', label: 'Tiêu hao từ HIS', icon: 'list', readonly: true,  // UX-V15-06: bản ghi do API / hàng chờ HIS tạo
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'consumed_on', label: 'Thời điểm', type: 'date' },
    { key: 'encounter_id', label: 'Mã lượt KCB', mono: true }, { key: 'item', label: 'Vật tư' },
    { key: 'qty', label: 'SL', align: 'right' }, { key: 'warehouse', label: 'Kho' }, { key: 'department', label: 'Khoa' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'consumed_on', 'encounter_id', 'item', 'qty', 'warehouse', 'department', 'status', 'docstatus'],
}
DT['SC Integration Source'] = {
  module: 'm7', label: 'Nguồn tích hợp HIS', icon: 'refresh-ccw',
  listColumns: [{ key: 'name', label: 'Mã', mono: true }, { key: 'source_name', label: 'Hệ thống' },
    { key: 'enabled', label: 'Bật', type: 'check' }, { key: 'last_received_at', label: 'Nhận lần cuối', type: 'date' }],
  listFields: ['name', 'source_name', 'enabled', 'last_received_at'],
}
Object.assign(STATUS_BADGE, { 'Đã trừ kho': 'sc-badge-success', 'Lỗi ánh xạ': 'sc-badge-critical', 'Thiếu tồn': 'sc-badge-warning',
  'Đã hủy theo HIS': 'sc-badge-neutral', 'Chờ xử lý': 'sc-badge-warning' })

// F36 — Xuất bút toán cho phần mềm kế toán
DT['SC Journal Export'] = {
  module: 'm8', label: 'Xuất bút toán', icon: 'download',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'from_date', label: 'Từ', type: 'date' }, { key: 'to_date', label: 'Đến', type: 'date' },
    { key: 'export_type', label: 'Loại' }, { key: 'format', label: 'Định dạng' },
    { key: 'total_debit', label: 'Tổng Nợ', type: 'currency', align: 'right' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'from_date', 'to_date', 'export_type', 'format', 'total_debit', 'status', 'docstatus'],
}
DT['SC Account Mapping'] = {
  module: 'm8', label: 'Ánh xạ tài khoản', icon: 'layers',
  listColumns: [{ key: 'regime', label: 'Chế độ' }, { key: 'sc_account', label: 'TK SupplyCore', mono: true },
    { key: 'external_account_code', label: 'TK đích', mono: true }, { key: 'external_sub_code', label: 'Mã chi tiết' },
    { key: 'confirmed', label: 'KTT xác nhận', type: 'check' }],
  listFields: ['name', 'regime', 'sc_account', 'external_account_code', 'external_sub_code', 'confirmed'],
}
Object.assign(STATUS_BADGE, { 'Đã xuất': 'sc-badge-success', 'Đã hủy': 'sc-badge-neutral' })

// Nhãn nút submit khác "Gửi duyệt" cho chứng từ mà submit là hành động nghiệp vụ, không phải trình duyệt
// U-03: mặc định "Ghi sổ" — bấm là chứng từ có hiệu lực ngay, không phải gửi đi duyệt
export const SUBMIT_LABELS = { 'SC Journal Export': 'Xuất file', 'SC Consumption Record': 'Ghi trừ kho', 'SC ABC Analysis': 'Chốt kỳ phân tích',
  'SC Purchase Receipt': 'Ghi nhập kho', 'SC Stock Entry': 'Ghi sổ kho', 'SC Patient Dispensing': 'Ghi cấp phát',
  'SC Purchase Order': 'Phát hành đơn', 'SC Material Request': 'Chốt yêu cầu', 'Framework Contract': 'Kích hoạt hợp đồng',
  'SC Period Closing': 'Khóa kỳ',
  'SC Award Decision': 'Ghi nhận kết quả', 'SC Consumption Norm': 'Ban hành định mức' }  // UX-V14-09
export const submitLabel = (dt) => SUBMIT_LABELS[dt] || 'Ghi sổ'

// F37 — Hóa chất
DT['SC Chemical Incident'] = {
  module: 'm4', label: 'Sự cố hóa chất', icon: 'alert-triangle',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'incident_date', label: 'Thời điểm', type: 'date' },
    { key: 'incident_type', label: 'Loại' }, { key: 'item', label: 'Hóa chất' }, { key: 'warehouse', label: 'Kho' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'incident_date', 'incident_type', 'item', 'warehouse', 'status'],
}
DT['SC Chemical Regulation List'] = {
  module: 'm0', label: 'Danh mục hóa chất theo văn bản', icon: 'list',
  listColumns: [{ key: 'cas_no', label: 'CAS', mono: true }, { key: 'chemical_name', label: 'Tên' }, { key: 'list_type', label: 'Danh mục' },
    { key: 'threshold_kg', label: 'Ngưỡng (kg)', align: 'right' }, { key: 'legal_reference', label: 'Văn bản' }],
  listFields: ['name', 'cas_no', 'chemical_name', 'list_type', 'threshold_kg', 'legal_reference'],
}
DT['SC GHS Class'] = {
  module: 'm0', label: 'Nhóm nguy hại GHS', icon: 'alert-triangle',
  listColumns: [{ key: 'name', label: 'Nhóm' }, { key: 'pictogram', label: 'Hình đồ', mono: true }],
  listFields: ['name', 'pictogram'],
}
Object.assign(STATUS_BADGE, { 'Mới': 'sc-badge-critical', 'Đang xử lý': 'sc-badge-warning', 'Đã khắc phục': 'sc-badge-success' })

// F38 — Phân tích ABC, ABC-VEN
DT['SC ABC Analysis'] = {
  module: 'm2', label: 'Phân tích ABC-VEN', icon: 'bar-chart',
  listColumns: [
    { key: 'name', label: 'Mã', mono: true }, { key: 'from_date', label: 'Từ', type: 'date' }, { key: 'to_date', label: 'Đến', type: 'date' },
    { key: 'basis', label: 'Cơ sở' }, { key: 'total_value', label: 'Tổng giá trị', type: 'currency', align: 'right' },
    { key: 'status', label: 'Trạng thái', type: 'badge', badgeMap: STATUS_BADGE },
  ],
  listFields: ['name', 'from_date', 'to_date', 'basis', 'total_value', 'status', 'docstatus'],
}
Object.assign(STATUS_BADGE, { 'Đã chốt': 'sc-badge-success' })

// UX-V30-05: loại dữ liệu có trên máy chủ nhưng trước đây giao diện báo "DocType không tồn tại" — mở được ở chế độ chỉ xem
for (const [dt, label, module, icon] of [
  ['Procurement Plan', 'Kế hoạch mua sắm', 'm2', 'calendar'],
  ['Release Order', 'Lệnh xuất theo hợp đồng', 'm1', 'file-text'],
  ['QC Checklist Template', 'Mẫu danh mục kiểm tra QC', 'm3', 'clipboard-check'],
  ['Batch Expiry Alert', 'Cảnh báo lô sắp hết hạn', 'm5', 'alert-triangle'],
  ['FEFO Picker Rule', 'Quy tắc xuất theo hạn dùng (FEFO)', 'm5', 'layers'],
  ['Putaway Rule', 'Quy tắc xếp hàng lên kệ', 'm4', 'package-plus'],
  ['SC HIS Warehouse Map', 'Ánh xạ kho HIS', 'm7', 'map'],
  ['SC Integration Log', 'Nhật ký tích hợp HIS', 'm7', 'list'],
]) {
  if (!DT[dt]) {
    DT[dt] = { module, label, icon, readonly: true,
      listColumns: [{ key: 'name', label: 'Số', mono: true }, { key: 'modified', label: 'Cập nhật', type: 'date' }],
      listFields: ['name', 'modified', 'docstatus'] }
  }
}
