// 11 phân hệ nghiệp vụ theo bản demo Medcons — lớp điều hướng phía trên registry DocType (modules.js).
// Không thay module M0–M11 (phân quyền backend vẫn theo M0–M11 + quyền DocType);
// mỗi mục ở đây tự ẩn khi người dùng không có quyền đọc DocType / feature tương ứng.
//
// item:  { dt }                         → /list/<dt>, nhãn + icon lấy từ DT (modules.js)
//        { to, label, icon, feature }   → màn hình chức năng (feature = cờ trong api.access.menu)
// create: DocType cho nút "Tạo …" chính (mặc định item đầu; null = không có nút)
// law: true → chỉ hiện khi áp dụng Luật Đấu thầu (F01); item.bhyt: true → ẩn khi không BHYT
// legacy: module M cũ tương ứng — để /m<n> và quyền module vẫn dùng được.

import { bhytOn, procurementLawOn } from './features'

export const WORKSPACES = [
  {
    id: 'danh-muc', title: 'Danh mục', icon: 'box', legacy: ['m0'],
    desc: 'Vật tư, nhóm hàng, đơn vị tính, kho và vị trí, khoa phòng, mã BHYT.',
    items: [
      { dt: 'SC Item' }, { dt: 'SC Item Request' }, { dt: 'SC VEN Review' }, { dt: 'SC Item Group' }, { dt: 'SC UOM' },
      { dt: 'SC Warehouse' }, { dt: 'Bin Location' }, { dt: 'SC Department' }, { dt: 'SC Council' }, { dt: 'SC Storage Condition' },
      { dt: 'SC BHYT Code Config', bhyt: true }, { dt: 'SC Code Format Rule', bhyt: true },
    ],
    tools: [{ to: '/item-requests', label: 'Duyệt danh mục vật tư', icon: 'check', needDt: 'SC Item Request' }, 
      { to: '/item-review', label: 'Rà soát danh mục', icon: 'search', needDt: 'SC Item' },
      { to: '/abc-analysis', label: 'Phân tích ABC-VEN (R-13/14/15)', icon: 'bar-chart', needDt: 'SC ABC Analysis' },  // UX-V13-05
      { to: '/bhyt-catalog', label: 'Xuất danh mục BHYT', icon: 'file-text', needDt: 'SC BHYT Code Config', bhyt: true },
      // UX-V36-07: cán bộ BHYT xem Quyết toán BHYT (chỉ tab này)
      { to: '/financial-reports?tab=bhyt', label: 'Quyết toán BHYT', icon: 'bar-chart', feature: 'bhyt_settlement', bhyt: true },
      { to: '/warehouses', label: 'Cấu trúc kho', icon: 'warehouse', feature: 'warehouses' },
      { to: '/map-editor', label: 'Thiết kế bản đồ', icon: 'map', feature: 'map_editor' },
    ],
    flow: [
      'Mua hàng hoặc Thủ kho đề nghị mã mới',
      'Kiểm tra số lưu hành, mã BHYT, mã dùng chung, bảo quản',
      'Trưởng khoa Dược / Phòng Vật tư duyệt',
      'Mã có hiệu lực, dùng cho dự trù, mua sắm, cấp phát',
    ],
  },
  {
    id: 'ncc', title: 'Nhà cung cấp', icon: 'users', legacy: ['m0'],
    desc: 'Hồ sơ pháp lý, nhóm hàng được phép, đánh giá nhà cung cấp.',
    items: [{ dt: 'SC Supplier' }, { dt: 'SC Supplier Onboarding' }, { dt: 'SC Supplier Scorecard' }, { dt: 'SC Supplier Scorecard Template' }, { dt: 'SC Supplier Doc Type' }],
    tools: [{ to: '/supplier-docs', label: 'Hồ sơ NCC: xác minh, sắp hết hạn', icon: 'shield', needDt: 'SC Supplier' },
      { to: '/supplier-scorecards', label: 'Đánh giá nhà cung cấp theo kỳ', icon: 'star', needDt: 'SC Supplier Scorecard' }],
    flow: [
      'Mua hàng tạo nhà cung cấp và hồ sơ pháp lý có hạn',
      'Trưởng khoa Dược / Phòng Vật tư duyệt vào danh sách được phép',
      'Hằng ngày: sắp hết hạn thì cảnh báo, hết hạn thì tạm ngừng',
      'Cuối kỳ: chấm điểm, Giám đốc duyệt xếp hạng',
    ],
  },
  {
    id: 'dau-thau', law: true, title: 'Đấu thầu & HĐ khung', icon: 'gavel', legacy: ['m1'],
    desc: 'Kết quả trúng thầu, hợp đồng khung, phụ lục, gia hạn, thanh lý.',
    items: [{ dt: 'SC Tender Plan' }, { dt: 'SC Tender Package' }, { dt: 'SC Award Decision' }, { dt: 'Framework Contract' }, { dt: 'SC Contract Amendment' }],
    tools: [{ to: '/tender-plans', label: 'Kế hoạch lựa chọn nhà thầu', icon: 'file-text', needDt: 'SC Tender Plan' },
      { to: '/award-prices', label: 'So sánh giá trúng thầu qua các kỳ', icon: 'bar-chart', needDt: 'SC Award Decision' },
      { to: '/contract-execution', label: 'Tình hình thực hiện hợp đồng', icon: 'bar-chart', needDt: 'Framework Contract' }],
    flow: [
      'Tổng hợp dự trù năm thành nhu cầu, tách gói thầu',
      'Giám đốc duyệt kế hoạch lựa chọn nhà thầu',
      'Nhập kết quả trúng thầu theo dòng',
      'Sinh hợp đồng khung cho mỗi nhà thầu, theo dõi thực hiện',
    ],
  },
  {
    id: 'goi-hang', title: 'Dự trù & gọi hàng', icon: 'shopping-cart', legacy: ['m2'],
    desc: 'Dự trù của khoa, yêu cầu vật tư, đơn mua hàng gắn hợp đồng khung.',
    items: [{ dt: 'SC Department Forecast' }, { dt: 'SC Forecast Consolidation' }, { dt: 'Procurement Plan' },
      { dt: 'SC Medical Service' }, { dt: 'SC Consumption Norm' }, { dt: 'SC ABC Analysis' },
      { dt: 'SC Material Request' }, { dt: 'SC Purchase Order' }, { dt: 'SC Supplier Quotation' }, { dt: 'SC Quotation Comparison' }],
    tools: [{ to: '/forecast-matrix', label: 'Bảng tổng hợp dự trù', icon: 'bar-chart', needDt: 'SC Forecast Consolidation' },
      { to: '/norm-report', label: 'R-10 Tiêu hao thực so với định mức', icon: 'bar-chart', needDt: 'SC Consumption Norm' },
      { to: '/abc-analysis', label: 'R-13/14/15 Phân tích ABC-VEN', icon: 'bar-chart', needDt: 'SC ABC Analysis' },
      { to: '/po-consolidation', label: 'Gộp yêu cầu vật tư', icon: 'layers', needDt: 'SC Purchase Order', needPerm: 'create' },
      { to: '/po-consolidation?tab=late', label: 'Đơn hàng chưa giao đúng hẹn', icon: 'clock', needDt: 'SC Purchase Order' }],
    flow: [
      'Khoa lập dự trù; Trưởng khoa rồi Trưởng khoa Dược duyệt',
      'Sinh yêu cầu vật tư từ dự trù hoặc khi tồn dưới điểm đặt lại',
      'Tạo đơn mua: mỗi dòng gắn hợp đồng khung, giá khoá theo hợp đồng',
      'Duyệt theo hạn mức, gửi nhà cung cấp',
    ],
  },
  {
    id: 'nhan-hang', title: 'Nhận hàng & chứng từ', icon: 'truck', legacy: ['m3'],
    desc: 'Nhận hàng theo đơn, chứng từ đi kèm, kiểm tra chất lượng, kiểm nhập.',
    items: [{ dt: 'SC Purchase Receipt' }, { dt: 'SC Receiving Inspection Record' }, { dt: 'SC Quality Inspection' }, { dt: 'SC Receipt Doc Type' }],
    tools: [{ to: '/inspection-pending', label: 'Chờ kiểm nhập: lập biên bản hội đồng', icon: 'check', needDt: 'SC Receiving Inspection Record' },
            { to: '/putaway', label: 'Xếp hàng lên kệ', icon: 'package-plus', feature: 'putaway' },
            { to: '/receipt-docs', label: 'Chứng từ nhận hàng còn thiếu', icon: 'file-text', needDt: 'SC Purchase Receipt' }],
    flow: [
      'Thủ kho nhận theo đơn, quét mã hoặc nhập lô, hạn dùng',
      'Đính kèm chứng từ theo nhóm hàng',
      'Hàng vào kho chờ kiểm nhập, chưa được xuất',
      'Hội đồng kiểm nhập; đạt thì chuyển kho chính',
    ],
  },
  {
    id: 'kho', create: 'SC Stock Entry', title: 'Kho', icon: 'warehouse', legacy: ['m4', 'm5', 'm9', 'm10'],
    desc: 'Tồn theo lô và hạn dùng, sổ kho, kiểm kê, thu hồi, truy xuất.',
    items: [
      // U-12: việc hằng ngày trước; ref: true = danh mục, cấu hình, sổ tra cứu (nhóm riêng bên dưới)
      { dt: 'SC Stock Entry' }, { dt: 'SC Batch Status Change' }, { dt: 'SC Disposal Request' },
      { dt: 'SC Stock Count Campaign' }, { dt: 'SC Inventory Count Sheet' }, { dt: 'SC Stock Reconciliation' },
      { dt: 'SC Recall Notice' }, { dt: 'SC Investigation Report' }, { dt: 'SC Environment Reading' }, { dt: 'SC Environment Incident' },
      { dt: 'SC Chemical Incident' },
      { dt: 'SC Batch', ref: true }, { dt: 'SC Stock Ledger Entry', ref: true }, { dt: 'SC Scan Log', ref: true },
      { dt: 'SC Period Closing', ref: true }, { dt: 'SC Monitoring Point', ref: true },
      { dt: 'SC Chemical Regulation List', ref: true }, { dt: 'SC GHS Class', ref: true },
    ],
    tools: [{ to: '/env-monitoring', label: 'Nhiệt độ, độ ẩm kho', icon: 'thermometer', needDt: 'SC Monitoring Point' },
      { to: '/chemical-register', label: 'Sổ theo dõi hóa chất (R-11, R-12)', icon: 'flask-conical', needDt: 'SC Chemical Incident', needPerm: 'create' },
      { to: '/stock-balance', label: 'Tồn kho', icon: 'package', feature: 'stock_balance' },
      { to: '/batch-trace', label: 'Truy xuất lô', icon: 'file-search', feature: 'batch_trace' },
      { to: '/warehouse-map', label: 'Bản đồ kho', icon: 'map', feature: 'warehouse_map' },
      { to: '/disposal', label: 'Hủy vật tư: đề xuất, giá trị hủy', icon: 'alert-triangle', needDt: 'SC Disposal Request' },
      { to: '/loose-stock', label: 'Gán lô cho tồn cũ không lô', icon: 'tag', needDt: 'SC Stock Reconciliation', needRoles: ['SupplyCore Manager', 'System Manager'] },  // UX-R6-G2-07
      { to: '/stock-reports', label: 'Thẻ kho, nhập xuất tồn, sử dụng theo khoa', icon: 'bar-chart', needDt: 'SC Stock Ledger Entry' },
    ],
    flow: [
      'Xuất theo FEFO, lô bị khoá không được xuất',
      'Kiểm kê có hội đồng, sinh phiếu điều chỉnh tồn',
      'Hủy: đề xuất, hội đồng, Giám đốc, biên bản hủy',
      'Thu hồi: khoá lô ngay, truy xuất mọi kho và khoa',
    ],
  },
  {
    id: 'luan-chuyen', title: 'Luân chuyển nội bộ', icon: 'arrow-left-right', legacy: ['m6'],
    desc: 'Yêu cầu chuyển kho, phiếu chuyển, xác nhận nhận hàng.',
    items: [{ dt: 'SC Transfer Request' }, { dt: 'SC Transfer Receipt' }, { dt: 'SC Stock Entry' },
      { dt: 'SC Cabinet Par Level' }, { dt: 'SC Cabinet Replenishment' }],
    tools: [{ to: '/transfer-receiving', label: 'Hàng chuyển đến chờ nhận', icon: 'check', needDt: 'SC Transfer Receipt' },
      { to: '/ward-cabinets', label: 'Tủ trực tại khoa', icon: 'layers', needDt: 'SC Cabinet Replenishment' }],
    flow: [
      'Kho lẻ, khoa lập yêu cầu chuyển',
      'Trưởng khoa Dược / Phòng Vật tư duyệt',
      'Kho chính xuất theo FEFO',
      'Bên nhận xác nhận số thực nhận',
    ],
  },
  {
    id: 'cap-phat', create: 'SC Dispensing Request', title: 'Cấp phát & tiêu hao', icon: 'clipboard-list', legacy: ['m7'],
    desc: 'Phiếu lĩnh của khoa, cấp phát người bệnh, tiêu hao từ HIS.',
    items: [{ dt: 'SC Dispensing Request' }, { dt: 'SC Patient Dispensing' }, { dt: 'SC Consumption Record' },
      { dt: 'SC Integration Source' }],
    tools: [{ to: '/his-import', label: 'Nhập phiếu HIS', icon: 'upload', needDt: 'SC Patient Dispensing' },
      { to: '/his-consumption', label: 'Tiêu hao từ HIS: hàng chờ xử lý', icon: 'list', feature: 'his_consumption' }],  // UX-R13-G4-04
    flow: [
      'Khoa lập phiếu lĩnh; kiểm tra hạn mức',
      'Trưởng khoa duyệt; vượt hạn mức thêm Trưởng khoa Dược',
      'Kho xuất theo FEFO, ghi chi phí cho khoa',
      'Nhận tiêu hao theo người bệnh từ HIS',
    ],
  },
  {
    id: 'thanh-toan', title: 'Thanh toán & công nợ', icon: 'wallet', legacy: ['m8'],
    desc: 'Hoá đơn mua, phiếu chi, sổ cái, công nợ nhà cung cấp.',
    items: [
      { dt: 'SC Purchase Invoice' }, { dt: 'SC E-Invoice Inbox' }, { dt: 'SC Supplier Item Alias' }, { dt: 'SC Payment Request' }, { dt: 'SC Payment Entry' }, { dt: 'SC Supplier Reconciliation' },
      { dt: 'SC Period Closing' },  // UX-R10-G3-08: kế toán trưởng khóa / mở lại kỳ
      { dt: 'SC GL Entry' }, { dt: 'SC GL Account' }, { dt: 'SC Journal Export' }, { dt: 'SC Account Mapping' },
    ],
    tools: [{ to: '/einvoice', label: 'Nhận hóa đơn điện tử XML', icon: 'upload', needDt: 'SC E-Invoice Inbox' },
      { to: '/payment-schedule', label: 'Lịch thanh toán', icon: 'calendar', needDt: 'SC Payment Request',
        needRoles: ['SupplyCore Accountant', 'SupplyCore Chief Accountant', 'SupplyCore Executive', 'SupplyCore Manager', 'System Manager'] },  // UX-RT-G4-03: như guards.PAYMENT
      { to: '/supplier-recon', label: 'Đối chiếu công nợ NCC', icon: 'scale', needDt: 'SC Supplier Reconciliation' },
      { to: '/account-mapping', label: 'Ánh xạ tài khoản kế toán (xuất bút toán)', icon: 'layers', needDt: 'SC Account Mapping' },
      { to: '/financial-reports', label: 'Báo cáo tài chính', icon: 'bar-chart', feature: 'financial_reports' }],
    flow: [
      'Tạo hoá đơn từ phiếu nhận',
      'Đối chiếu 3 chiều đơn mua, phiếu nhận, hoá đơn',
      'Kế toán trưởng, Giám đốc duyệt thanh toán',
      'Phiếu chi; công nợ tự cập nhật',
    ],
  },
  {
    id: 'doi-soat', create: null, title: 'Đối soát', icon: 'scale', legacy: ['m8', 'm9'],
    desc: 'Đối chiếu 3 chiều, đối soát hợp đồng khung, tồn sổ sách với kiểm kê.',
    items: [
      { dt: 'SC Purchase Invoice', label: 'Đối chiếu 3 chiều' },
      { dt: 'Framework Contract', label: 'Đối soát hợp đồng khung' },
      { dt: 'SC Stock Reconciliation', label: 'Phiếu điều chỉnh tồn' },
    ],
    tools: [{ to: '/financial-reports', label: 'Báo cáo tài chính', icon: 'bar-chart', feature: 'financial_reports' }],
    flow: [
      'Đối chiếu 3 chiều khi lập hoá đơn',
      'Đối soát hợp đồng khung hằng tháng',
      'Đối chiếu công nợ có xác nhận của nhà cung cấp',
      'Đối soát tồn sổ sách với kiểm kê',
    ],
  },
  {
    id: 'bao-cao', create: null, title: 'Báo cáo & cảnh báo', icon: 'bar-chart', legacy: ['m11'],
    desc: 'Tổng quan, cảnh báo 06:00, quy tắc cảnh báo, báo cáo quản trị.',
    items: [{ dt: 'SC Alert' }, { dt: 'SC Alert Rule' }],
    tools: [
      { to: '/alerts', label: 'Trung tâm cảnh báo', icon: 'bell', feature: 'alerts' },
      { to: '/financial-reports', label: 'Báo cáo tài chính', icon: 'bar-chart', feature: 'financial_reports' },
      { to: '/dept-cost', label: 'Chi phí vật tư theo khoa', icon: 'bar-chart', feature: 'dept_cost' },  // UX-R13-G4-04
      { to: '/abc-analysis', label: 'Phân tích ABC-VEN (R-13/14/15)', icon: 'bar-chart', needDt: 'SC ABC Analysis', home: true },
    ],
    flow: [
      'Bộ quét chạy 06:00 mỗi sáng',
      'Cảnh báo trong app và email theo vai trò',
      'Báo cáo xuất Excel và PDF tiếng Việt',
    ],
  },
]

