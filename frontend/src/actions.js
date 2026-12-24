// Per-DocType custom actions (whitelisted methods từ Python backend)
// selfApproval: true   → ẩn khi người xem là người lập (F02-BR01; server cũng chặn)
// scopeWarehouse: 'f'  → ẩn khi kho ở field f nằm ngoài phạm vi của người xem (F02-BR04)
// Method names verified từ doctype.py thực tế (UC-01..34)
// F03: Trình duyệt / Duyệt / Từ chối của PO, HĐ khung, HĐ mua, phiếu chi, yêu cầu vật tư nằm ở
// components/ApprovalCard.vue (bộ máy duyệt dùng chung), không khai báo ở đây.

// UX-V98-01: dòng biên bản ghi Đạt trái với KCS Không đạt (máy chủ ghi dấu ⚠ vào ghi chú dòng)
function recordClashNote(d) {
  const rows = (d.items || []).filter(i => (i.note || '').startsWith('⚠ Lệch KCS')).map(i => i.idx)
  return rows.length ? `⚠ Dòng ${rows.join(', ')}: biên bản ghi Đạt nhưng phiếu KCS kết luận Không đạt — xem Ghi chú dòng.` : ''
}

// UX-R5-G3-02: biên bản đối chiếu đã chuyển KTT (đang chờ duyệt / đã duyệt) — ẩn các nút sửa số liệu
const _reconInApproval = (d) => ["Chờ duyệt", "Đã duyệt"].includes(d.approval_status)

import { useAuthStore } from './stores/auth'
import { todayISO } from './utils'  // UX-R7-G3-04
// UX-R6-R6-G3-09: lựa chọn chỉ dành cho Kế toán trưởng (Administrator / System Manager vẫn thấy)
function _isKTT() {
  const u = useAuthStore().user || {}
  const roles = (u.roles || []).map(r => r.role || r)
  return u.name === 'Administrator' || roles.includes('SupplyCore Chief Accountant') || roles.includes('System Manager')
}

// F39: vật tư nhiều cỡ — tạo mã cỡ kế thừa từ mã gốc của dòng; sao chép số lưu hành cho các cỡ
const FC_SIZE_ACTIONS = [
  { apiMethod: 'supplycore.utils.contract_rows.make_size_items', apiNameArg: 'framework_contract', label: 'Tạo mã cỡ cho dòng',
    icon: 'plus', variant: 'secondary', roles: ['SupplyCore Manager', 'SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager'],
    needPerm: ['SC Item', 'create'],  // UX-R13-G1-05: máy chủ chặn vai không được tạo mã vật tư → ẩn nút theo DocPerm create SC Item
    // HDND-B-12: chỉ hợp đồng nháp chưa trình (đang chờ duyệt / đã duyệt thì nội dung đã khóa → thêm cỡ bằng phụ lục)
    when: (d) => d.docstatus === 0 && !d.__islocal && !['Approved', 'Manager Review', 'Executive Review'].includes(d.approval_stage)
      && !['Chờ duyệt', 'Đã duyệt'].includes(d.approval_status),
    successMsg: (r) => `Đã gắn ${r?.attached ?? 0} mã cỡ vào bảng Cỡ`,
    args: [
      { key: 'row', label: 'STT dòng hợp đồng', type: 'text', required: true },
      { key: 'sizes', label: 'Các cỡ (cách nhau dấu phẩy; mã hãng sau dấu |, vd: 6.5 | MS-894142, 7.0, 7.5)', type: 'textarea', required: true },
      { key: 'attach', label: 'Gắn vào bảng Cỡ', type: 'select', options: [{ value: '1', label: 'Có' }], default: '1' },
    ] },
  { apiMethod: 'supplycore.utils.contract_rows.copy_reg_no', apiNameArg: 'framework_contract', label: 'Sao chép số lưu hành cho các cỡ',
    icon: 'clipboard-check', variant: 'secondary', roles: ['SupplyCore Manager', 'SupplyCore Item Master', 'System Manager'],
    when: (d) => !d.__islocal && (d.item_sizes || []).length > 0,
    successMsg: (r) => `Đã chép số lưu hành cho ${r?.count ?? 0} mã cỡ`,
    args: [{ key: 'row', label: 'STT dòng (để trống = mọi dòng)', type: 'text' }] },
]

export const ACTIONS = {
  // === F39: chuyển tồn mã chung (nhập trước khi tách cỡ) sang mã cỡ — giữ lô, hạn dùng, giá trị; chỉ quản lý kho / kế toán ===
  'SC Item': [
    { apiMethod: 'supplycore.utils.size_stock.convert_to_sizes', apiNameArg: 'source_item', label: 'Chuyển tồn sang mã cỡ',
      icon: 'arrow-left-right', variant: 'secondary',
      roles: ['SupplyCore Manager', 'SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager'],
      when: (d) => !d.__islocal && !d.disabled,
      note: 'Ghi một phiếu xuất mã chung và một phiếu nhập mã cỡ cùng kho, cùng đơn giá vốn lô nguồn. Mã cỡ phải đã khai ở bảng Cỡ của dòng hợp đồng.',
      successMsg: (r) => `Đã chuyển: phiếu xuất ${r?.issue || ''}, phiếu nhập ${r?.receipt || ''}`,
      args: [
        { key: 'warehouse', label: 'Kho', type: 'text', required: true },
        { key: 'lines', label: 'Mỗi dòng: LÔ | MÃ CỠ | SỐ LƯỢNG (theo ĐVT gốc), vd: GPT-02 | GT-70 | 120', type: 'textarea', required: true },
        { key: 'remarks', label: 'Ghi chú (biên bản kiểm đếm theo cỡ)', type: 'text' },
      ] },
  ],
  // === F38: phân tích ABC ===
  'SC ABC Analysis': [
    { method: 'recompute', label: 'Tính lại theo kỳ, cơ sở, ngưỡng', icon: 'refresh-ccw', variant: 'secondary', when: (d) => d.docstatus === 0 && !d.__islocal },
  ],
  // === F36: xuất bút toán ===
  'SC Journal Export': [
    { method: 'precheck', label: 'Kiểm tra kỳ khóa, ánh xạ, Nợ = Có', icon: 'clipboard-check', variant: 'secondary', when: (d) => d.docstatus === 0 && !d.__islocal },
  ],
  'SC Account Mapping': [
    { method: 'confirm', label: 'KTT xác nhận ánh xạ', icon: 'check', variant: 'primary', when: (d) => !d.__islocal && !d.confirmed },
  ],
  // === F31: tiêu hao từ HIS — xử lý lại sau khi sửa ánh xạ (E1) / bù tồn (E2) ===
  'SC Consumption Record': [
    { method: 'retry', label: 'Xử lý lại (ánh xạ, trừ kho)', icon: 'refresh-ccw', variant: 'primary',
      when: (d) => d.docstatus === 0 && !d.__islocal && ['Lỗi ánh xạ', 'Thiếu tồn', 'Chờ xử lý'].includes(d.status) },
  ],
  // === F30: định mức tiêu hao ===
  'SC Consumption Norm': [
    { method: 'copy_from', label: 'Sao chép từ định mức khác', icon: 'clipboard-check', variant: 'secondary', when: (d) => d.docstatus === 0 && !d.__islocal,
      args: [{ key: 'norm', label: 'Mã định mức nguồn (SC-DMTH-…)', type: 'text', required: true }] },
    { method: 'suggest_from_actual', label: 'Gợi ý từ tiêu hao thực 6 tháng', icon: 'bar-chart', variant: 'secondary', when: (d) => d.docstatus === 0 && !d.__islocal },
  ],
  // === F13: đánh giá NCC ===
  'SC Supplier Scorecard': [
    { method: 'recompute', label: 'Tính lại từ dữ liệu', icon: 'refresh-ccw', variant: 'secondary', when: (d) => d.docstatus === 0 && !d.__islocal },
  ],
  // === F10: rà soát VEN ===
  'SC VEN Review': [
    { method: 'load_items', label: 'Lấy vật tư theo bộ lọc', icon: 'list', variant: 'primary', when: (d) => d.docstatus === 0 && !d.__islocal },
  ],
  // === F35: đối chiếu công nợ ===
  'SC Supplier Reconciliation': [
    { method: 'recompute', label: 'Tính lại từ sổ cái', icon: 'refresh-ccw', variant: 'secondary', when: (d) => d.docstatus === 0 && !d.__islocal && !_reconInApproval(d) },
    { method: 'send_to_supplier', label: 'Gửi NCC xác nhận qua email', icon: 'send', variant: 'primary', when: (d) => d.docstatus === 0 && !d.__islocal && !_reconInApproval(d) },
    { method: 'record_supplier_balance', label: 'Ghi số dư NCC xác nhận', icon: 'edit', variant: 'secondary', when: (d) => d.docstatus === 0 && !d.__islocal && !_reconInApproval(d),
      args: [{ key: 'supplier_closing', label: 'Số dư cuối kỳ theo NCC (đồng)', type: 'text', required: true },
             { key: 'source', label: 'Nguồn', type: 'select', options: ['Bản ký scan', 'Email', 'Điện thoại'], required: true },
             { key: 'note', label: 'Ý kiến NCC', type: 'textarea' }] },
    // UX-R4-G3-04: Kế toán lập, Kế toán trưởng ký chốt
    { method: 'request_sign', label: 'Chuyển KTT ký', icon: 'send', variant: 'primary', roles: ['SupplyCore Accountant'],
      when: (d) => d.docstatus === 0 && !d.__islocal && !!d.supplier_confirm_source && !_reconInApproval(d) },
  ],
  // === F34: đề nghị thanh toán ===
  'SC Payment Request': [
    { method: 'refresh_docs', label: 'Gom lại hồ sơ thanh toán', icon: 'refresh-ccw', variant: 'secondary', roles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager'], when: (d) => d.docstatus === 0 && !d.__islocal },
    { method: 'make_payment_entry', label: 'Lập phiếu chi', icon: 'banknote', variant: 'primary', roles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager'],
      when: (d) => d.docstatus === 1 && ['Đã duyệt', 'Đã chi một phần'].includes(d.status),
      navigateOnSuccess: { type: 'doc', dt: 'SC Payment Entry', from: 'payment_entry' } },
    { method: 'export_unc', label: 'Xuất ủy nhiệm chi (CSV)', icon: 'download', variant: 'secondary', when: (d) => d.docstatus === 1,
      roles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager'],  // UX-V35-05
      download: (d) => `/api/method/supplycore.utils.payment_request.export_unc?names=${encodeURIComponent(d.name)}` },
  ],
  // === F33: hóa đơn điện tử ===
  'SC E-Invoice Inbox': [
    { method: 'rematch', label: 'Đối chiếu lại', icon: 'refresh-ccw', variant: 'primary', when: (d) => ['Mới', 'Chênh lệch'].includes(d.status),
      roles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'SupplyCore Manager', 'System Manager'] },  // UX-R2-G4-04
    { method: 'apply_decision', label: 'Xử lý chênh lệch', icon: 'edit', variant: 'secondary', when: (d) => d.status === 'Chênh lệch',
      roles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'SupplyCore Manager', 'System Manager'],
      args: [{ key: 'decision', label: 'Cách xử lý', type: 'select', options: () => (_isKTT() ? ['Yêu cầu NCC điều chỉnh', 'Ghi nhận có duyệt KTT'] : ['Yêu cầu NCC điều chỉnh']), required: true,
               hint: 'Ghi nhận có duyệt KTT: chỉ Kế toán trưởng' },  // UX-R6-R6-G3-09
             { key: 'note', label: 'Ghi chú (bắt buộc)', type: 'textarea', required: true }] },
    // UX-RT-G4 D10-09: từ chối hóa đơn điện tử (sai / giả / không thuộc bệnh viện) — API reject có sẵn
    { apiMethod: 'supplycore.utils.einvoice.reject', apiNameArg: 'name', label: 'Từ chối hóa đơn', icon: 'x-circle', variant: 'danger',
      roles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'SupplyCore Manager', 'System Manager'],
      // UX-R10-G3-07: đã tạo hóa đơn mua → không từ chối từ đây (xử lý trên hóa đơn mua)
      when: (d) => ['Mới', 'Chênh lệch', 'Đã khớp'].includes(d.status) && !d.__islocal,  // UX-R2-G4-04
      args: [{ key: 'reason', label: 'Lý do từ chối', type: 'textarea', required: true }] },
  ],
  // === F29: bù tủ trực ===
  'SC Cabinet Replenishment': [
    { method: 'refresh_lines', label: 'Tính lại theo tồn tủ', icon: 'refresh-ccw', variant: 'secondary', when: (d) => d.docstatus === 0 && !d.__islocal },
  ],
  // === F26: đợt kiểm kê ===
  'SC Stock Count Campaign': [
    { method: 'start', label: 'Mở đợt — chốt sổ, sinh phiếu đếm', icon: 'play', variant: 'primary', when: (d) => d.docstatus === 0 && d.status === 'Lập kế hoạch',
      note: 'Mở đợt sẽ chốt số tồn sổ và sinh phiếu đếm cho các kho trong phạm vi (có thể khóa giao dịch kho). Tiếp tục?' },  // UX-V36-13
    { method: 'close_counting', label: 'Chốt đếm', icon: 'lock', variant: 'primary', when: (d) => d.docstatus === 0 && ['Đang đếm', 'Đếm lại'].includes(d.status) },
    // UX-V36-02: ghi nguyên nhân cho các dòng chênh chưa có ngay trong hộp ký
    { method: 'sign_minutes', label: 'Hội đồng ký biên bản', icon: 'edit', variant: 'primary', when: (d) => d.docstatus === 0 && d.status === 'Chờ ký biên bản',
      note: 'Dòng chênh lệch phải có nguyên nhân. Chọn nguyên nhân bên dưới để ghi cho các dòng chênh chưa ghi (dòng đã ghi giữ nguyên).',
      args: [{ key: 'reason', label: 'Nguyên nhân chênh lệch', type: 'select', options: ['Hư hỏng', 'Thất thoát', 'Sai ghi chép', 'Nhầm lô', 'Hết hạn / loại bỏ', 'Chưa rõ'] }] },  // UX-R2-G2-06: cùng danh sách phiếu điều chỉnh
    { method: 'cancel_campaign', label: 'Hủy đợt', icon: 'x', variant: 'danger', when: (d) => d.docstatus === 0 && !['Hoàn tất', 'Đã hủy'].includes(d.status),
      // UX-V56-11: nói trước điều sẽ xảy ra
      note: 'Đợt chuyển "Đã hủy", mọi phiếu đếm của đợt chuyển "Đã hủy" và không nhập số đếm được nữa; kho được mở khóa giao dịch (nếu đợt có khóa). Không sửa lại được — muốn kiểm kê lại thì lập đợt mới.',
      args: [{ key: 'reason', label: 'Lý do', type: 'text', required: true }] },
  ],
  // === F25: nhiệt độ, độ ẩm ===
  'SC Monitoring Point': [
    { route: (d) => `/env-monitoring?point=${encodeURIComponent(d.name)}`, label: 'Ghi lần đo / biểu đồ', icon: 'thermometer', variant: 'primary' },
  ],
  'SC Environment Incident': [
    { method: 'refresh_affected', label: 'Cập nhật hàng bị ảnh hưởng', icon: 'rotate-cw', variant: 'secondary', when: (d) => d.docstatus === 0 },
  ],
  // === F18: dự trù khoa — Trưởng khoa duyệt gửi, phòng VT điều chỉnh; đợt dự trù — mở đợt, tổng hợp, tạo kế hoạch ===
  'SC Department Forecast': [
    { method: 'refresh_reference', label: 'Cập nhật số liệu tham chiếu', icon: 'rotate-cw', variant: 'secondary', when: (d) => d.docstatus === 0 && d.status === 'Nháp' },
    { method: 'head_approve', label: 'Trưởng khoa duyệt và gửi phòng VT', icon: 'check', variant: 'primary', when: (d) => d.docstatus === 0 && d.status === 'Nháp' && d.sc_can_head_approve !== 0 },  // UX-V73-04
    { method: 'autofill', label: 'Lấy số theo sử dụng kỳ trước (thay khoa)', icon: 'file-text', variant: 'secondary', roles: ['SupplyCore Manager', 'SupplyCore Purchaser', 'Purchase Officer', 'System Manager'], when: (d) => d.docstatus === 0 && d.status === 'Nháp' },
    { method: 'mark_adjusted', label: 'Phòng VT điều chỉnh xong', icon: 'check', variant: 'primary', roles: ['SupplyCore Manager', 'SupplyCore Purchaser', 'Purchase Officer', 'System Manager'], when: (d) => d.docstatus === 0 && ['Đã gửi phòng VT', 'Đã điều chỉnh'].includes(d.status) },
    { method: 'approve_supplement', label: 'Duyệt dự trù bổ sung', icon: 'check', variant: 'primary', when: (d) => d.docstatus === 0 && d.period_type === 'Bổ sung' && ['Đã gửi phòng VT', 'Đã điều chỉnh'].includes(d.status) },
    { route: () => '/doc/SC Item Request/new', label: 'Đề nghị vật tư ngoài danh mục', icon: 'tag', variant: 'secondary', when: (d) => d.docstatus === 0,
      roles: ['SupplyCore Ward Staff', 'SupplyCore Purchaser', 'SupplyCore Manager', 'SupplyCore Storekeeper', 'Pharmacy Officer', 'BHYT Officer', 'SupplyCore Item Master', 'SupplyCore Council Member', 'Purchase Officer', 'System Manager'] },  // UX-V78-10: vai chỉ xem không thấy nút
  ],
  // UX-R2-G2-03: Kế hoạch mua sắm — nạp vật tư tự động và tạo yêu cầu vật tư trên giao diện
  'Procurement Plan': [
    { method: 'auto_load_items', label: 'Nạp vật tư theo tiêu hao', icon: 'bar-chart', variant: 'secondary',
      roles: ['SupplyCore Manager', 'SupplyCore Purchaser', 'Purchase Officer', 'SupplyCore Storekeeper', 'System Manager'],
      when: (d) => d.docstatus === 0 && !d.__islocal && (!d.approval_status || ['Nháp', 'Từ chối'].includes(d.approval_status)) },
    { method: 'auto_load_reorder_items', label: 'Nạp theo mức tái đặt hàng', icon: 'rotate-cw', variant: 'secondary',
      successMsg: (r) => r?.message || `Đã nạp ${r?.items_loaded ?? 0} vật tư`,  // UX-R6-G1-05: nạp 0 dòng thì nêu lý do
      roles: ['SupplyCore Manager', 'SupplyCore Purchaser', 'Purchase Officer', 'SupplyCore Storekeeper', 'System Manager'],
      when: (d) => d.docstatus === 0 && !d.__islocal && (!d.approval_status || ['Nháp', 'Từ chối'].includes(d.approval_status)) },
    { method: 'make_material_request', label: 'Tạo yêu cầu vật tư', icon: 'file-text', variant: 'primary',
      roles: ['SupplyCore Manager', 'SupplyCore Purchaser', 'Purchase Officer', 'SupplyCore Storekeeper', 'System Manager'],
      when: (d) => d.docstatus === 1 && !d.material_request,
      navigateOnSuccess: { type: 'doc', dt: 'SC Material Request', from: 'result' } },
  ],
  'SC Forecast Consolidation': [
    { method: 'open_round', label: 'Mở đợt — tạo phiếu nháp cho các khoa', icon: 'file-text', variant: 'primary', when: (d) => d.docstatus === 0 && !(d.forecasts || []).length },
    { method: 'consolidate', label: 'Tổng hợp', icon: 'bar-chart', variant: 'primary', when: (d) => d.docstatus === 0 },
    { route: (d) => `/forecast-matrix?c=${encodeURIComponent(d.name)}`, label: 'Bảng vật tư × khoa', icon: 'bar-chart', variant: 'secondary' },
    // HDND-XS-05/06: chỉ vai lập được Kế hoạch mua sắm (DocPerm); hỏi kho nhận — mặc định kho mua hàng của đợt, không tự chọn kho đầu tiên
    { method: 'make_procurement_plan', label: 'Tạo Kế hoạch mua sắm', icon: 'file-text', variant: 'primary', when: (d) => d.docstatus === 1 && !d.procurement_plan,
      roles: ['SupplyCore Manager', 'SupplyCore Storekeeper', 'Warehouse Officer', 'System Manager'],
      args: [{ key: 'warehouse', label: 'Kho nhận hàng của kế hoạch (kho mua hàng)', type: 'link', linkTo: 'SC Warehouse', required: true,
               default: (d) => d.warehouse || '' }],
      navigateOnSuccess: { type: 'doc', dt: 'Procurement Plan', from: 'result' } },
  ],
  // === F14: gói thầu — gợi ý giá, cập nhật tiến độ, hủy thầu (cả gói / từng phần) ===
  'SC Tender Package': [
    { method: 'suggest_prices', label: 'Lấy giá từ báo giá / kết quả kỳ trước', icon: 'tag', variant: 'secondary',
      when: (d) => d.status === 'Dự kiến' },
    { method: 'advance', label: 'Đã phát hành hồ sơ', icon: 'check', variant: 'primary', roles: ['SupplyCore Tender Officer', 'SupplyCore Manager', 'System Manager'],
      when: (d) => d.status === 'Đã phê duyệt KHLCNT' || (d.selection_method === 'Mua sắm tập trung' && d.status === 'Dự kiến'),
      args: [{ key: 'status', label: 'Trạng thái', type: 'select', options: ['Đã phát hành hồ sơ'], default: 'Đã phát hành hồ sơ', required: true },
             { key: 'egp_ref', label: 'Số TBMT trên mạng đấu thầu', type: 'text' }] },
    { method: 'advance', label: 'Đang đánh giá', icon: 'check', variant: 'primary', roles: ['SupplyCore Tender Officer', 'SupplyCore Manager', 'System Manager'], when: (d) => d.status === 'Đã phát hành hồ sơ',
      args: [{ key: 'status', label: 'Trạng thái', type: 'select', options: ['Đang đánh giá'], default: 'Đang đánh giá', required: true }] },
    { apiMethod: 'supplycore.utils.award.make_from_package', apiNameArg: 'package', label: 'Nhập kết quả trúng thầu', icon: 'check',
      roles: ['SupplyCore Tender Officer', 'SupplyCore Manager', 'System Manager'],  // UX-V54-07
      variant: 'primary', when: (d) => d.status === 'Đang đánh giá' || (d.selection_method === 'Mua sắm tập trung' && !['Hủy thầu', 'Có kết quả'].includes(d.status)),
      navigateOnSuccess: { type: 'doc', dt: 'SC Award Decision', from: 'result' } },
    { method: 'cancel_tender', label: 'Hủy thầu', icon: 'alert-triangle', variant: 'secondary',
      roles: ['SupplyCore Tender Officer', 'SupplyCore Manager', 'System Manager'],  // UX-V54-07
      when: (d) => !['Hủy thầu', 'Có kết quả'].includes(d.status),
      args: [{ key: 'reason', label: 'Lý do', type: 'text', required: true },
             { key: 'lots', label: 'Chỉ hủy các phần (số phần, cách nhau dấu phẩy; trống = cả gói)', type: 'text' }] },
  ],
  // === F15: kết quả trúng thầu → hợp đồng ===
  'SC Award Decision': [
    { method: 'make_item_requests', label: 'Tạo đề nghị mã cho dòng chưa có mã', icon: 'tag', variant: 'secondary',
      when: (d) => (d.awards || []).some(r => !r.no_result && !r.item && !r.item_request) },
    { method: 'make_contracts', label: 'Tạo hợp đồng', icon: 'file-text', variant: 'primary', openCreated: 'Framework Contract',  // UX-V54-08
      when: (d) => d.docstatus === 1 && (d.awards || []).some(r => !r.no_result && !r.framework_contract) },
    { label: 'Xuất file công khai kết quả', icon: 'download', variant: 'secondary', when: (d) => d.docstatus === 1,
      download: (d) => `/api/method/supplycore.utils.award.export_publication?decision=${encodeURIComponent(d.name)}` },
    { method: 'retender', label: 'Lập lại phần không có kết quả', icon: 'rotate-cw', variant: 'secondary',
      when: (d) => d.docstatus === 1 && !!d.tender_package && (d.awards || []).some(r => r.no_result) },
  ],
  'SC Tender Plan': [
    { label: 'Xuất Excel phần lô', icon: 'download', variant: 'secondary',
      download: (d) => `/api/method/supplycore.utils.tender.export_lots?plan=${encodeURIComponent(d.name)}` },
    // UX-V21-05: kế hoạch đang trình / đã duyệt một bậc thì không thêm gói (server cũng chặn)
    { method: 'add_package', label: 'Thêm gói thầu', icon: 'file-text', variant: 'secondary',
      when: (d) => d.docstatus === 0 && !['Chờ duyệt', 'Đã duyệt'].includes(d.approval_status),
      args: [{ key: 'package_name', label: 'Tên gói', type: 'text', required: true }],
      // UX-Q01: tạo gói nháp rồi mở ngay để nhập phần lô
      navigateOnSuccess: { type: 'doc', dt: 'SC Tender Package', from: 'result' } },
    { method: 'set_decision', label: 'Nhập quyết định phê duyệt', icon: 'check', variant: 'primary', when: (d) => d.docstatus === 1,
      args: [{ key: 'decision_no', label: 'Số quyết định', type: 'text', required: true },
             { key: 'decision_date', label: 'Ngày quyết định', type: 'date', required: true },
             { key: 'decision_file', label: 'Bản scan quyết định', type: 'attach' }] },  // UX-V43-04
  ],
  // === F09: đề nghị mã — gửi chuẩn hóa → chuyên viên chuẩn hóa → hội đồng quyết định ===
  'SC Item Request': [
    // UX-V65-12: chỉ người lập gửi phiếu của mình (máy chủ cũng chặn)
    { method: 'send', label: 'Gửi chuẩn hóa', icon: 'check', variant: 'primary',
      when: (d, me) => d.docstatus === 0 && ['Nháp', 'Yêu cầu bổ sung'].includes(d.status) && d.name && !d.__islocal
        && (me === d.owner || me === 'Administrator') },
    { method: 'standardize', label: 'Chuẩn hóa xong, trình hội đồng', icon: 'check', variant: 'primary',
      roles: ['SupplyCore Item Master', 'SupplyCore Manager', 'System Manager'],  // UX-V61-01: chỉ chuyên viên danh mục / Trưởng phòng
      when: (d) => d.docstatus === 0 && d.status === 'Chờ chuẩn hóa',
      args: [{ key: 'note', label: 'Ghi chú chuẩn hóa (bắt buộc nếu trùng ≥ 0,95)', type: 'text' }] },
    { method: 'standardize', label: 'Dùng mã hiện có', icon: 'tag', variant: 'secondary',
      roles: ['SupplyCore Item Master', 'SupplyCore Manager', 'System Manager'],  // UX-V61-01: chỉ chuyên viên danh mục / Trưởng phòng
      when: (d) => d.docstatus === 0 && d.status === 'Chờ chuẩn hóa' && (d.duplicate_check || []).length,
      // UX-V12-04: chọn từ các mã đã khớp, điền sẵn mã giống nhất
      args: [{ key: 'use_existing', label: 'Mã hiện có', type: 'select', required: true,
               options: (d) => (d.duplicate_check || []).map(r => ({ value: r.item, label: `${r.item} — ${r.item_name} (${Math.round((r.score || 0) * 100)}%)` })),
               default: (d) => (d.duplicate_check || [])[0]?.item },
             { key: 'note', label: 'Ghi chú', type: 'text' }] },
    // UX-V62-02: chỉ hội đồng / Trưởng phòng VT (máy chủ cũng chặn)
    { method: 'decide', label: 'Quyết định', icon: 'check', variant: 'primary',
      roles: ['SupplyCore Council Member', 'SupplyCore Manager', 'System Manager'],
      when: (d, me) => d.docstatus === 0 && me !== d.owner && (d.status === 'Chờ hội đồng' || (d.is_urgent && d.status === 'Chờ chuẩn hóa')),
      args: [{ key: 'decision', label: 'Quyết định', type: 'select', options: ['Đồng ý', 'Không đồng ý', 'Bổ sung'], required: true },
             { key: 'note', label: 'Ý kiến', type: 'text' }] },
    // UX-V62-07: chỉ thành viên hội đồng; có hộp xác nhận
    { method: 'ratify', label: 'Hội đồng phê chuẩn', icon: 'shield', variant: 'secondary',
      roles: ['SupplyCore Council Member', 'System Manager'],
      note: 'Phê chuẩn mã đã được Trưởng phòng VT duyệt tạm (khẩn cấp). Sau khi phê chuẩn, phiếu được ghi nhận là đã qua hội đồng.',
      when: (d) => d.docstatus === 1 && d.is_urgent && d.provisional_by && !d.ratified_on },
  ],
  // === F28: quản lý kho xử lý phần thiếu khi chuyển kho ===
  'SC Transfer Receipt': [
    // UX-V33-05: chỉ Trưởng phòng VT / quản trị xử lý chênh lệch (máy chủ cũng chặn)
    { method: 'resolve_shortage', label: 'Xử lý phần thiếu', icon: 'alert-triangle', variant: 'secondary',
      roles: ['SupplyCore Manager', 'System Manager'],
      when: (d) => d.docstatus === 1 && !d.shortage_action && (d.items || []).some(i => i.qty_short > 0),
      args: [{ key: 'action', label: 'Cách xử lý', type: 'select', options: ['Trả về kho xuất', 'Ghi giảm'], required: true }] },
    // UX-V88-01: hàng hỏng nằm ở Biệt trữ của kho nhận
    { method: 'resolve_damaged', label: 'Xử lý hàng hỏng', icon: 'package-x', variant: 'secondary',
      roles: ['SupplyCore Manager', 'System Manager'],
      when: (d) => d.docstatus === 1 && !d.damaged_action && (d.items || []).some(i => i.qty_damaged > 0),
      note: 'Hàng hỏng đang ở kho Biệt trữ của kho nhận. Trả về kho xuất: chuyển sang kho Biệt trữ của kho xuất (để trả NCC / hủy ở đó). Ghi giảm: xuất hủy luôn.',
      args: [{ key: 'action', label: 'Cách xử lý', type: 'select', options: ['Trả về kho xuất', 'Ghi giảm'], required: true }] },
  ],
  // === F27: kế toán trưởng mở lại / khóa lại kỳ ===
  'SC Period Closing': [
    { method: 'reopen', label: 'Mở lại kỳ', icon: 'rotate-cw', variant: 'secondary',
      roles: ['SupplyCore Chief Accountant', 'System Manager'],  // UX-RT-G4-04
      when: (d) => d.docstatus === 1 && d.status === 'Đã khóa',
      args: [{ key: 'reason', label: 'Lý do mở lại', type: 'textarea', required: true }] },
    { method: 'relock', label: 'Khóa lại kỳ', icon: 'shield', variant: 'primary', roles: ['SupplyCore Chief Accountant', 'System Manager'],
      when: (d) => d.docstatus === 1 && d.status === 'Mở lại' },
  ],
  // === F24: cán bộ an toàn hóa chất xác nhận trước khi hủy hóa chất ===
  'SC Disposal Request': [
    { method: 'confirm_chemical_safety', label: 'ATHC xác nhận', icon: 'shield', variant: 'primary',
      roles: ['SupplyCore Chemical Safety'],  // UX-W04: chỉ hiện cho cán bộ an toàn hóa chất
      when: (d) => d.docstatus === 0 && d.has_chemical && !d.chem_safety_confirmed_by },
  ],
  // === F21: biên bản kiểm nhập — gửi hội đồng, thành viên xác nhận (Chủ tịch xác nhận cuối = ký), duyệt có điều kiện ===
  'SC Council': [
    // UX-S01 (F05-BR05): thay thành viên bằng quyết định thay thế chép từ hội đồng này
    { method: 'make_replacement', label: 'Lập quyết định thay thế', icon: 'rotate-cw', variant: 'secondary',
      when: (d) => d.docstatus === 1 && d.status !== 'Thay thế' && d.status !== 'Hết hiệu lực',
      note: 'Tạo hội đồng mới (nháp) chép loại, phạm vi kho và thành viên của hội đồng này. Sửa thành viên, nhập số, ngày và tệp quyết định mới rồi trình duyệt; duyệt xong hội đồng này tự chuyển "Thay thế".',
      navigateOnSuccess: { type: 'doc', dt: 'SC Council', from: 'result' } },
  ],
  'SC Receiving Inspection Record': [
    { method: 'send_for_confirmation', label: 'Gửi hội đồng xác nhận', icon: 'check', variant: 'primary',
      when: (d) => d.docstatus === 0 && d.status === 'Nháp',
      note: (d) => recordClashNote(d) || 'Gửi xong biên bản khóa sửa; muốn sửa thì bấm Rút lại để sửa (các xác nhận đã có mất hiệu lực).' },  // UX-V98-01
    // UX-V28-04: đã gửi hội đồng thì khóa; người lập rút lại để sửa (xác nhận cũ mất hiệu lực)
    { method: 'withdraw', label: 'Rút lại để sửa', icon: 'rotate-cw', variant: 'secondary',
      when: (d, me) => d.docstatus === 0 && d.status === 'Chờ xác nhận hội đồng' && (me === d.owner || me === 'Administrator'),
      note: 'Biên bản về Nháp; các xác nhận của thành viên không còn hiệu lực, phải gửi hội đồng lại sau khi sửa.' },
    // UX-T01: Chủ tịch xác nhận sau cùng (= ký) — nút của Chủ tịch chỉ hiện khi mọi thành viên khác đã xác nhận
    { method: 'confirm', label: 'Xác nhận biên bản', icon: 'check', variant: 'primary',
      when: (d, me) => d.docstatus === 0 && d.status === 'Chờ xác nhận hội đồng'
        && (d.members || []).some(m => m.member === me && !m.confirmed && m.role_in_council !== 'Chủ tịch'),
      note: (d) => recordClashNote(d) || 'Xem kết quả từng dòng (▸ mở chi tiết) trước khi xác nhận.',  // UX-V98-01
      args: [
        { key: 'dissent', label: 'Ý kiến', type: 'select', options: ['Đồng ý', 'Bảo lưu ý kiến'], default: 'Đồng ý' },
        { key: 'opinion', label: 'Nội dung ý kiến (bắt buộc khi bảo lưu)', type: 'textarea' },
      ] },
    { method: 'confirm', label: 'Xác nhận và ký biên bản (Chủ tịch)', icon: 'check', variant: 'primary',
      when: (d, me) => d.docstatus === 0 && d.status === 'Chờ xác nhận hội đồng'
        && (d.members || []).some(m => m.member === me && !m.confirmed && m.role_in_council === 'Chủ tịch')
        && (d.members || []).filter(m => m.confirmed).length + 1 >= (d.min_members_required || 3),
      // UX-S04: ký = ghi sổ — báo trước hệ quả
      note: (d) => {
        const n = (x) => Number(x).toLocaleString('vi-VN')
        // UX-R2-G1-02: không cộng lẫn các ĐVT khác nhau — cộng theo từng ĐVT ("300 Đôi, 400 Chai")
        const byUom = (f) => {
          const m = {}
          for (const i of (d.items || [])) { const q = Number(i[f] || 0); if (q) m[i.uom || 'đơn vị'] = (m[i.uom || 'đơn vị'] || 0) + q }
          return Object.entries(m).map(([u, q]) => `${n(q)} ${u}`).join(', ')
        }
        const acc = byUom('qty_accepted') || '0'
        const rej = byUom('qty_rejected')
        const cond = (d.items || []).filter(i => i.result === 'Đạt có điều kiện').length
        const dis = (d.members || []).filter(m => m.dissent).map(m => m.full_name || m.member)
        const clash = recordClashNote(d)
        return `Ký xong biên bản được ghi sổ ngay, không sửa được nữa:\n• ${acc} đạt chuyển vào kho khả dụng`
          + (cond ? ` (trong đó ${cond} dòng chấp nhận có điều kiện)` : '')  // UX-V98-03
          + (rej ? `\n• ${rej} không đạt chuyển vào kho biệt trữ và sinh nháp phiếu trả NCC` : '')
          + (dis.length ? `\n• Thành viên bảo lưu ý kiến: ${dis.join(', ')}` : '')  // UX-V98-02
          + (clash ? `\n${clash}` : '')
      },
      args: [
        { key: 'dissent', label: 'Ý kiến', type: 'select', options: ['Đồng ý', 'Bảo lưu ý kiến'], default: 'Đồng ý' },
        { key: 'opinion', label: 'Nội dung ý kiến (bắt buộc khi bảo lưu)', type: 'textarea' },
      ] },
    // UX-S01: hội đồng của biên bản đã bị thay thế → chuyển sang hội đồng mới (giữ xác nhận của người còn trong hội đồng)
    { method: 'switch_to_current_council', label: 'Chuyển sang hội đồng mới', icon: 'rotate-cw', variant: 'primary',
      when: (d) => d.docstatus === 0 && !!d.council_replaced_by,
      note: (d) => `Hội đồng ${d.council} đã được thay bằng ${d.council_replaced_by}. Biên bản sẽ chuyển sang hội đồng mới và nạp lại danh sách thành viên; ai vẫn còn trong hội đồng mới giữ nguyên xác nhận.` },
    { method: 'approve_conditional', label: 'Duyệt chấp nhận có điều kiện', icon: 'shield', variant: 'secondary',
      roles: ['SupplyCore Manager', 'System Manager'],  // UX-V95-03
      when: (d) => d.docstatus === 0 && (d.items || []).some(i => i.result === 'Đạt có điều kiện' && !i.conditional_approved_by) },
  ],
  // === F11: kế toán xác nhận tài khoản ngân hàng NCC sau khi đổi ===
  'SC Supplier': [
    // UX-V65-14: thao tác liên quan tiền — hộp xác nhận nêu lại số tài khoản
    { method: 'confirm_bank_account', label: 'Xác nhận tài khoản ngân hàng', icon: 'check', variant: 'primary',
      roles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager'],  // UX-V66-06
      note: (d) => `Xác nhận đã đối chiếu tài khoản nhận tiền của NCC với chứng từ gốc (giấy đề nghị, hợp đồng):\n\nNgân hàng: ${d.bank_name || '—'}\nSố tài khoản: ${d.bank_account_no}\nChủ tài khoản: ${d.bank_account_holder || '—'}\n\nSau khi xác nhận, phiếu chi sẽ chuyển tiền vào tài khoản này.`,
      when: (d) => !!d.bank_account_no && !d.bank_verified && !d.sc_bank_self_edited },  // UX-R7-G3-03: người vừa sửa STK không thấy nút
    // F12: hồ sơ thẩm định, tạm ngừng / mở lại / ngừng NCC (có lý do — BR03)
    { apiMethod: 'supplycore.utils.supplier_onboarding.start_onboarding', apiNameArg: 'supplier', label: 'Lập hồ sơ thẩm định',
      icon: 'shield', variant: 'primary', when: (d) => ['Đề nghị', 'Ngừng'].includes(d.sc_supplier_status) },
    // UX-V63-01: đang thẩm định — mở hồ sơ đang mở (hoặc lập mới nếu hồ sơ cũ đã hủy / xóa)
    { apiMethod: 'supplycore.utils.supplier_onboarding.start_onboarding', apiNameArg: 'supplier', label: 'Mở hồ sơ thẩm định',
      icon: 'shield', variant: 'secondary', when: (d) => d.sc_supplier_status === 'Đang thẩm định' },
    { apiMethod: 'supplycore.utils.supplier_onboarding.suspend', apiNameArg: 'supplier', label: 'Tạm ngừng NCC', icon: 'alert-triangle',
      variant: 'secondary', when: (d) => d.sc_supplier_status === 'Đã duyệt',
      args: [{ key: 'reason', label: 'Lý do', type: 'text', required: true }] },
    { apiMethod: 'supplycore.utils.supplier_onboarding.reopen', apiNameArg: 'supplier', label: 'Mở lại NCC', icon: 'check',
      variant: 'secondary', when: (d) => d.sc_supplier_status === 'Tạm ngừng', args: [{ key: 'reason', label: 'Lý do mở lại', type: 'text', required: true }] },
    { apiMethod: 'supplycore.utils.supplier_onboarding.stop', apiNameArg: 'supplier', label: 'Ngừng NCC', icon: 'alert-triangle',
      variant: 'secondary', when: (d) => ['Đã duyệt', 'Tạm ngừng'].includes(d.sc_supplier_status),
      args: [{ key: 'reason', label: 'Lý do', type: 'text', required: true }] },
  ],
  // === M1 Framework Contract — UC-01..04 ===
  'Framework Contract': [
    // UX-RT-G3-03 (D6-02): Giám đốc cho phép / bỏ cho phép hợp đồng với NCC danh sách đen (vai Giám đốc chỉ đọc hợp đồng)
    { apiMethod: 'supplycore.utils.supplier_onboarding.set_blacklist_override', apiNameArg: 'contract',
      label: 'Cho phép NCC danh sách đen', icon: 'shield', variant: 'secondary',
      roles: ['SupplyCore Executive', 'System Manager'],
      when: (d) => d.docstatus < 2 && !d.executive_override_blacklist && !!d.sc_supplier_blacklisted,  // UX-R3-G1-09 / UX-R4-G3-05: cả HĐ đang hiệu lực
      args: [{ key: 'value', label: 'Giá trị', type: 'select', options: [{ value: '1', label: 'Cho phép' }], default: '1' },
             { key: 'reason', label: 'Lý do cho phép', type: 'textarea', required: true }] },
    { apiMethod: 'supplycore.utils.supplier_onboarding.set_blacklist_override', apiNameArg: 'contract',
      label: 'Bỏ cho phép NCC danh sách đen', icon: 'x', variant: 'secondary',
      roles: ['SupplyCore Executive', 'System Manager'],
      when: (d) => d.docstatus < 2 && !!d.executive_override_blacklist,  // UX-R4-G3-05
      args: [{ key: 'value', label: 'Giá trị', type: 'select', options: [{ value: '0', label: 'Bỏ cho phép' }], default: '0' },
             { key: 'reason', label: 'Lý do', type: 'textarea' }] },
    { method: 'make_material_request', label: 'Tạo Yêu cầu vật tư', icon: 'file-text', variant: 'primary',
      roles: ['SupplyCore Manager', 'SupplyCore Storekeeper', 'SupplyCore Ward Staff', 'System Manager'],  // UX-V44-03
      when: (d) => d.docstatus === 1 && d.status === 'Active',
      navigateOnSuccess: { type: 'doc', dt: 'SC Material Request', from: 'material_request' } },
    // F16: mọi thay đổi hợp đồng đã ký (gia hạn, đổi giá, số lượng, mua thêm, thay hàng, thanh lý) qua phụ lục có duyệt
    { apiMethod: 'supplycore.utils.contract_amendment.make_amendment', apiNameArg: 'framework_contract', label: 'Lập phụ lục',
      icon: 'file-text', variant: 'secondary', when: (d) => d.docstatus === 1 && !['Liquidated', 'Terminated'].includes(d.status),
      // UX-R12-G1-05: chỉ vai được tạo Phụ lục hợp đồng (DocPerm create) thấy nút
      roles: ['SupplyCore Purchaser', 'Purchase Officer', 'SupplyCore Tender Officer', 'SupplyCore Manager', 'SupplyCore Executive', 'System Manager'],
      navigateOnSuccess: { type: 'doc', dt: 'SC Contract Amendment', from: 'result' },
      args: [
        { key: 'amendment_type', label: 'Loại phụ lục', type: 'select', required: true,
          options: ['Gia hạn', 'Đổi giá', 'Đổi số lượng', 'Tùy chọn mua thêm', 'Thay hàng', 'Thêm cỡ', 'Đổi thuế suất', 'Thêm mặt hàng', 'Thanh lý', 'Khác'] },  // FC-OPT-ADD
        { key: 'amendment_no', label: 'Số phụ lục', type: 'text', required: true },
        { key: 'reason', label: 'Lý do', type: 'textarea', required: true },
      ]},
    ...FC_SIZE_ACTIONS,  // F39
  ],
  'SC Contract Amendment': [
    { method: 'load_lines', label: 'Lấy dòng hợp đồng', icon: 'file-text', variant: 'secondary',
      when: (d) => d.docstatus === 0 && ['Đổi giá', 'Đổi số lượng', 'Tùy chọn mua thêm', 'Thay hàng', 'Đổi thuế suất'].includes(d.amendment_type) },
  ],

  // === M2 Purchase Order — UC-08 (workflow đơn giản hoá) ===
  'SC Purchase Order': [
    // U-11: mở form phiếu nhập chưa lưu (bấm nhầm không để lại phiếu nháp)
    { route: (d) => `/doc/SC Purchase Receipt/new?from_po=${encodeURIComponent(d.name)}`, label: 'Tạo phiếu nhập', icon: 'package', variant: 'primary',
      roles: ['SupplyCore Storekeeper', 'Warehouse Officer', 'SupplyCore Manager', 'System Manager'],  // UX-V39-10
      when: (d) => d.docstatus === 1 && d.status !== 'Received' && d.status !== 'Cancelled' },
    // F19: gửi lại (token mới — link cũ vô hiệu), MH nhập phản hồi thay NCC, đóng phần NCC không giao
    // UX-V23-05: đơn chưa gửi lần nào thì là "Gửi", đã gửi mới là "Gửi lại"
    { method: 'resend_to_supplier', label: 'Gửi đơn cho NCC', icon: 'send', roles: ['SupplyCore Purchaser', 'SupplyCore Manager', 'System Manager'], variant: 'primary',
      when: (d) => d.docstatus === 1 && ['Approved', 'Sent to Supplier'].includes(d.status) && !d.sent_to_supplier_at },
    { method: 'resend_to_supplier', label: 'Gửi lại đơn cho NCC', icon: 'send', roles: ['SupplyCore Purchaser', 'SupplyCore Manager', 'System Manager'], variant: 'secondary',
      when: (d) => d.docstatus === 1 && ['Approved', 'Sent to Supplier'].includes(d.status) && !!d.sent_to_supplier_at },
    { method: 'record_supplier_ack', label: 'Ghi nhận NCC xác nhận đủ (thay NCC)', icon: 'check', variant: 'secondary',
      roles: ['SupplyCore Purchaser', 'SupplyCore Manager', 'System Manager'],  // UX-V39-10
      when: (d) => d.docstatus === 1 && ['Approved', 'Sent to Supplier'].includes(d.status) && (d.sc_supplier_ack || 'Chưa phản hồi') === 'Chưa phản hồi',
      args: [
        { key: 'source', label: 'Nguồn', type: 'select', options: ['Điện thoại', 'Email', 'Khác'], default: 'Điện thoại', required: true },
        { key: 'note', label: 'Ghi chú', type: 'textarea' },
      ] },
    // HDND-XS-07: NCC xác nhận một phần / khác ngày — nhập SL xác nhận từng dòng và ngày hẹn giao (thay NCC, khi không có link / email)
    { method: 'record_supplier_ack', label: 'Ghi nhận NCC xác nhận theo dòng (một phần)', icon: 'edit', variant: 'secondary',
      roles: ['SupplyCore Purchaser', 'SupplyCore Manager', 'System Manager'],
      when: (d) => d.docstatus === 1 && ['Approved', 'Sent to Supplier'].includes(d.status) && ['Chưa phản hồi', 'Xác nhận một phần'].includes(d.sc_supplier_ack || 'Chưa phản hồi'),
      note: 'Nhập SL NCC xác nhận cho từng dòng (0 = NCC không giao dòng đó). Phần không xác nhận đóng bằng "Đóng phần NCC không giao" để đặt NCC khác.',
      args: (d) => [
        ...(d.items || []).map(r => ({
          key: `q_${r.idx}`, type: 'number', required: true,
          default: r.sc_confirmed_qty != null && Number(r.sc_confirmed_qty) > 0 ? r.sc_confirmed_qty : r.qty,
          label: `Dòng ${r.idx} — ${r.item_name || r.item}: SL đặt ${Number(r.qty || 0).toLocaleString('vi-VN')} ${r.uom || ''}`,
          hint: 'SL NCC xác nhận (0 đến SL đặt)' })),
        { key: 'promised_date', label: 'Ngày NCC hẹn giao', type: 'date', default: (d) => d.schedule_date || '' },
        { key: 'source', label: 'Nguồn', type: 'select', options: ['Điện thoại', 'Email', 'Khác'], default: 'Điện thoại', required: true },
        { key: 'note', label: 'Ghi chú (nội dung NCC phản hồi)', type: 'textarea' },
      ],
      successMsg: (r) => `Đã ghi phản hồi NCC: ${r?.result || ''}` },
    { method: 'close_remaining', label: 'Đóng phần NCC không giao', icon: 'x', variant: 'danger',
      roles: ['SupplyCore Purchaser', 'SupplyCore Manager', 'System Manager'],
      when: (d) => d.docstatus === 1 && ['Xác nhận một phần', 'Từ chối'].includes(d.sc_supplier_ack),
      args: [{ key: 'reason', label: 'Lý do', type: 'text', required: true }] },
  ],

  // === M7 Yêu cầu cấp phát — UX-V20-03: duyệt xong thì thủ kho lập phiếu xuất (lô điền sẵn theo hạn dùng) ===
  'SC Dispensing Request': [
    // UX-R2-G1-01: yêu cầu theo người bệnh đã xuất kho → lập phiếu cấp cho người bệnh (chép mã lượt khám, lô, kho)
    { method: 'make_patient_dispensing', label: 'Lập phiếu cấp cho người bệnh', icon: 'user-check', variant: 'primary',
      roles: ['SupplyCore Ward Staff', 'SupplyCore Storekeeper', 'SupplyCore Manager', 'System Manager'],
      when: (d) => d.docstatus === 1 && d.status === 'Issued' && d.purpose === 'Patient-Specific',
      navigateOnSuccess: { type: 'doc', dt: 'SC Patient Dispensing', from: 'result' } },
    // UX-V67-02: vượt hạn mức cấp phát tháng của khoa — Trưởng phòng xác nhận (có lý do) rồi ghi sổ
    { method: 'acknowledge_quota', label: 'Xác nhận vượt hạn mức', icon: 'alert-triangle', variant: 'primary',
      roles: ['SupplyCore Manager', 'System Manager'],
      when: (d) => d.docstatus === 0 && !d.quota_override_acknowledged && !!d.sc_quota_over,
      note: (d) => d.sc_quota_over,
      args: [{ key: 'reason', label: 'Lý do cho vượt hạn mức', type: 'textarea', required: true }] },
    // UX-V24-02: người duyệt sửa SL duyệt (≤ SL yêu cầu), thấy tồn kho cấp ngay cạnh; xong bấm Duyệt ở khối Phê duyệt
    { method: 'set_approved_qty', label: 'Điều chỉnh SL duyệt', icon: 'edit', variant: 'secondary', selfApproval: true,
      roles: ['SupplyCore Manager', 'System Manager'],  // UX-V39-10: chỉ người duyệt
      when: (d) => d.docstatus === 0 && d.approval_status === 'Chờ duyệt',
      args: (d) => [
        ...(d.items || []).map(r => ({
          key: `q_${r.idx}`, type: 'number', default: r.approved_qty,
          label: `Dòng ${r.idx} — ${r.item_name || r.item}: SL yêu cầu ${Number(r.requested_qty || 0).toLocaleString('vi-VN')}`,
          hint: r.available_at_source != null ? `Kho cấp còn dùng được ${Number(r.available_at_source).toLocaleString('vi-VN')}${Number(r.blocked_at_source) ? ` (biệt trữ ${Number(r.blocked_at_source).toLocaleString('vi-VN')})` : ''}` : '' })),
        { key: 'reason', label: 'Lý do điều chỉnh', type: 'text', required: true },
      ] },
    { method: 'make_stock_entry', label: 'Lập / mở phiếu xuất kho', icon: 'package', variant: 'primary',
      // UX-V31-Q4: cấp nhiều lần đến khi đủ SL duyệt — "Cấp một phần" vẫn lập phiếu cho phần còn lại
      when: (d) => d.docstatus === 1 && (d.status === 'Partially Issued' || (d.status === 'Approved' && !d.stock_entry)),
      navigateOnSuccess: { type: 'doc', dt: 'SC Stock Entry', from: 'stock_entry' } },
    { route: (d) => `/doc/SC Stock Entry/${encodeURIComponent(d.stock_entry)}`, label: 'Mở phiếu xuất kho', icon: 'external-link', variant: 'secondary',
      when: (d) => d.docstatus === 1 && !!d.stock_entry },
  ],

  // === M2 Material Request — UC-07 ===
  'SC Material Request': [
    // UX-V38-04: báo trước hệ thống tự chọn NCC / hợp đồng khung; muốn chọn NCC khác dùng "Gộp nhiều yêu cầu vật tư" (UX-R13-G4-02)
    { method: 'create_purchase_orders', label: 'Tạo Đơn mua (PO)', icon: 'shopping-cart', variant: 'primary',
      roles: ['SupplyCore Purchaser', 'SupplyCore Manager', 'SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager'],  // UX-V39-01
      when: (d) => d.docstatus === 1 && d.status === 'Approved',
      note: 'Hệ thống tạo đơn mua nháp theo hợp đồng khung còn hiệu lực, giá tốt nhất cho từng vật tư (NCC và giá theo hợp đồng). Muốn tự chọn NCC / nguồn, dùng "Gộp nhiều yêu cầu vật tư thành PO". Đơn nháp tạo nhầm có thể xóa — yêu cầu vật tư sẽ về Đã duyệt.' },
    { route: () => '/po-consolidation', label: 'Gộp nhiều yêu cầu vật tư thành PO', icon: 'layers', variant: 'secondary',
      roles: ['SupplyCore Purchaser', 'SupplyCore Manager', 'SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager'],  // UX-V39-01
      when: (d) => d.docstatus === 1 && d.status === 'Approved' },
    { method: 'get_po_suggestion', label: 'Gợi ý PO', icon: 'star', variant: 'secondary',
      roles: ['SupplyCore Purchaser', 'SupplyCore Manager', 'SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager'],  // UX-V39-01
      when: (d) => d.docstatus === 1 && d.status === 'Approved' },
  ],

  // === M3 Purchase Receipt — UC-09..14 ===
  // Lô được tự sinh bởi backend ở on_submit (xem _create_batches_if_needed).
  // QC nếu qc_required=1 cũng được tự tạo (_auto_create_qi). User không cần
  // bấm tay 3 nút "Tạo Phiếu KCS / Tạo Lô / Xem Lô đã tạo".
  //
  // Sau khi QC hoàn tất (qc_status='Accepted' hoặc không cần QC) → 2 hành
  // động chính: tạo Hoá đơn mua + Xếp hàng lên kệ.
  'SC Purchase Receipt': [
    // U-08: bước tiếp theo sau khi ghi nhập kho
    // UX-V35-05: biên bản kiểm nhập / bổ sung chứng từ là việc của kho, QC, hội đồng
    { route: (d) => `/inspection-pending?pr=${encodeURIComponent(d.name)}`, label: 'Lập biên bản kiểm nhập', icon: 'clipboard-check', variant: 'primary',
      roles: ['SupplyCore Storekeeper', 'Warehouse Officer', 'QC Officer', 'SupplyCore Manager', 'SupplyCore Council Member', 'System Manager'],
      // UX-V29-02: đã có biên bản ký (qc_status Pass / Fail / Partial Pass) thì không còn bước này
      when: (d) => d.docstatus === 1 && !d.is_return && d.qc_required && !d.inspection_record && !d.sc_fully_returned  // UX-V74-05
      },  // UX-V96-01: xét theo đã có biên bản chưa (KCS Không đạt đặt qc_status Fail trước khi có biên bản)
    { route: (d) => `/doc/SC Purchase Receipt/${encodeURIComponent(d.name)}#chung-tu`, label: 'Bổ sung chứng từ', icon: 'paperclip', variant: 'secondary',
      roles: ['SupplyCore Storekeeper', 'Warehouse Officer', 'QC Officer', 'SupplyCore Manager', 'SupplyCore Council Member', 'System Manager'],
      when: (d) => d.docstatus === 1 && !d.is_return && d.sc_doc_complete !== 'Đủ' },  // UX-T05: trước đây chỉ khi trống
    // UC-24 step 1: Tạo Hoá đơn mua từ PR
    { apiMethod: 'supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice.make_invoice_from_pr',
      apiNameArg: 'pr_name',
      label: 'Tạo hóa đơn mua', icon: 'receipt', variant: 'primary',
      when: (d) => d.docstatus === 1 && d.is_return === 0 && !d.sc_invoice  // UX-V86-01
        && (!d.qc_required || ['Accepted', 'Pass', 'Partial Pass'].includes(d.qc_status)),  // UX-V38-02
      navigateOnSuccess: { type: 'doc', dt: 'SC Purchase Invoice', from: 'result' } },
    { route: (d) => `/doc/SC Purchase Invoice/${encodeURIComponent(d.sc_invoice)}`, label: 'Mở hóa đơn mua', icon: 'receipt', variant: 'secondary',
      when: (d) => d.docstatus === 1 && d.is_return === 0 && !!d.sc_invoice },  // UX-V86-01
    // UX-R3-G3-01: phiếu nhập đã có hóa đơn ghi sổ một phần → lập hóa đơn bổ sung cho phần SL chưa lập hóa đơn
    { apiMethod: 'supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice.make_invoice_from_pr',
      apiNameArg: 'pr_name',
      label: 'Lập hóa đơn bổ sung', icon: 'receipt', variant: 'primary',
      roles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager'],
      when: (d) => d.docstatus === 1 && d.is_return === 0 && !!d.sc_invoice && !d.sc_invoice_draft && Number(d.sc_unbilled_qty) > 0,
      navigateOnSuccess: { type: 'doc', dt: 'SC Purchase Invoice', from: 'result' } },
    // UX-V35-01: phiếu trả NCC lập từ phiếu nhập gốc — tự điền vật tư, lô, nơi đang tồn, đơn giá gốc
    { method: 'make_return', label: 'Lập phiếu trả NCC', icon: 'undo-2', variant: 'secondary',
      roles: ['SupplyCore Storekeeper', 'Warehouse Officer', 'SupplyCore Manager', 'System Manager'],
      when: (d) => d.docstatus === 1 && !d.is_return && !d.sc_fully_returned && !(d.qc_required && !d.inspection_record && d.sc_pending_mode),  // UX-V74-05; UX-V96-03
      note: 'Mở phiếu trả NCC nháp đang có của phiếu nhập này; chưa có thì tạo phiếu nháp (biên bản có lô không đạt còn ở kho biệt trữ → chỉ lô đó, đã trả hết → các lô còn tồn). Sửa SL trả, nhập lý do rồi ghi sổ.',
      navigateOnSuccess: { type: 'doc', dt: 'SC Purchase Receipt', from: 'return_pr' } },
    // Xếp hàng lên kệ — chỉ hiện khi QC đã xong (hoặc không cần QC)
    { route: (d) => `/putaway?warehouse=${encodeURIComponent(d.to_warehouse || '')}`,
      label: 'Xếp hàng lên kệ', icon: 'package-plus', variant: 'success',
      roles: ['SupplyCore Storekeeper', 'Warehouse Officer', 'SupplyCore Manager', 'System Manager'],  // UX-V39-10
      when: (d) => d.docstatus === 1 && d.is_return === 0
        && (!d.qc_required || ['Accepted', 'Pass', 'Partial Pass'].includes(d.qc_status)) },  // UX-V38-02
    // UX-R3-G3-04: một phiếu trả chỉ một trong hai — ẩn nút khi đã có giấy báo có / giấy báo nợ (chưa hủy)
    { method: 'make_debit_note',     label: 'Lập giấy báo nợ NCC',          icon: 'file-text', variant: 'primary',
      when: (d) => d.is_return === 1 && d.docstatus === 1 && !d.debit_note && d.sc_orig_billed
        && !(d.credit_note && d.sc_credit_note_ds !== 2) },  // UX-V96-04
    { method: 'make_credit_note',    label: 'Lập giấy báo có (NCC hoàn tiền)', icon: 'banknote', variant: 'success',  // UX-R5-G3-06
      roles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'SupplyCore Manager', 'System Manager'],  // UX-V96-05
      when: (d) => d.is_return === 1 && d.docstatus === 1 && d.sc_orig_billed
        && !(d.credit_note && d.sc_credit_note_ds !== 2) && !(d.debit_note && d.sc_debit_note_ds === 1),
      navigateOnSuccess: { type: 'doc', dt: 'SC Purchase Invoice', from: 'result' } },
    { route: (d) => `/doc/SC Purchase Invoice/${encodeURIComponent(d.credit_note)}`, label: 'Mở giấy báo có', icon: 'receipt',
      variant: 'secondary', when: (d) => d.is_return === 1 && !!d.credit_note && d.sc_credit_note_ds !== 2 },
    { route: (d) => `/doc/SC Purchase Invoice/${encodeURIComponent(d.debit_note)}`, label: 'Mở giấy báo nợ', icon: 'file-text',
      variant: 'secondary', when: (d) => d.is_return === 1 && !!d.debit_note && d.sc_debit_note_ds !== 2 },
    { method: 'send_return_notification', label: 'Gửi NCC',            icon: 'mail', variant: 'primary',
      when: (d) => d.is_return === 1 && d.docstatus === 1 && !d.notification_sent_at },
    { method: 'link_replacement',    label: 'Liên kết phiếu nhập đổi hàng',   icon: 'link', variant: 'secondary',
      when: (d) => d.is_return === 1 && d.docstatus === 1,
      args: [{ key: 'replacement_pr_name', label: 'Số phiếu nhập hàng đổi', type: 'text', required: true }] },
  ],

  // === M8 Purchase Invoice — UC-24 (3-way match indicator) ===
  'SC Purchase Invoice': [
    // UX-R2-G4-01: Kế toán trưởng gỡ giữ thanh toán cho hóa đơn đã ghi sổ (lệch / ghi nhận chênh lệch)
    { apiMethod: 'supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice.release_payment_hold', apiNameArg: 'name',
      label: 'Gỡ giữ thanh toán', icon: 'unlock', variant: 'primary', roles: ['SupplyCore Chief Accountant', 'System Manager'],
      when: (d) => d.docstatus === 1 && !!d.payment_hold,
      args: [{ key: 'note', label: 'Ghi chú (bắt buộc)', type: 'textarea', required: true }] },
    // UX-R4-G3-02: NCC chuyển trả tiền cho giấy báo có — Nợ 1121 / 1111, Có 331 (UX-V31-Q1: BA chốt D8-01)
    { apiMethod: 'supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice.record_supplier_refund', apiNameArg: 'name',
      label: 'Ghi nhận tiền NCC hoàn trả', icon: 'banknote', variant: 'primary',  // UX-R5-G3-06
      successMsg: (r) => r?.message || 'Đã ghi nhận tiền NCC hoàn trả',
      roles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager'],
      when: (d) => d.docstatus === 1 && !!d.is_credit_note && Number(d.outstanding_amount) < -0.5,
      args: [{ key: 'amount', label: 'Số tiền NCC đã trả (đồng)', type: 'number', required: true, default: (d) => Math.abs(Number(d.outstanding_amount) || 0) },
             { key: 'posting_date', label: 'Ngày nhận tiền', type: 'date', required: true, default: () => todayISO() },  // UX-R7-G3-04
             { key: 'account_code', label: 'Nhận vào', type: 'select', options: [{ value: '1121', label: 'Tiền gửi ngân hàng (1121)' }, { value: '1111', label: 'Tiền mặt (1111)' }], default: '1121', required: true },
             { key: 'bank_account', label: 'Số tài khoản / số chứng từ ngân hàng', type: 'text' },
             { key: 'note', label: 'Ghi chú', type: 'textarea' }] },
    // UC-24 step 6: nếu mismatch → field mismatch_explanation reqd; UI hiển thị
    // payment_hold; submit để post GL Dr152+Dr1331/Cr331 (via doc.submit).
    // Không cần button riêng — workflow theo docstatus chuẩn.
  ],

  // === M8 Payment Entry — UC-25 ===
  'SC Payment Entry': [
    // UC-25 step 2: Auto-load các PI outstanding của supplier để chọn references
    { apiMethod: 'supplycore.m8_accounting.doctype.sc_payment_entry.sc_payment_entry.auto_load_outstanding_invoices',
      apiNameArg: null,  // không inject doc.name
      label: 'Lấy hóa đơn chưa thanh toán của NCC', icon: 'clipboard-list', variant: 'primary',
      when: (d) => d.docstatus === 0 && d.supplier && !d.sc_payment_request,  // UX-V51-07
      args: [
        { key: 'supplier', label: 'NCC', type: 'text', required: true },
        { key: 'limit', label: 'Số hóa đơn tối đa', type: 'number', default: 50 },
      ]},
  ],

  // === M6 Transfer Request — UC-18 ===
  'SC Transfer Request': [
    { method: 'make_stock_entry', scopeWarehouse: 'from_warehouse', label: 'Xuất kho (tạo phiếu chuyển)', icon: 'truck', variant: 'primary',
      when: (d) => d.docstatus === 1 && d.status === 'Approved' && !d.stock_entry,
      navigateOnSuccess: { type: 'doc', dt: 'SC Stock Entry', from: 'result' } },
    // UX-V32-15: chỉ khi đã có phiếu xuất chuyển
    { method: 'get_transfer_slip_data', label: 'Xem phiếu chuyển', icon: 'file', variant: 'secondary',
      when: (d) => d.docstatus === 1 && !!d.stock_entry },
  ],

  // === M9 Inventory Count Sheet — UC-27 ===
  'SC Inventory Count Sheet': [
    { method: 'auto_load_items', label: 'Nạp vật tư theo phạm vi', icon: 'clipboard-list', variant: 'primary',
      when: (d) => d.docstatus === 0 && (d.status === 'Draft' || !d.status) },
    { method: 'start_counting', label: 'Bắt đầu đếm', icon: 'play', variant: 'primary',
      when: (d) => d.docstatus === 0 && d.status === 'Draft' },
    { method: 'get_count_sheet_print_data', label: 'Xem dữ liệu in phiếu',
      icon: 'printer', variant: 'secondary',
      when: (d) => d.docstatus === 0,
      args: [{ key: 'hide_system_qty', label: 'Ẩn SL hệ thống', type: 'select', options: [{ value: '1', label: 'Có — in phiếu đếm mù' }, { value: '0', label: 'Không — in kèm SL hệ thống' }], default: '1' }] },  // UX-V67-11
    { method: 'make_stock_reconciliation', label: 'Tạo phiếu điều chỉnh tồn',  // UX-V68-10 + UX-R7-G2-06: một tên thống nhất "Phiếu điều chỉnh tồn"
      icon: 'settings', variant: 'success',
      // UX-V32-11: chỉ khi có chênh lệch
      when: (d) => d.docstatus === 1 && d.status === 'Counted' && !d.stock_reconciliation && Number(d.mismatched_items || 0) > 0 && !d.campaign,  // UX-V36-03
      navigateOnSuccess: { type: 'doc', dt: 'SC Stock Reconciliation', from: 'result' } },
  ],

  // === M9 Stock Reconciliation — UC-19, UC-28 ===
  'SC Stock Reconciliation': [
    // UX-R6-G2-06 (Q5): người lập gửi phiếu cho Trưởng phòng VT (TP lập → Kế toán) — hiện ở "Chờ tôi duyệt" của người duyệt
    { method: 'request_review', label: 'Trình duyệt', icon: 'send', variant: 'primary',
      when: (d, me) => d.docstatus === 0 && !['Rejected', 'Review Requested'].includes(d.status) && d.name && !d.__islocal
        && (me === d.owner || me === 'Administrator'),
      args: [{ key: 'note', label: 'Ghi chú cho người duyệt (không bắt buộc)', type: 'textarea' }],
      note: 'Gửi xong phiếu khóa sửa; muốn sửa thì bấm "Rút lại để sửa".',  // UX-R7-G2-04
      successMsg: (r) => r?.message || 'Đã gửi duyệt' },
    // UX-R7-G2-04: đã gửi duyệt thì khóa; người lập rút lại để sửa (việc duyệt cũ đóng, trình lại thì gửi số mới)
    { method: 'withdraw_review', label: 'Rút lại để sửa', icon: 'rotate-cw', variant: 'secondary',
      when: (d, me) => d.docstatus === 0 && d.status === 'Review Requested' && (me === d.owner || me === 'Administrator'),
      successMsg: (r) => r?.message || 'Đã rút lại về nháp' },
    // UX-V68-01: chỉ người có quyền sửa tải lại; chỉ Trưởng phòng / quản trị từ chối
    { method: 'load_from_count_sheet', label: 'Tải từ phiếu kiểm', icon: 'download', variant: 'secondary',
      roles: ['SupplyCore Manager', 'System Manager', 'SupplyCore Accountant', 'SupplyCore Chief Accountant'],
      when: (d) => d.docstatus === 0 && d.count_sheet && !['Rejected', 'Review Requested'].includes(d.status) },  // UX-V69-02, UX-R7-G2-04
    { method: 'reject', label: 'Trưởng phòng VT từ chối', icon: 'x', variant: 'danger',
      roles: ['SupplyCore Manager', 'System Manager'],
      // UX-R8-G2-07: người lập không tự từ chối phiếu của mình (rút lại để sửa) — chỉ người duyệt khác người lập
      when: (d, me) => d.docstatus === 0 && d.status !== 'Rejected' && (me !== d.owner || me === 'Administrator'),
      args: [{ key: 'reason', label: 'Lý do', type: 'textarea', required: true }] },
    // UX-V17-03: biên bản đối soát in qua nút In (PF-24), nút cũ chỉ trả dữ liệu nên không mở gì
    // UX-V31-Q2: KTT xử lý hàng thiếu treo 1381 → Nợ 632 / 811 / 1388 / Có 1381
    { method: 'resolve_shortage', label: 'Xử lý hàng thiếu (TK 1381)', icon: 'check-square', variant: 'secondary',
      roles: ['SupplyCore Chief Accountant', 'System Manager'],
      when: (d) => d.docstatus === 1 && Number(d.total_difference_value) < 0 && !d.expense_account && !d.shortage_resolved_on,
      args: [{ key: 'account', label: 'Ghi Nợ tài khoản', type: 'select', options: ['811', '632', '1388'], default: '811', required: true },
             { key: 'note', label: 'Quyết định xử lý (số biên bản, lý do)', type: 'textarea', required: true }] },
  ],

  // === M10 Recall Notice — UC-30 ===
  'SC Recall Notice': [
    { method: 'populate_affected_items', label: 'Tìm vật tư, lô bị ảnh hưởng', icon: 'search', variant: 'primary',
      when: (d) => d.docstatus === 0 },
    { method: 'notify_departments',  label: 'Gửi phiếu cho khoa',  icon: 'mail', variant: 'primary',
      when: (d) => d.docstatus === 1,
      // UX-R2-G2-07: báo rõ đã gửi cho bao nhiêu khoa / người nhận
      successMsg: (r) => r?.message || (r?.letter_count ? `Đã lập phiếu thu hồi cho ${r.letter_count} khoa` : 'Không có khoa nào liên quan đến lô này') },
    { method: 'notify_clinical_staff', label: 'Báo BS điều trị',   icon: 'user', variant: 'warning',
      when: (d) => d.docstatus === 1 && !d.clinical_notified_at },
    { method: 'create_return_to_supplier', label: 'Lập phiếu trả NCC', icon: 'package', variant: 'primary',
      when: (d) => d.docstatus === 1 && !d.return_pr },
    { method: 'create_write_off',    label: 'Tạo Phiếu hủy',       icon: 'trash', variant: 'danger',
      // UX-D4-02: còn số hủy (dòng kho) chưa lập phiếu → lập tiếp (mỗi kho một phiếu)
      when: (d) => {
        if (d.docstatus !== 1) return false
        let done = {}
        try { done = JSON.parse(d.write_off_rows || '{}') } catch (e) { done = {} }
        if (d.write_off_entry && !d.write_off_rows) return false
        return (d.affected_items || []).some((r) => r.location_type === 'Warehouse'
          && (Number(r.destroyed_qty) || 0) - (Number(done[r.name]) || 0) > 1e-9)
      } },
    { method: 'audit_dispensings_in_period', label: 'Rà soát cấp phát trong kỳ', icon: 'clipboard-list', variant: 'secondary',
      when: () => true,
      args: [
        { key: 'start_date', label: 'Từ ngày', type: 'date' },
        { key: 'end_date',   label: 'Đến ngày', type: 'date' },
      ]},
    // UX-R2-G2-07: cập nhật thu hồi theo dòng dùng nút "Cập nhật" trên từng dòng (bảng Vị trí ảnh hưởng) — bỏ nút gõ tên dòng
  ],

  // === M10 Investigation Report — UC-31 ===
  'SC Investigation Report': [
    { method: 'run_audit_trail',     label: 'Rà soát nhật ký thay đổi',  icon: 'search', variant: 'primary',
      when: () => true },
    { method: 'compare_stock',       label: 'So sánh tồn kho',      icon: 'git-compare', variant: 'primary',
      when: (d) => d.docstatus === 0 },
    { method: 'detect_anomalies',    label: 'Phát hiện bất thường', icon: 'alert-triangle', variant: 'warning',
      when: (d) => d.docstatus === 0,
      args: [{ key: 'large_qty_threshold', label: 'Ngưỡng số lượng lớn', type: 'number', default: 1000 }] },
    { method: 'lock_user',           label: 'Khóa tài khoản (gian lận)', icon: 'lock', variant: 'danger',
      when: (d) => d.docstatus === 0,  // UX-R3-G2-13: đã ghi sổ thì không còn nút khóa
      args: [
        { key: 'user', label: 'Email tài khoản cần khóa', type: 'text', required: true },  // UX-R13-G4-05
        { key: 'reason', label: 'Lý do', type: 'textarea', required: true },
      ]},
    { method: 'create_system_error_adjustment', label: 'Tạo SR điều chỉnh',
      icon: 'settings', variant: 'primary',
      when: (d) => d.docstatus === 0 && d.variance_qty !== 0,
      args: [
        { key: 'actual_qty', label: 'SL thực tế', type: 'number', required: true },
        { key: 'valuation_rate', label: 'Đơn giá', type: 'number' },
      ]},
  ],

  // === M11 Alert — UC-34 ===
  'SC Alert': [
    { method: 'mark_resolved', label: 'Đánh dấu xử lý', icon: 'check', variant: 'success',
      when: (d) => !d.resolved && d.sc_can_act !== 0,  // UX-R6-R6-G4-06: máy chủ báo vai không thao tác được → ẩn
      args: [
        { key: 'action', label: 'Hành động', type: 'select',
          options: [{ value: 'Acknowledged', label: 'Đã ghi nhận' }, { value: 'Acted Upon', label: 'Đã xử lý' },
                    { value: 'Dismissed', label: 'Bỏ qua' }, { value: 'Escalated', label: 'Chuyển cấp trên' }],  // UX-V47-06
          default: 'Acted Upon', required: true },
        { key: 'remarks', label: 'Ghi chú (bắt buộc khi Bỏ qua)', type: 'textarea' },
      ]},
    { method: 'snooze_alert', label: 'Tạm ẩn', icon: 'alarm-clock', variant: 'secondary',
      when: (d) => !d.resolved && d.sc_can_act !== 0,  // UX-R6-R6-G4-06: máy chủ báo vai không thao tác được → ẩn
      args: [
        { key: 'hours',  label: 'Số giờ', type: 'number', required: true, default: 4 },
        { key: 'reason', label: 'Lý do',  type: 'textarea', required: true },  // UX-D5-09
      ]},
    { method: 'assign_alert', label: 'Phân công', icon: 'user', variant: 'secondary',
      when: (d) => !d.resolved && d.sc_can_act !== 0,  // UX-R6-R6-G4-06: máy chủ báo vai không thao tác được → ẩn
      args: [
        // UX-R13-G4-05: chọn theo họ tên (máy chủ gửi danh sách sc_assignees), không gõ email
        { key: 'user', label: 'Người được phân công', type: 'select', required: true, options: (d) => d.sc_assignees || [] },
        { key: 'note', label: 'Ghi chú',    type: 'textarea' },
      ],
      // UX-R6-R6-G4-05: giao xong mà người giao không còn quyền xem → về danh sách, không tải lại cảnh báo (tránh lỗi quyền)
      successMsg: (r) => `Đã giao cho ${r?.assigned_to_name || r?.assigned_to || 'người được chọn'}`,
      leaveTo: (r) => (r && r.can_read === 0 ? '/list/SC%20Alert' : null) },

    // === UC-34 step 4: Hành động nghiệp vụ theo loại alert ===
    // Low stock → tạo PO khẩn
    { method: 'action_create_purchase_order',
      label: 'Tạo PO khẩn', icon: 'shopping-cart', variant: 'primary',
      // UX-R5-G4-02: chỉ vai lập được đơn mua; chưa có yêu cầu vật tư thì máy chủ tự lập rồi lập đơn mua
      roles: ['SupplyCore Manager', 'SupplyCore Purchaser', 'System Manager'],
      when: (d) => !d.resolved && d.alert_type === 'low_stock' && !(d.action_taken && d.action_doctype !== 'SC Material Request'),
      navigateOnSuccess: { type: 'doc', dt: 'SC Purchase Order', from: 'po' },
      // UX-R7-G4-05: chọn kho nhận (để trống = máy chủ tự chọn kho tổng theo lịch sử nhập vật tư / nhóm vật tư)
      args: [{ key: 'warehouse', label: 'Kho nhận (để trống: hệ thống tự chọn theo lịch sử nhập)', type: 'link', linkTo: 'SC Warehouse' }] },
    // Low stock → tạo MR (chậm hơn)
    { method: 'action_create_material_request',
      label: 'Tạo Yêu cầu vật tư', icon: 'file-text', variant: 'secondary',
      roles: ['SupplyCore Manager', 'SupplyCore Storekeeper', 'System Manager'],  // UX-R5-G4-02: vai lập được yêu cầu vật tư
      when: (d) => !d.resolved && d.alert_type === 'low_stock' && !d.action_taken,
      navigateOnSuccess: { type: 'doc', dt: 'SC Material Request', from: 'mr' },
      // UX-R7-G4-05: chọn kho nhận (để trống = máy chủ tự chọn kho tổng theo lịch sử nhập vật tư / nhóm vật tư)
      args: [{ key: 'warehouse', label: 'Kho nhận (để trống: hệ thống tự chọn theo lịch sử nhập)', type: 'link', linkTo: 'SC Warehouse' }] },
    // Expiring → ưu tiên cấp phát lô gần hết hạn
    { method: 'action_priority_dispense',
      label: 'Ưu tiên cấp phát', icon: 'zap', variant: 'warning',
      // UX-R5-G4-03: loại cảnh báo thật do bộ quét sinh là expiring_batch
      roles: ['SupplyCore Manager', 'SupplyCore Storekeeper', 'Warehouse Officer', 'Pharmacy Officer', 'System Manager'],
      when: (d) => !d.resolved && d.alert_type === 'expiring_batch',
      args: [{ key: 'note', label: 'Ghi chú dispense', type: 'textarea' }] },
    // PO overdue / supplier issue → liên hệ NCC
    { method: 'action_contact_supplier',
      label: 'Liên hệ NCC', icon: 'mail', variant: 'primary',
      // UX-R5-G4-03: hiện khi chứng từ tham chiếu xác định được NCC (máy chủ tra NCC theo chứng từ)
      roles: ['SupplyCore Manager', 'SupplyCore Purchaser', 'SupplyCore Accountant', 'SupplyCore Chief Accountant', 'QC Officer', 'System Manager'],
      when: (d) => !d.resolved && ['SC Purchase Order', 'SC Purchase Receipt', 'SC Purchase Invoice', 'SC Batch',
        'Framework Contract', 'SC Supplier', 'SC Supplier Quotation'].includes(d.reference_doctype),
      args: [{ key: 'message', label: 'Nội dung email', type: 'textarea' }] },
    // Recall / batch fail → cách ly lô
    { method: 'action_quarantine_batch',
      label: 'Cách ly lô', icon: 'ban', variant: 'danger',
      when: (d) => !d.resolved &&
        d.alert_type === 'expiring_batch' && !d.action_taken &&  // UX-R5-G4-03: khớp kiểm máy chủ
        d.reference_doctype === 'SC Batch',
      roles: ['SupplyCore Manager', 'SupplyCore Storekeeper', 'Warehouse Officer', 'QC Officer', 'System Manager'],
      navigateOnSuccess: { type: 'doc', dt: 'SC Stock Entry', from: 'name' } },
    // AP outstanding → tạo phiếu thanh toán
    { method: 'action_create_payment',
      label: 'Lập phiếu chi', icon: 'credit-card', variant: 'primary',
      roles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'System Manager'],  // UX-R5-G4-03
      when: (d) => !d.resolved && d.alert_type === 'overdue_payment' && !d.action_taken &&
        d.reference_doctype === 'SC Purchase Invoice',
      navigateOnSuccess: { type: 'doc', dt: 'SC Payment Entry', from: 'pe' } },
  ],

  // === M11 Alert Rule — UC-33 ===
  'SC Alert Rule': [
    { method: 'test_alert_rule', label: 'Test gửi cảnh báo', icon: 'flask-conical', variant: 'primary',
      when: () => true },
  ],
}