// Người dùng có thấy mục này không: danh sách → quyền đọc DocType; màn hình → cờ feature (+ DocType nếu có needDt)
export function canSee(access, it) {
  if (it.bhyt && !bhytOn(access)) return false   // F01-BR05
  if (it.dt) return access.canDoctype(it.dt)
  if (it.feature && !access.canFeature(it.feature)) return false
  // UX-R3-G2-09: orRoles — vai kỹ thuật (Integration) thấy màn dù không có quyền đọc DocType (máy chủ kiểm vai riêng)
  const _orRole = it.orRoles && (access.roles || []).some(r => it.orRoles.includes(r.role || r))
  if (it.needDt && !_orRole && !access.canDoctype(it.needDt, it.needPerm || 'read')) return false  // UX-V101-05: màn thao tác cần quyền tạo
  // UX-RT-G4-03: màn chỉ dành cho một số vai (máy chủ cũng chặn) — ẩn khỏi menu vai khác
  if (it.needRoles && !(access.roles || []).some(r => it.needRoles.includes(r.role || r))) return false
  return true
}
export const canSeeWorkspace = (access, w) => !!w && !(w.law && !procurementLawOn(access)) && [...w.items, ...w.tools].some(it => canSee(access, it))

export const WORKSPACE_BY_ID = Object.fromEntries(WORKSPACES.map(w => [w.id, w]))

// Mục quản trị (cuối sidebar)
export const ADMIN_LINKS = [
  { to: '/settings', label: 'Cấu hình hệ thống', icon: 'settings', feature: 'settings' },
  { to: '/print-templates', label: 'Mẫu in', icon: 'printer', feature: 'settings' },  // PRINT-CFG
  { to: '/users', label: 'Người dùng & Quyền', icon: 'shield', feature: 'users' },
  { to: '/list/SC%20Approval%20Rule', label: 'Quy tắc duyệt', icon: 'approve', feature: 'settings' },
  { to: '/list/SC%20Change%20Request', label: 'Đề nghị thay đổi phần mềm', icon: 'message-square', feature: 'settings' },
]

// Phân hệ chứa một route — để tô sáng sidebar khi đang ở /list/<dt>, /doc/<dt>/..., /m<n>
export function workspaceForRoute(route) {
  const ws = route.params?.ws
  if (ws && WORKSPACE_BY_ID[ws]) return WORKSPACE_BY_ID[ws]
  const qws = route.query?.ws
  if (qws && WORKSPACE_BY_ID[qws]) return WORKSPACE_BY_ID[qws]
  const dt = route.params?.dt
  if (dt) return WORKSPACES.find(w => w.items.some(i => i.dt === dt)) || null
  if (route.name === 'module') {
    const m = `m${route.params.n}`
    return WORKSPACES.find(w => w.legacy.includes(m)) || null
  }
  // UX-V13-05: màn dùng chung nhiều phân hệ → sáng phân hệ "nhà" (home: true) thay cho phân hệ đầu tiên có liên kết
  return WORKSPACES.find(w => w.tools.some(t => t.to === route.path && t.home))
    || WORKSPACES.find(w => w.tools.some(t => t.to === route.path)) || null
}
