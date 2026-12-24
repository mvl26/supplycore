// Form schemas — fields cho create/edit từng doctype
// Field type: Data | Text | Small Text | Long Text | Int | Float | Currency
//            Percent | Date | Datetime | Time | Check | Select | Link
//
// Item schemas dùng cho child table

const ITEM_TYPES = ['VTYT tiêu hao', 'Hóa chất IVD', 'Hóa chất khử khuẩn', 'Hóa chất thí nghiệm', 'Vật tư khác']
const REGULATED = "eval:['VTYT tiêu hao','Hóa chất IVD'].includes(doc.item_type)"

// UX-R10-G3-04: VAT hóa đơn tính theo dòng (KCT / KKKNT = 0), làm tròn từng dòng như máy chủ (_line_vat_totals)
const lineVat = (d) => (d.items || []).reduce((s, r) => s + (['KCT', 'KKKNT'].includes(r.vat_category) ? 0
  : Math.round(Number(r.qty || 0) * Number(r.rate || 0) * Number(r.vat_rate || 0) / 100)), 0)
// UX-R11-G1-03: cột thuế suất dòng — phiếu đã theo dòng, hoặc nháp có đơn mua (không phải giấy báo nợ / có)
const piLineVatCol = (d) => !!d.sc_vat_by_line
  || (!Number(d.docstatus || 0) && !!d.purchase_order && !d.is_debit_note && !d.is_credit_note)

export const FORM_SCHEMAS = {
  // ============================================================
  // M0 Master Data
  // ============================================================
  'SC Item': {
    sections: [
      { title: 'Thông tin vật tư', fields: [
        { name: 'item_code', label: 'Mã VT', type: 'Data', required: true },
        { name: 'item_name', label: 'Tên VT', type: 'Data', required: true },
        { name: 'item_group', label: 'Nhóm vật tư', type: 'Link', linkTo: 'SC Item Group' },
        { name: 'uom', label: 'Đơn vị tồn kho', type: 'Link', linkTo: 'SC UOM', required: true },
      ]},
      { title: 'Cấu hình', fields: [
        { name: 'is_stock_item', label: 'Quản lý tồn kho', type: 'Check', default: 1 },
        { name: 'has_batch_no', label: 'Có quản lý lô', type: 'Check' },
        { name: 'sc_serial_tracked', label: 'Quản lý số seri (hàng cấy ghép)', type: 'Check' },
        { name: 'has_bhyt', label: 'Có BHYT', type: 'Check' },
        { name: 'safety_stock', label: 'Tồn kho an toàn', type: 'Float' },
        { name: 'sc_ven_class', label: 'Phân loại VEN', type: 'Data', readonly: true, hint: 'Chỉ đổi qua đợt rà soát VEN' },
        { name: 'sc_safety_stock_days', label: 'Dự trữ an toàn (ngày tiêu hao)', type: 'Int', hint: 'Dùng khi không đặt mức đặt hàng cố định' },
        { name: 'sc_ven_review', label: 'Đợt rà soát VEN', type: 'Link', linkTo: 'SC VEN Review', readonly: true },
        { name: 'sc_abc_class', label: 'Phân nhóm ABC', type: 'Data', readonly: true, hint: 'Theo phân tích ABC đã chốt gần nhất' },
        { name: 'sc_abc_analysis', label: 'Phân tích ABC gần nhất', type: 'Link', linkTo: 'SC ABC Analysis', readonly: true },
        { name: 'reorder_level', label: 'Mức tái đặt', type: 'Float' },
        { name: 'disabled', label: 'Vô hiệu hoá', type: 'Check' },
      ]},
      // UX-V62-05: vật tư ngừng sử dụng (qua phiếu đề nghị mã)
      { title: 'Ngừng sử dụng', fields: [
        { name: 'is_discontinued', label: 'Đã ngừng sử dụng', type: 'Check', readonly: true },
        { name: 'discontinue_from', label: 'Ngừng từ ngày', type: 'Date', readonly: true, dependsOn: 'eval:doc.is_discontinued' },
        { name: 'replaced_by', label: 'Mã thay thế', type: 'Link', linkTo: 'SC Item', readonly: true, dependsOn: 'eval:doc.is_discontinued' },
        { name: 'sc_item_request', label: 'Phiếu đề nghị mã gần nhất', type: 'Link', linkTo: 'SC Item Request', readonly: true },
      ]},
      // F08 — bảo quản, lô, tài liệu (quy đổi ĐVT nhiều cấp ở bảng bên dưới)
      { title: 'Bảo quản, lô và tài liệu', fields: [
        { name: 'storage_condition', label: 'Điều kiện bảo quản', type: 'Link', linkTo: 'SC Storage Condition' },
        { name: 'uom_conversion_text', label: 'Quy đổi', type: 'Data', readonly: true },
        { name: 'no_batch_exception', label: 'Ngoại lệ không quản lý lô', type: 'Check',
          hint: 'Chỉ Quản lý bật, kèm lý do (F08-BR01)' },
        { name: 'no_batch_reason', label: 'Lý do không quản lý lô', type: 'Small Text', required: true, dependsOn: 'no_batch_exception' },
        { name: 'item_image', label: 'Ảnh vật tư', type: 'Attach' },
        { name: 'datasheet', label: 'Tài liệu kỹ thuật', type: 'Attach' },
        { name: 'ifu', label: 'Hướng dẫn sử dụng (IFU)', type: 'Attach' },
      ]},
      // F07 — mã dùng chung, danh mục BHYT (ẩn khi has_bhyt = 0 nhờ tiêu đề chứa "BHYT")
      { title: 'BHYT', dependsOn: 'has_bhyt', fields: [
        // UX-V12-01: vật tư mới bắt buộc ngay; vật tư cũ thiếu mã vẫn lưu được thông tin khác —
        // máy chủ chỉ chặn khi sửa chính nhóm thông tin BHYT (F07); rà soát vật tư thiếu mã ở trang Danh mục BHYT → Kiểm tra
        { name: 'bhyt_code', label: 'Mã BHYT', type: 'Data', required: true, requiredWhen: (d) => !d.creation, dependsOn: 'has_bhyt' },
        { name: 'common_code', label: 'Mã dùng chung', type: 'Data', required: true, requiredWhen: (d) => !d.creation, dependsOn: 'has_bhyt',
          hintApi: 'supplycore.utils.bhyt_catalog.format_rule_hint', hintArgs: { code_field: 'common_code' } },
        { name: 'bhyt_name', label: 'Tên theo danh mục BHYT', type: 'Data', required: true, requiredWhen: (d) => !d.creation, dependsOn: 'has_bhyt' },
        { name: 'bhyt_list_type', label: 'Mẫu danh mục', type: 'Select', dependsOn: 'has_bhyt',
          options: ['', '04/DM (TBYT dùng trong thanh toán)', '06/DM (TBYT dùng cho DVKT)'] },
        { name: 'bhyt_group', label: 'Nhóm BHYT', type: 'Select', dependsOn: 'has_bhyt',
          options: ['', 'N01', 'N02', 'N03', 'N04', 'N05', 'N06', 'N07', 'N08', 'N09'] },
        { name: 'bhyt_payment_rate', label: 'Tỷ lệ thanh toán (%)', type: 'Percent', dependsOn: 'has_bhyt' },
        { name: 'bhyt_ceiling_price', label: 'Giá trần thanh toán', type: 'Currency', dependsOn: 'has_bhyt',
          hint: 'Bỏ trống thì lấy từ Cấu hình mã BHYT' },
        { name: 'bhyt_effective_from', label: 'Hiệu lực BHYT từ', type: 'Date', dependsOn: 'has_bhyt' },
        { name: 'bhyt_payment_condition', label: 'Điều kiện thanh toán', type: 'Small Text', dependsOn: 'has_bhyt', wide: true },
      ]},
      // F06 — hồ sơ pháp lý (NĐ 98/2021 sửa đổi; TT 57/2025)
      { title: 'Pháp lý', fields: [
        { name: 'item_type', label: 'Loại hàng', type: 'Select', options: ITEM_TYPES,
          hint: 'Bỏ trống thì lấy theo nhóm hàng' },
        { name: 'registration_status', label: 'Tình trạng số lưu hành', type: 'Select',
          options: ['Còn hiệu lực', 'Bị thu hồi', 'Tạm đình chỉ'], default: 'Còn hiệu lực' },
        { name: 'registration_no', label: 'Số lưu hành', type: 'Data', dependsOn: REGULATED },
        { name: 'registration_type', label: 'Loại số lưu hành', type: 'Select', dependsOn: REGULATED,
          options: ['', 'Số lưu hành', 'Giấy phép nhập khẩu', 'Cấp khẩn cấp', 'Công bố tiêu chuẩn áp dụng (loại A)'] },
        { name: 'registration_expiry', label: 'Hạn (cấp khẩn cấp)', type: 'Date', required: true,
          dependsOn: "eval:doc.registration_type=='Cấp khẩn cấp'" },
        { name: 'registration_status_ref', label: 'Văn bản căn cứ đổi tình trạng', type: 'Data', required: true,
          dependsOn: "eval:doc.registration_status && doc.registration_status!='Còn hiệu lực'" },
        { name: 'risk_class', label: 'Phân loại rủi ro', type: 'Select', options: ['', 'A', 'B', 'C', 'D'], dependsOn: REGULATED },
        { name: 'device_group', label: 'Nhóm TBYT (TT 57/2025)', type: 'Select', options: ['', '1', '2', '3', '4', '5', '6'],
          dependsOn: REGULATED, hint: 'Bắt buộc với VTYT, IVD từ 01/01/2027' },
        { name: 'registration_holder', label: 'Chủ sở hữu số lưu hành', type: 'Data' },
        { name: 'is_central_procurement', label: 'Thuộc mua sắm tập trung', type: 'Select',
          options: ['Không', 'Quốc gia', 'Địa phương'], default: 'Không' },
        { name: 'registration_doc', label: 'Tệp số lưu hành, giấy phép', type: 'Attach' },
      ]},
      // F37 — hóa chất (Luật Hóa chất 2025): hiện khi loại hàng là hóa chất
      { title: 'Hóa chất (GHS, SDS)', dependsOn: "eval:(doc.item_type || '').startsWith('Hóa chất')", fields: [
        { name: 'sc_ghs_classes', label: 'Phân loại nguy hại GHS', type: 'MultiLink', linkTo: 'SC GHS Class', childField: 'ghs_class' },
        { name: 'sc_signal_word', label: 'Từ cảnh báo', type: 'Select', options: ['', 'Nguy hiểm', 'Cảnh báo', 'Không'] },
        { name: 'sc_sds_file', label: 'Phiếu an toàn hóa chất (SDS)', type: 'Attach', hint: 'Bắt buộc trước khi nhập kho' },
        { name: 'sc_sds_version_date', label: 'Ngày phiên bản SDS', type: 'Date' },
        { name: 'sc_control_list', label: 'Danh mục kiểm soát', type: 'Select', options: ['Không', 'Có điều kiện', 'Kiểm soát đặc biệt', 'Cấm'],
          hint: 'Tự cập nhật khi số CAS thuộc danh mục quy định' },
        { name: 'sc_control_refs', label: 'Văn bản áp dụng', type: 'Small Text', readonly: true },
        { name: 'sc_storage_incompatible', label: 'Không cất chung với (ngoài mặc định nhóm GHS)', type: 'MultiLink', linkTo: 'SC GHS Class', childField: 'ghs_class' },
        { name: 'sc_kg_per_uom', label: 'Quy đổi kg / đơn vị tính', type: 'Float', hint: 'Để so tồn trữ với ngưỡng kế hoạch ứng phó (R-12)' },
      ]},
      { title: 'Nhập khẩu, hãng sản xuất', fields: [
        { name: 'import_license_no', label: 'Số giấy phép nhập khẩu', type: 'Data' },
        { name: 'import_license_expiry', label: 'Hạn giấy phép nhập khẩu', type: 'Date', required: true,
          dependsOn: 'import_license_no' },
        { name: 'manufacturer', label: 'Hãng sản xuất', type: 'Data' },
        { name: 'country_of_origin', label: 'Nước sản xuất', type: 'Link', linkTo: 'Country' },
        { name: 'brand_name', label: 'Tên thương mại', type: 'Data' },
        { name: 'specification', label: 'Quy cách đóng gói', type: 'Small Text' },
      ]},
    ],
    tables: [
      { field: 'uom_conversions', label: 'Quy đổi đơn vị tính',
        hint: 'ĐVT gốc (tồn kho) hệ số 1. Vật tư đã có giao dịch: chỉ thêm dòng, không sửa/xóa',
        columns: [
          { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', required: true, width: '22%' },
          { name: 'conversion_factor', label: 'Số ĐVT gốc / 1 ĐVT', type: 'Float', required: true, width: '18%' },
          { name: 'barcode', label: 'Mã vạch, GTIN', type: 'Data', width: '24%' },
          { name: 'is_default_purchase', label: 'Mua mặc định', type: 'Check', width: '13%' },
          { name: 'is_default_issue', label: 'Cấp phát mặc định', type: 'Check', width: '13%' },
        ] },
      // F22: mã GTIN / mã nội bộ khác (mã riêng của NCC; ĐVT của mã — hộp và cái có GTIN khác nhau)
      { field: 'barcodes', label: 'Mã vạch, GTIN khác',
        hint: 'Mã duy nhất toàn hệ thống. Hệ số quy đổi lấy theo bảng quy đổi ĐVT ở trên',
        columns: [
          { name: 'barcode', label: 'Mã', type: 'Data', required: true, width: '30%' },
          { name: 'barcode_type', label: 'Loại mã', type: 'Select', width: '20%',
            options: ['GTIN-13', 'GTIN-14', 'Mã nội bộ', 'GS1-128', 'DataMatrix', 'QR', 'Khác'] },
          { name: 'uom', label: 'ĐVT của mã', type: 'Link', linkTo: 'SC UOM', width: '20%' },
          { name: 'supplier', label: 'NCC', type: 'Link', linkTo: 'SC Supplier', width: '30%' },
        ] },
      { field: 'sc_cas_nos', label: 'Số CAS (hỗn hợp: nhiều dòng)', dependsOn: "eval:(doc.item_type || '').startsWith('Hóa chất')",
        columns: [
          { name: 'cas_no', label: 'Số CAS', type: 'Data', required: true, width: '25%' },
          { name: 'component', label: 'Thành phần', type: 'Data', width: '50%' },
          { name: 'concentration_pct', label: 'Nồng độ (%)', type: 'Float', width: '25%' },
        ] },
      { field: 'sc_max_storage', label: 'Tồn trữ tối đa theo kho', dependsOn: "eval:(doc.item_type || '').startsWith('Hóa chất')",
        columns: [
          { name: 'warehouse', label: 'Kho', type: 'Link', linkTo: 'SC Warehouse', required: true, width: '60%' },
          { name: 'max_qty', label: 'Tối đa (ĐVT tồn)', type: 'Float', required: true, width: '40%' },
        ] },
    ],
  },
  'SC Item Group': {
    sections: [
      { title: 'Nhóm vật tư', fields: [
        { name: 'group_name', label: 'Tên nhóm', type: 'Data', required: true },
        { name: 'parent_group', label: 'Nhóm cha', type: 'Link', linkTo: 'SC Item Group' },
        { name: 'is_group', label: 'Là nhóm chứa nhóm con', type: 'Check' },
        { name: 'default_item_type', label: 'Loại hàng mặc định', type: 'Select', options: ['', ...ITEM_TYPES],
          hint: 'Vật tư mới trong nhóm (và nhóm con) lấy loại hàng này' },
        { name: 'description', label: 'Mô tả', type: 'Small Text' },
      ]},
    ],
  },
  'SC UOM': {
    sections: [
      { title: 'Đơn vị tính', fields: [
        { name: 'uom_name', label: 'Tên UOM', type: 'Data', required: true },
        { name: 'must_be_whole_number', label: 'Bắt buộc số nguyên', type: 'Check', default: 1 },
      ]},
    ],
  },
  'SC Supplier': {
    sections: [
      { title: 'Thông tin NCC', fields: [
        { name: 'supplier_name', label: 'Tên NCC', type: 'Data', required: true },
        { name: 'tax_id', label: 'Mã số thuế', type: 'Data', required: true },
        { name: 'supplier_type', label: 'Loại NCC', type: 'Select', required: true,
          options: [
            { value: 'Nhà sản xuất', label: 'Nhà sản xuất' },
            { value: 'Nhà phân phối', label: 'Nhà phân phối' },
            { value: 'Đại lý', label: 'Đại lý' },
            { value: 'Khác', label: 'Khác' },
          ], default: 'Nhà phân phối' },
        { name: 'default_item_group', label: 'Nhóm vật tư chính', type: 'Link', linkTo: 'SC Item Group' },
      ]},
      { title: 'Phê duyệt NCC', fields: [
        { name: 'sc_supplier_status', label: 'Trạng thái NCC', type: 'Data', readonly: true },
        { name: 'sc_approved_on', label: 'Ngày duyệt', type: 'Date', readonly: true },
        { name: 'sc_onboarding', label: 'Hồ sơ thẩm định', type: 'Link', linkTo: 'SC Supplier Onboarding', readonly: true },
        { name: 'sc_review_due', label: 'Ngày đánh giá lại', type: 'Date' },
        { name: 'sc_suspend_reason', label: 'Lý do tạm ngừng / ngừng', type: 'Small Text', readonly: true },
      ]},
      { title: 'Liên hệ', fields: [
        { name: 'email_id', label: 'Email', type: 'Data', required: true },
        { name: 'sc_order_email', label: 'Email nhận đơn hàng', type: 'Data', hint: 'Nhiều email cách nhau dấu phẩy; trống thì gửi Email chung' },
        { name: 'mobile_no', label: 'Điện thoại', type: 'Data', required: true },
        { name: 'address', label: 'Địa chỉ', type: 'Small Text', required: true },
        { name: 'province', label: 'Tỉnh/Thành phố', type: 'Data',
          hint: 'VD: Hà Nội, TP.HCM, Đà Nẵng' },
      ]},
      { title: 'Thanh toán', fields: [
        { name: 'payment_terms', label: 'Điều khoản thanh toán', type: 'Select',
          options: [
            { value: 'Net 30', label: 'Net 30 (trả sau 30 ngày)' },
            { value: 'Net 60', label: 'Net 60 (trả sau 60 ngày)' },
            { value: 'Net 90', label: 'Net 90 (trả sau 90 ngày)' },
            { value: 'COD', label: 'COD (trả ngay)' },
            { value: '50/50', label: '50/50 (đặt cọc 50%)' },
            { value: 'Khác', label: 'Khác' },
          ] },
        { name: 'credit_limit', label: 'Hạn mức tín dụng (VND)', type: 'Currency' },
        { name: 'bank_name', label: 'Ngân hàng', type: 'Data',
          hint: 'VD: Vietcombank, BIDV, Techcombank' },
        { name: 'bank_account_no', label: 'Số tài khoản', type: 'Data',
          hint: 'Đổi tài khoản thì kế toán phải xác nhận lại trước khi thanh toán' },
        { name: 'bank_verified', label: 'Kế toán đã xác nhận tài khoản', type: 'Check', readonly: true },
      ]},
      // F11 — hồ sơ pháp lý NCC (bảng giấy tờ ở dưới; xác minh ở màn "Hồ sơ NCC")
      { title: 'Hồ sơ pháp lý', fields: [
        { name: 'sc_doc_status', label: 'Tình trạng hồ sơ', type: 'Data', readonly: true },
        { name: 'sc_doc_missing', label: 'Giấy tờ còn thiếu', type: 'Data', readonly: true },
        { name: 'sc_supplier_type', label: 'Loại NCC (xuất xứ)', type: 'Select', options: ['Trong nước', 'Nhập khẩu', 'Hãng'],
          default: 'Trong nước' },
        { name: 'sc_supplies_device', label: 'Cung cấp TBYT', type: 'Check', default: 1 },
        { name: 'sc_supplies_chemical', label: 'Cung cấp hóa chất', type: 'Check' },
      ]},
      { title: 'Đánh giá & Trạng thái', fields: [
        { name: 'rating', label: 'Điểm đánh giá (0–5)', type: 'Float', readonly: true },
        { name: 'sc_scorecard_grade', label: 'Xếp hạng gần nhất', type: 'Data', readonly: true },
        { name: 'sc_last_scorecard', label: 'Phiếu đánh giá gần nhất', type: 'Link', linkTo: 'SC Supplier Scorecard', readonly: true },
        { name: 'sc_suspension_proposed', label: 'Đề xuất tạm ngừng (hạng D)', type: 'Check', readonly: true },
        { name: 'disabled', label: 'Vô hiệu hoá', type: 'Check' },
        { name: 'blacklist_flag', label: 'Danh sách đen (chặn tạo đơn mua mới)', type: 'Check' },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
    tables: [
      { field: 'supplier_documents', label: 'Giấy tờ',
        columns: [
          { name: 'doc_type', label: 'Loại giấy tờ', type: 'Link', linkTo: 'SC Supplier Doc Type', required: true, width: '22%' },
          { name: 'doc_no', label: 'Số', type: 'Data', required: true, width: '12%' },
          { name: 'issued_by', label: 'Cơ quan cấp', type: 'Data', width: '12%' },
          { name: 'issue_date', label: 'Ngày cấp', type: 'Date', required: true, width: '11%' },
          { name: 'expiry_date', label: 'Hết hạn', type: 'Date', width: '11%' },
          { name: 'attachment', label: 'Tệp', type: 'Attach', required: true, width: '14%' },
          { name: 'verify_status', label: 'Xác minh', type: 'Data', readonly: true, width: '12%' },
        ] },
      // UX-V11-03: lịch sử chuyển trạng thái NCC (đề nghị, thẩm định, duyệt, tạm ngừng, mở lại) với lý do
      { field: 'sc_status_log', label: 'Lịch sử trạng thái NCC', readonly: true,
        columns: [
          { name: 'changed_on', label: 'Thời điểm', type: 'Datetime', readonly: true, width: '16%' },
          { name: 'from_status', label: 'Từ', type: 'Data', readonly: true, width: '12%' },
          { name: 'to_status', label: 'Sang', type: 'Data', readonly: true, width: '12%' },
          { name: 'changed_by', label: 'Người thực hiện', type: 'Link', linkTo: 'User', readonly: true, width: '18%' },
          { name: 'reason', label: 'Lý do', type: 'Data', readonly: true, width: '27%' },
          { name: 'reference', label: 'Chứng từ', type: 'Data', readonly: true, width: '15%' },
        ] },
    ],
  },
  'SC Warehouse': {
    sections: [
      { title: 'Kho', fields: [
        { name: 'warehouse_name', label: 'Tên kho', type: 'Data', required: true },
        { name: 'warehouse_type', label: 'Loại kho', type: 'Select',
          options: [
            { value: 'Main', label: 'Kho chính' },
            { value: 'Department', label: 'Kho khoa phòng' },
            { value: 'Quarantine', label: 'Kho cách ly' },
            { value: 'Damaged', label: 'Kho hư hỏng' },
            { value: 'Sample', label: 'Kho mẫu' },
          ] },
        { name: 'parent_warehouse', label: 'Kho cha', type: 'Link', linkTo: 'SC Warehouse' },
        { name: 'is_group', label: 'Là nhóm', type: 'Check' },
        { name: 'disabled', label: 'Vô hiệu hoá', type: 'Check' },
      ]},
      { title: 'Thông tin liên hệ', fields: [
        { name: 'address', label: 'Địa chỉ', type: 'Small Text' },
        { name: 'phone', label: 'Điện thoại', type: 'Data' },
        { name: 'in_charge', label: 'Phụ trách', type: 'Link', linkTo: 'User' },
      ]},
      { title: 'Tủ trực tại khoa', fields: [
        { name: 'sc_is_ward_cabinet', label: 'Là tủ trực tại khoa', type: 'Check' },
        { name: 'department', label: 'Khoa', type: 'Link', linkTo: 'SC Department', dependsOn: 'sc_is_ward_cabinet' },
        { name: 'sc_supplying_store', label: 'Kho cấp bù', type: 'Link', linkTo: 'SC Warehouse', required: true, dependsOn: 'sc_is_ward_cabinet' },
        { name: 'sc_replenish_cycle', label: 'Chu kỳ bù', type: 'Select', options: ['Hằng ngày', 'Hằng tuần', 'Khi dưới mức'], dependsOn: 'sc_is_ward_cabinet' },
        { name: 'sc_cabinet_owner', label: 'Điều dưỡng phụ trách tủ', type: 'Link', linkTo: 'User', dependsOn: 'sc_is_ward_cabinet' },
        { name: 'sc_cabinet_deduct_mode', label: 'Ghi chi phí (ghi đè cấu hình chung)', type: 'Select', options: ['', 'Khi bù cơ số', 'Theo tiêu hao HIS'], dependsOn: 'sc_is_ward_cabinet' },
        { name: 'sc_last_replenished', label: 'Bù lần cuối', type: 'Datetime', readonly: true, dependsOn: 'sc_is_ward_cabinet' },
      ]},
    ],
  },
  // F30 — Danh mục dịch vụ, định mức tiêu hao
  'SC Medical Service': {
    sections: [
      { title: 'Dịch vụ kỹ thuật', fields: [
        { name: 'service_code', label: 'Mã dịch vụ (HIS)', type: 'Data', required: true },
        { name: 'service_name', label: 'Tên dịch vụ', type: 'Data', required: true },
        { name: 'bhyt_code', label: 'Mã BHYT', type: 'Data' },
        { name: 'service_type', label: 'Loại', type: 'Select', options: ['', 'Khám bệnh', 'Phẫu thuật', 'Thủ thuật', 'Xét nghiệm', 'Chẩn đoán hình ảnh', 'Thăm dò chức năng', 'Giường bệnh', 'Khác'] },
        { name: 'department', label: 'Khoa thực hiện', type: 'Link', linkTo: 'SC Department' },
        { name: 'price', label: 'Giá dịch vụ', type: 'Currency' },
        { name: 'active_norm', label: 'Định mức đang hiệu lực', type: 'Link', linkTo: 'SC Consumption Norm', readonly: true },
        { name: 'disabled', label: 'Ngừng sử dụng', type: 'Check' },
      ]},
    ],
  },
  'SC Consumption Norm': {
    sections: [
      { title: 'Định mức tiêu hao vật tư', fields: [
        { name: 'service', label: 'Dịch vụ', type: 'Link', linkTo: 'SC Medical Service', required: true },
        { name: 'effective_from', label: 'Hiệu lực từ', type: 'Date', required: true },
        { name: 'tolerance_pct', label: 'Dung sai cho phép (%)', type: 'Float', default: 10 },
        { name: 'version', label: 'Phiên bản', type: 'Int', readonly: true },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'effective_to', label: 'Hiệu lực đến', type: 'Date', readonly: true },
        // UX-V14-09: ô chỉ đọc trống trên form mới trông như ô chọn — chỉ hiện khi đã có giá trị
        { name: 'previous_version', label: 'Phiên bản trước', type: 'Link', linkTo: 'SC Consumption Norm', readonly: true, dependsOn: 'eval:!!doc.previous_version' },
        { name: 'copied_from', label: 'Sao chép từ', type: 'Link', linkTo: 'SC Consumption Norm', readonly: true, dependsOn: 'eval:!!doc.copied_from' },
        { name: 'basis', label: 'Căn cứ ban hành', type: 'Small Text' },
        { name: 'attachment', label: 'Quyết định / biên bản', type: 'Attach' },
      ]},
    ],
    tables: [
      { field: 'items', label: 'Vật tư cho một ca (chọn vật tư, hoặc nhóm hàng nếu được thay thế)',
        columns: [
          { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', width: '22%' },
          { name: 'item_group', label: 'Hoặc nhóm hàng', type: 'Link', linkTo: 'SC Item Group', width: '18%' },
          { name: 'qty_per_service', label: 'SL / ca', type: 'Float', required: true, width: '10%' },
          { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', width: '9%' },
          { name: 'is_optional', label: 'Tùy chọn', type: 'Check', width: '8%' },
          { name: 'suggested_qty', label: 'Gợi ý (trung vị/ca)', type: 'Float', readonly: true, width: '13%' },
          { name: 'note', label: 'Ghi chú', type: 'Data', width: '20%' },
        ] },
    ],
  },

  // F13 — Đánh giá NCC
  'SC Supplier Scorecard': {
    sections: [
      { title: 'Đánh giá nhà cung cấp', fields: [
        { name: 'supplier', label: 'Nhà cung cấp', type: 'Link', linkTo: 'SC Supplier', required: true },
        { name: 'template', label: 'Mẫu đánh giá', type: 'Link', linkTo: 'SC Supplier Scorecard Template' },
        { name: 'period_from', label: 'Từ ngày', type: 'Date', required: true },
        { name: 'period_to', label: 'Đến ngày', type: 'Date', required: true },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'receipt_count', label: 'Số phiếu nhận trong kỳ', type: 'Int', readonly: true },
      ]},
      { title: 'Kết quả', fields: [
        { name: 'total_score', label: 'Tổng điểm', type: 'Float', readonly: true },
        { name: 'grade', label: 'Xếp hạng', type: 'Data', readonly: true },
        { name: 'insufficient_data', label: 'Không đủ dữ liệu (< 3 phiếu nhận)', type: 'Check', readonly: true },
        { name: 'recommendation', label: 'Kiến nghị', type: 'Select', options: ['', 'Tiếp tục hợp tác', 'Tiếp tục, yêu cầu khắc phục', 'Đề xuất tạm ngừng', 'Không xếp hạng'] },
        { name: 'remarks', label: 'Nhận xét chung', type: 'Small Text' },
      ]},
    ],
    tables: [
      { field: 'lines', label: 'Điểm theo tiêu chí (tiêu chí tay: chọn mức 1–5)',
        columns: [
          { name: 'criterion', label: 'Tiêu chí', type: 'Data', readonly: true, width: '20%' },
          { name: 'source', label: 'Nguồn', type: 'Data', readonly: true, width: '9%' },
          { name: 'raw_value', label: 'Số liệu', type: 'Data', readonly: true, width: '22%' },
          { name: 'manual_rating', label: 'Chấm tay (1–5)', type: 'Select', options: ['', '1', '2', '3', '4', '5'], width: '11%' },
          { name: 'score', label: 'Điểm', type: 'Float', readonly: true, width: '8%' },
          { name: 'weight', label: 'Trọng số %', type: 'Float', readonly: true, width: '9%' },
          { name: 'weighted', label: 'Có trọng số', type: 'Float', readonly: true, width: '9%' },
          { name: 'note', label: 'Nhận xét', type: 'Data', width: '12%' },
        ] },
      { field: 'exclusions', label: 'Loại trừ do sự cố phía bệnh viện',
        columns: [
          { name: 'purchase_order', label: 'Đơn hàng', type: 'Link', linkTo: 'SC Purchase Order', width: '28%' },
          { name: 'purchase_receipt', label: 'Phiếu nhận', type: 'Link', linkTo: 'SC Purchase Receipt', width: '28%' },
          { name: 'reason', label: 'Lý do', type: 'Data', required: true, width: '44%' },
        ] },
    ],
  },
  'SC Supplier Scorecard Template': {
    sections: [
      { title: 'Mẫu đánh giá NCC', fields: [
        { name: 'template_name', label: 'Tên mẫu', type: 'Data', required: true },
        { name: 'is_default', label: 'Mặc định', type: 'Check' },
      ]},
    ],
    tables: [
      { field: 'criteria', label: 'Tiêu chí (tổng trọng số 100%)',
        columns: [
          { name: 'criterion', label: 'Tiêu chí', type: 'Data', required: true, width: '24%' },
          { name: 'source', label: 'Nguồn', type: 'Select', options: ['Tự động', 'Tay'], required: true, width: '12%' },
          { name: 'metric_key', label: 'Chỉ số tự động', type: 'Select', options: ['', 'on_time', 'fill_rate', 'quality', 'docs_complete'], width: '16%' },
          { name: 'weight', label: 'Trọng số %', type: 'Float', required: true, width: '12%' },
          { name: 'scoring_rule', label: 'Cách chấm', type: 'Data', width: '36%' },
        ] },
    ],
  },

  // F10 — Rà soát VEN
  // F31 — Tiêu hao theo lượt khám từ HIS: bản ghi do HIS gửi, chỉ sửa ánh xạ khi lỗi
  'SC Consumption Record': {
    sections: [
      { title: 'Lượt khám chữa bệnh', fields: [
        { name: 'his_source', label: 'Hệ thống nguồn', type: 'Link', linkTo: 'SC Integration Source', required: true },
        { name: 'his_record_id', label: 'Mã bản ghi HIS', type: 'Data', required: true },
        { name: 'encounter_id', label: 'Mã lượt KCB', type: 'Data', required: true },
        { name: 'consumed_on', label: 'Thời điểm dùng', type: 'Datetime', required: true },
        { name: 'service', label: 'Dịch vụ', type: 'Link', linkTo: 'SC Medical Service' },
        { name: 'department', label: 'Khoa', type: 'Link', linkTo: 'SC Department' },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'error_message', label: 'Lỗi', type: 'Small Text', readonly: true },
      ]},
      { title: 'Vật tư, kho', fields: [
        { name: 'his_warehouse', label: 'Kho theo HIS', type: 'Data', readonly: true },
        { name: 'warehouse', label: 'Kho trừ', type: 'Link', linkTo: 'SC Warehouse' },
        { name: 'his_item_code', label: 'Mã vật tư HIS', type: 'Data', readonly: true },
        { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item' },
        { name: 'batch_no', label: 'Lô (trống = FEFO)', type: 'Link', linkTo: 'SC Batch' },
        { name: 'batch_summary', label: 'Lô đã trừ (FEFO)', type: 'Small Text', readonly: true },  // UX-V15-04
        { name: 'qty', label: 'Số lượng', type: 'Float', required: true },
        { name: 'bhyt_paid', label: 'BHYT thanh toán', type: 'Check' },
        { name: 'bhyt_amount', label: 'Số tiền BHYT', type: 'Currency' },
        { name: 'unit_cost', label: 'Giá vốn', type: 'Currency', readonly: true },
        { name: 'cancel_posting_date', label: 'Ngày ghi đảo', type: 'Date', readonly: true },
      ]},
    ],
  },
  // F38 — Phân tích ABC, ABC-VEN (kết quả xem ở trang /abc-analysis)
  'SC ABC Analysis': {
    sections: [
      { title: 'Kỳ phân tích', fields: [
        { name: 'from_date', label: 'Từ ngày', type: 'Date', hint: 'Bỏ trống = 12 tháng gần nhất' },
        { name: 'to_date', label: 'Đến ngày', type: 'Date', default: 'today' },
        { name: 'basis', label: 'Cơ sở giá trị', type: 'Select', options: ['Giá trị xuất cho khoa', 'Giá trị tiêu hao HIS', 'Giá trị mua'], required: true, default: 'Giá trị xuất cho khoa' },
        { name: 'warehouses', label: 'Kho (bỏ trống = toàn viện)', type: 'MultiLink', linkTo: 'SC Warehouse', childField: 'warehouse' },
        { name: 'threshold_a', label: 'Ngưỡng A (% lũy kế)', type: 'Percent', default: 80 },
        { name: 'threshold_b', label: 'Ngưỡng B (% lũy kế)', type: 'Percent', default: 95 },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
      { title: 'Kết quả', fields: [
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'item_count', label: 'Số mã phát sinh', type: 'Int', readonly: true },
        { name: 'total_value', label: 'Tổng giá trị', type: 'Currency', readonly: true },
        { name: 'count_a', label: 'Số mã A', type: 'Int', readonly: true },
        { name: 'count_b', label: 'Số mã B', type: 'Int', readonly: true },
        { name: 'count_c', label: 'Số mã C', type: 'Int', readonly: true },
        { name: 'unused_count', label: 'Số mã không phát sinh', type: 'Int', readonly: true },
        { name: 'unclassified_ven_pct', label: '% giá trị chưa phân loại VEN', type: 'Percent', readonly: true },
      ]},
    ],
  },
  // F37 — Hóa chất
  'SC Chemical Incident': {
    sections: [
      { title: 'Sự cố hóa chất', fields: [
        { name: 'incident_date', label: 'Thời điểm', type: 'Datetime', required: true },
        { name: 'incident_type', label: 'Loại sự cố', type: 'Select', options: ['Tràn đổ', 'Rò rỉ', 'Phơi nhiễm', 'Cháy nổ', 'Khác'], required: true },
        { name: 'warehouse', label: 'Kho / vị trí', type: 'Link', linkTo: 'SC Warehouse' },
        { name: 'item', label: 'Hóa chất', type: 'Link', linkTo: 'SC Item', required: true },
        { name: 'batch_no', label: 'Lô', type: 'Link', linkTo: 'SC Batch' },
        { name: 'qty', label: 'Lượng liên quan', type: 'Float' },
        { name: 'status', label: 'Trạng thái', type: 'Select', options: ['Mới', 'Đang xử lý', 'Đã khắc phục'], default: 'Mới' },
        { name: 'injured_count', label: 'Số người bị ảnh hưởng', type: 'Int' },
        { name: 'reported_to', label: 'Đã báo cáo cho', type: 'Data' },
        { name: 'reported_on', label: 'Báo cáo lúc', type: 'Datetime' },
        { name: 'disposal_request', label: 'Phiếu hủy', type: 'Link', linkTo: 'SC Disposal Request' },
        { name: 'attachment', label: 'Hình ảnh / biên bản', type: 'Attach' },
      ]},
      { title: 'Diễn biến, xử lý', fields: [
        { name: 'description', label: 'Diễn biến', type: 'Text', required: true, wide: true },
        { name: 'actions', label: 'Biện pháp đã xử lý', type: 'Text', wide: true },
      ]},
    ],
  },
  'SC Chemical Regulation List': {
    sections: [
      { title: 'Danh mục hóa chất theo văn bản', fields: [
        { name: 'cas_no', label: 'Số CAS', type: 'Data', required: true },
        { name: 'chemical_name', label: 'Tên hóa chất', type: 'Data', required: true },
        { name: 'list_type', label: 'Danh mục', type: 'Select', options: ['Có điều kiện', 'Kiểm soát đặc biệt', 'Cấm', 'Phải lập kế hoạch ứng phó'], required: true },
        { name: 'legal_reference', label: 'Văn bản (số, phụ lục)', type: 'Data', required: true },
        { name: 'threshold_kg', label: 'Ngưỡng tồn trữ (kg)', type: 'Float', hint: 'Toàn viện từ ngưỡng này phải có kế hoạch phòng ngừa, ứng phó' },
        { name: 'report_required', label: 'Thuộc diện báo cáo định kỳ', type: 'Check' },
        { name: 'effective_from', label: 'Hiệu lực từ', type: 'Date' },
        { name: 'disabled', label: 'Ngừng áp dụng', type: 'Check' },
        { name: 'note', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
  },
  'SC GHS Class': {
    sections: [
      { title: 'Nhóm nguy hại GHS', fields: [
        { name: 'class_name', label: 'Tên nhóm', type: 'Data', required: true },
        { name: 'pictogram', label: 'Hình đồ', type: 'Select', options: ['', 'GHS01', 'GHS02', 'GHS03', 'GHS04', 'GHS05', 'GHS06', 'GHS07', 'GHS08', 'GHS09'] },
        { name: 'incompatible_with', label: 'Không cất chung với', type: 'MultiLink', linkTo: 'SC GHS Class', childField: 'ghs_class' },
        { name: 'description', label: 'Mô tả', type: 'Small Text' },
      ]},
    ],
  },
  // F36 — Xuất bút toán
  'SC Journal Export': {
    sections: [
      { title: 'Kỳ xuất', fields: [
        { name: 'from_date', label: 'Từ ngày', type: 'Date', required: true },
        { name: 'to_date', label: 'Đến ngày', type: 'Date', required: true },
        { name: 'regime', label: 'Chế độ kế toán', type: 'Select', options: ['TT 24/2024/TT-BTC', 'TT 99/2025/TT-BTC', 'Khác'] },
        { name: 'export_type', label: 'Loại xuất', type: 'Select', options: ['Chính thức', 'Bổ sung', 'Bản sao', 'Tạm'], default: 'Chính thức' },
        { name: 'original_export', label: 'Bản xuất gốc (bản sao)', type: 'Link', linkTo: 'SC Journal Export', dependsOn: "eval:doc.export_type === 'Bản sao'" },
        { name: 'format', label: 'Định dạng', type: 'Select', options: ['Excel', 'CSV', 'XML'], default: 'Excel', required: true },
        { name: 'grouping', label: 'Gộp', type: 'Select', options: ['Theo chứng từ', 'Tổng hợp theo ngày', 'Tổng hợp theo kỳ'], default: 'Theo chứng từ', required: true },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
      { title: 'Kết quả', fields: [
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'check_result', label: 'Kiểm tra', type: 'Small Text', readonly: true },
        { name: 'entry_count', label: 'Số bút toán', type: 'Int', readonly: true },
        { name: 'line_count', label: 'Số dòng trong file', type: 'Int', readonly: true },
        { name: 'total_debit', label: 'Tổng Nợ', type: 'Currency', readonly: true },
        { name: 'total_credit', label: 'Tổng Có', type: 'Currency', readonly: true },
        { name: 'file', label: 'File xuất', type: 'Attach', readonly: true },
        { name: 'exported_by', label: 'Người xuất', type: 'Data', readonly: true },
        { name: 'exported_on', label: 'Xuất lúc', type: 'Datetime', readonly: true },
      ]},
    ],
  },
  'SC Account Mapping': {
    sections: [
      { title: 'Ánh xạ tài khoản', fields: [
        { name: 'regime', label: 'Chế độ kế toán', type: 'Select', options: ['TT 24/2024/TT-BTC', 'TT 99/2025/TT-BTC', 'Khác'], required: true },
        { name: 'sc_account', label: 'Tài khoản SupplyCore', type: 'Link', linkTo: 'SC GL Account', required: true },
        { name: 'external_account_code', label: 'Số hiệu TK phần mềm kế toán', type: 'Data', required: true },
        { name: 'external_sub_code', label: 'Mã chi tiết (nguồn KP, MLNS)', type: 'Data' },
        { name: 'dimension_rules', label: 'Chiều phân tích (khoa:<Khoa>=<mã>)', type: 'Small Text' },
        { name: 'confirmed', label: 'KTT đã xác nhận', type: 'Check', readonly: true },
        { name: 'note', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
  },
  'SC Integration Source': {
    sections: [
      { title: 'Nguồn tích hợp', fields: [
        { name: 'source_code', label: 'Mã nguồn', type: 'Data', required: true },
        { name: 'source_name', label: 'Tên hệ thống', type: 'Data', required: true },
        { name: 'enabled', label: 'Đang bật', type: 'Check', default: 1 },
        { name: 'api_token', label: 'Token API', type: 'Password' },
        { name: 'allow_negative_stock', label: 'Cho phép tồn âm khi HIS báo dùng', type: 'Check' },
        { name: 'last_received_at', label: 'Nhận lần cuối', type: 'Datetime', readonly: true },
        { name: 'description', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
  },
  'SC VEN Review': {
    sections: [
      { title: 'Đợt rà soát VEN', fields: [
        { name: 'title', label: 'Nội dung', type: 'Data', required: true },
        { name: 'review_date', label: 'Ngày rà soát', type: 'Date', required: true, default: 'today' },
        { name: 'council', label: 'Hội đồng (thành phần)', type: 'Small Text' },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'filter_item_group', label: 'Lọc nhóm hàng', type: 'Link', linkTo: 'SC Item Group' },
        { name: 'filter_only_unclassified', label: 'Chỉ vật tư chưa phân loại', type: 'Check', default: 1 },
        { name: 'minutes', label: 'Biên bản họp hội đồng', type: 'Attach' },
        { name: 'summary', label: 'Tóm tắt thay đổi', type: 'Small Text', readonly: true },
      ]},
    ],
    tables: [
      { field: 'lines', label: 'Vật tư (V sống còn · E thiết yếu · N không thiết yếu)',
        columns: [
          { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', required: true, width: '18%' },
          { name: 'item_name', label: 'Tên', type: 'Data', readonly: true, width: '22%' },
          { name: 'current_class', label: 'Hiện tại', type: 'Data', readonly: true, width: '10%' },
          { name: 'suggested_class', label: 'Gợi ý', type: 'Data', readonly: true, width: '7%' },
          { name: 'proposed_class', label: 'Đề xuất', type: 'Select', options: ['', 'V', 'E', 'N'], width: '9%' },
          { name: 'safety_stock_days', label: 'Dự trữ (ngày)', type: 'Int', width: '10%' },
          { name: 'reason', label: 'Lý do', type: 'Data', width: '24%' },
        ] },
    ],
  },

  // F35 — Đối chiếu công nợ NCC
  'SC Supplier Reconciliation': {
    sections: [
      { title: 'Biên bản đối chiếu công nợ', fields: [
        { name: 'supplier', label: 'Nhà cung cấp', type: 'Link', linkTo: 'SC Supplier', required: true },
        { name: 'from_date', label: 'Từ ngày', type: 'Date', required: true },
        { name: 'to_date', label: 'Đến ngày', type: 'Date', required: true },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'previous_reconciliation', label: 'Biên bản kỳ trước', type: 'Link', linkTo: 'SC Supplier Reconciliation', readonly: true },
        { name: 'opening_note', label: 'Ghi chú số dư đầu kỳ', type: 'Small Text', readonly: true, dependsOn: 'eval:doc.opening_note' },
      ]},
      { title: 'Số liệu bệnh viện (sổ cái 331)', fields: [
        { name: 'opening', label: 'Số dư đầu kỳ', type: 'Currency', readonly: true },
        { name: 'purchases', label: 'Phát sinh mua', type: 'Currency', readonly: true },
        { name: 'returns', label: 'Trả hàng / giảm trừ', type: 'Currency', readonly: true },
        { name: 'payments', label: 'Đã thanh toán', type: 'Currency', readonly: true },
        { name: 'other_adjustments', label: 'Điều chỉnh khác', type: 'Currency', readonly: true },
        { name: 'closing', label: 'Số dư cuối kỳ', type: 'Currency', readonly: true },
      ]},
      { title: 'Xác nhận của nhà cung cấp', fields: [
        { name: 'supplier_closing', label: 'Số dư cuối kỳ theo NCC', type: 'Currency', readonly: true, hint: 'Nhập qua nút "Ghi số dư NCC xác nhận" hoặc NCC tự xác nhận qua link' },
        { name: 'difference', label: 'Chênh lệch (BV − NCC)', type: 'Currency', readonly: true },
        { name: 'supplier_confirm_source', label: 'Nguồn xác nhận', type: 'Data', readonly: true },
        { name: 'supplier_confirmed_on', label: 'NCC xác nhận lúc', type: 'Datetime', readonly: true },
        { name: 'supplier_note', label: 'Ý kiến NCC', type: 'Small Text', readonly: true },
        { name: 'attachment', label: 'Bản ký scan', type: 'Attach' },
        { name: 'sent_at', label: 'Gửi NCC lúc', type: 'Datetime', readonly: true },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
    tables: [
      { field: 'difference_items', label: 'Chứng từ gây chênh lệch', dependsOn: 'eval:doc.supplier_confirm_source',
        columns: [
          { name: 'reference_doctype', label: 'Loại chứng từ', type: 'Link', linkTo: 'DocType', width: '18%' },
          { name: 'reference_name', label: 'Chứng từ', type: 'Data', width: '18%' },
          { name: 'reference_no', label: 'Số chứng từ (NCC)', type: 'Data', width: '16%' },
          { name: 'amount', label: 'Số tiền chênh', type: 'Currency', required: true, width: '16%' },
          { name: 'explanation', label: 'Giải thích', type: 'Data', required: true, width: '32%' },
        ] },
    ],
  },

  // F34 — Đề nghị thanh toán
  'SC Payment Request': {
    sections: [
      { title: 'Đề nghị thanh toán', fields: [
        { name: 'request_type', label: 'Loại', type: 'Select', options: ['Thanh toán', 'Tạm ứng'], required: true, default: 'Thanh toán' },
        { name: 'supplier', label: 'Nhà cung cấp', type: 'Link', linkTo: 'SC Supplier', required: true,
          onChange: { method: 'supplycore.utils.payment_request.supplier_bank', arg: 'supplier' } },  // UX-V66-12
        { name: 'framework_contract', label: 'Hợp đồng', type: 'Link', linkTo: 'Framework Contract', hint: 'Bắt buộc khi tạm ứng hoặc khấu trừ tạm ứng' },
        { name: 'funding_source', label: 'Nguồn kinh phí', type: 'Select', options: ['NSNN', 'Quỹ BHYT', 'Nguồn thu sự nghiệp', 'Khác'], required: true },
        { name: 'request_date', label: 'Ngày lập', type: 'Date', required: true, default: 'today' },
        { name: 'advance_amount', label: 'Số tiền tạm ứng', type: 'Currency', dependsOn: "eval:doc.request_type=='Tạm ứng'" },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'remarks', label: 'Nội dung thanh toán', type: 'Small Text' },
      ]},
      { title: 'Tài khoản thụ hưởng', fields: [
        { name: 'bank_account_holder', label: 'Chủ tài khoản', type: 'Data', readonly: true },
        { name: 'bank_account_no', label: 'Số tài khoản', type: 'Data', readonly: true },
        { name: 'bank_name', label: 'Ngân hàng', type: 'Data', readonly: true },
        { name: 'bank_verified', label: 'Đã được kế toán xác nhận', type: 'Check', readonly: true, default: 0 },
      ]},
      { title: 'Số tiền', fields: [
        { name: 'total', label: 'Tổng đề nghị', type: 'Currency', readonly: true, sumOf: { table: 'invoices', field: 'amount_to_pay' } },
        { name: 'advance_deducted', label: 'Khấu trừ tạm ứng', type: 'Currency', readonly: true, sumOf: { table: 'invoices', field: 'advance_deduct' } },
        { name: 'net_total', label: 'Số tiền chi', type: 'Currency', readonly: true,
          sumOf: { table: 'invoices', field: 'amount_to_pay', minus: 'advance_deduct' } },
        { name: 'paid_amount', label: 'Đã chi', type: 'Currency', readonly: true },
        { name: 'payment_entry', label: 'Phiếu chi gần nhất', type: 'Link', linkTo: 'SC Payment Entry', readonly: true },
      ]},
    ],
    tables: [
      { field: 'invoices', label: 'Hóa đơn đề nghị thanh toán', dependsOn: "eval:doc.request_type!='Tạm ứng'",
        columns: [
          // UX-V27-07: chỉ hóa đơn đã ghi sổ, còn nợ, của NCC đang chọn; chọn xong tự điền Số HĐ, Hạn, Còn nợ
          { name: 'purchase_invoice', label: 'Hóa đơn mua', type: 'Link', linkTo: 'SC Purchase Invoice', required: true, width: '16%',
            filters: { docstatus: 1 }, scope: { supplierFromParent: 'supplier', excludeOpenRequests: true } },  // UX-R13-G3-04
          { name: 'invoice_no', label: 'Số HĐ', type: 'Data', readonly: true, width: '14%', minWidth: '10rem',  // UX-V67-07
            fetchFrom: { source: 'purchase_invoice', target_doctype: 'SC Purchase Invoice', target_field: 'supplier_invoice_no' } },
          { name: 'due_date', label: 'Hạn', type: 'Date', readonly: true, width: '11%', minWidth: '8.5rem',
            fetchFrom: { source: 'purchase_invoice', target_doctype: 'SC Purchase Invoice', target_field: 'due_date' } },
          { name: 'outstanding', label: 'Còn nợ', type: 'Currency', readonly: true, width: '14%',
            fetchFrom: { source: 'purchase_invoice', target_doctype: 'SC Purchase Invoice', target_field: 'outstanding_amount' } },
          { name: 'amount_to_pay', label: 'Đề nghị trả', type: 'Currency', required: true, width: '13%', defaultFrom: 'outstanding' },
          { name: 'advance_deduct', label: 'Khấu trừ tạm ứng', type: 'Currency', width: '11%' },
          // HDND-XS-03: giấy báo nợ cấn vào đúng hóa đơn này ("SC-PI-…: số tiền"; mặc định theo hóa đơn gốc / cùng hợp đồng)
          { name: 'sc_debit_notes', label: 'Giấy báo nợ cấn trừ', type: 'Data', width: '16%', minWidth: '12rem',
            hint: 'Mỗi giấy một mục "SC-PI-…: số tiền", cách nhau dấu chấm phẩy; bỏ trống số tiền = cấn tối đa. Chỉ giấy báo nợ của hóa đơn này / cùng hợp đồng.' },
          { name: 'sc_credit_applied', label: 'Cấn trừ GBN', type: 'Currency', readonly: true, width: '10%' },
          { name: 'paid_amount', label: 'Đã chi', type: 'Currency', readonly: true, width: '9%' },
        ] },
      { field: 'docs_checklist', label: 'Hồ sơ thanh toán (tự gom)',
        columns: [
          { name: 'doc_kind', label: 'Tài liệu', type: 'Data', readonly: true, width: '28%' },
          { name: 'reference_doctype', label: 'Loại chứng từ', type: 'Data', readonly: true, width: '22%' },
          { name: 'reference_name', label: 'Chứng từ', type: 'Data', readonly: true, width: '20%' },
          { name: 'attached', label: 'Có', type: 'Check', width: '8%' },
          { name: 'note', label: 'Ghi chú', type: 'Data', width: '22%' },
        ] },
    ],
  },

  // F33 — Hóa đơn điện tử đầu vào
  'SC E-Invoice Inbox': {
    sections: [
      { title: 'Tệp và kiểm tra', fields: [
        { name: 'xml_file', label: 'Tệp XML', type: 'Attach', required: true, readonly: true },
        { name: 'pdf_file', label: 'Bản thể hiện PDF', type: 'Attach' },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'signature_note', label: 'Chữ ký số', type: 'Small Text', readonly: true },
        { name: 'xml_sha256', label: 'SHA-256 XML gốc', type: 'Data', readonly: true },
        { name: 'parser_version', label: 'Bộ đọc', type: 'Data', readonly: true },
      ]},
      { title: 'Hóa đơn', fields: [
        { name: 'seller_name', label: 'Người bán', type: 'Data', readonly: true },
        { name: 'seller_tax_id', label: 'MST người bán', type: 'Data', readonly: true },
        { name: 'matched_supplier', label: 'NCC khớp', type: 'Link', linkTo: 'SC Supplier', readonly: true },
        { name: 'invoice_template', label: 'Ký hiệu mẫu', type: 'Data', readonly: true },
        { name: 'invoice_series', label: 'Ký hiệu', type: 'Data', readonly: true },
        { name: 'invoice_no', label: 'Số', type: 'Data', readonly: true },
        { name: 'invoice_date', label: 'Ngày', type: 'Date', readonly: true },
        { name: 'tax_authority_code', label: 'Mã cơ quan thuế', type: 'Data', readonly: true },
        { name: 'invoice_kind', label: 'Loại', type: 'Data', readonly: true },
        { name: 'original_inbox', label: 'Hóa đơn gốc', type: 'Link', linkTo: 'SC E-Invoice Inbox', readonly: true },
        { name: 'total_before_tax', label: 'Tiền trước thuế', type: 'Currency', readonly: true },
        { name: 'vat_amount', label: 'Tiền thuế', type: 'Currency', readonly: true },
        { name: 'total', label: 'Tổng thanh toán', type: 'Currency', readonly: true },
      ]},
      { title: 'Đối chiếu ba chiều', fields: [
        { name: 'issues', label: 'Chênh lệch / cảnh báo', type: 'Small Text', readonly: true, wide: true },
        { name: 'purchase_invoice', label: 'Hóa đơn mua', type: 'Link', linkTo: 'SC Purchase Invoice', readonly: true },
        { name: 'decision', label: 'Đã xử lý', type: 'Data', readonly: true },
        { name: 'decision_note', label: 'Ghi chú xử lý', type: 'Small Text', readonly: true },
      ]},
    ],
    tables: [
      { field: 'lines', label: 'Dòng hàng (chọn vật tư cho dòng chưa khớp rồi bấm Đối chiếu lại)',
        columns: [
          { name: 'line_no', label: 'STT', type: 'Int', readonly: true, width: '5%' },
          { name: 'item_name', label: 'Tên hàng trên hóa đơn', type: 'Data', readonly: true, width: '22%' },
          { name: 'qty', label: 'SL', type: 'Float', readonly: true, width: '7%' },
          { name: 'rate', label: 'Đơn giá', type: 'Currency', readonly: true, width: '10%' },
          { name: 'vat_pct', label: 'Thuế %', type: 'Float', readonly: true, width: '6%' },
          { name: 'item', label: 'Vật tư khớp', type: 'Link', linkTo: 'SC Item', width: '18%' },
          { name: 'match_status', label: 'Kết quả', type: 'Data', readonly: true, width: '10%' },
          { name: 'match_note', label: 'Ghi chú', type: 'Data', readonly: true, width: '22%' },
        ] },
      { field: 'matched_receipts', label: 'Phiếu nhận khớp', readonly: true,
        columns: [
          { name: 'purchase_receipt', label: 'Phiếu nhận', type: 'Link', linkTo: 'SC Purchase Receipt', readonly: true, width: '40%' },
          { name: 'purchase_order', label: 'Đơn mua', type: 'Link', linkTo: 'SC Purchase Order', readonly: true, width: '30%' },
          { name: 'amount', label: 'Giá trị', type: 'Currency', readonly: true, width: '30%' },
        ] },
    ],
  },
  'SC Supplier Item Alias': {
    sections: [
      { title: 'Ánh xạ tên hàng NCC → vật tư', fields: [
        { name: 'supplier', label: 'Nhà cung cấp', type: 'Link', linkTo: 'SC Supplier', required: true },
        { name: 'seller_item_code', label: 'Mã hàng NCC', type: 'Data' },
        { name: 'seller_item_name', label: 'Tên hàng NCC (chuẩn hóa)', type: 'Data', required: true },
        { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', required: true },
        { name: 'hits', label: 'Số lần dùng', type: 'Int', readonly: true },
      ]},
    ],
  },

  // F29 — Cơ số tủ trực, phiếu bù tủ
  'SC Cabinet Par Level': {
    sections: [
      { title: 'Cơ số tủ trực', fields: [
        { name: 'cabinet', label: 'Tủ trực', type: 'Link', linkTo: 'SC Warehouse', filters: { sc_is_ward_cabinet: 1 }, required: true,
          fetchFrom: { target_doctype: 'SC Warehouse', target_field: 'sc_supplying_store', into: 'supplying_store' } },
        { name: 'effective_from', label: 'Hiệu lực từ', type: 'Date', required: true },
        { name: 'department', label: 'Khoa', type: 'Link', linkTo: 'SC Department', readonly: true },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'replaced_by', label: 'Được thay bởi', type: 'Link', linkTo: 'SC Cabinet Par Level', readonly: true },
        { name: 'reason', label: 'Lý do đề nghị / điều chỉnh', type: 'Small Text' },
      ]},
    ],
    tables: [
      { field: 'items', label: 'Danh mục và cơ số', required: true,
        columns: [
          { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', required: true, width: '30%' },
          { name: 'uom', label: 'ĐVT', type: 'Data', readonly: true, width: '8%' },
          { name: 'par_qty', label: 'Cơ số', type: 'Float', required: true, width: '12%' },
          { name: 'min_qty', label: 'Tối thiểu', type: 'Float', width: '12%' },
          { name: 'max_qty', label: 'Tối đa', type: 'Float', width: '12%' },
          { name: 'note', label: 'Ghi chú', type: 'Data', width: '26%' },
        ] },
    ],
  },
  // F27 — Khóa kỳ kho (UX-V10-04: chọn loại kỳ tự điền kỳ vừa kết thúc; ô hệ thống chỉ hiện sau khi khóa)
  'SC Period Closing': {
    sections: [
      { title: 'Kỳ khóa', fields: [
        { name: 'period_type', label: 'Loại kỳ', type: 'Select', options: ['Tháng', 'Quý', 'Năm'], required: true,
          derive: [{ target: 'from_date', op: 'periodStart' }, { target: 'to_date', op: 'periodEnd' }],
          hint: 'Chọn loại kỳ: tự điền kỳ vừa kết thúc, sửa được' },
        { name: 'from_date', label: 'Từ ngày', type: 'Date', required: true },
        { name: 'to_date', label: 'Đến ngày', type: 'Date', required: true },
        { name: 'warehouses', label: 'Kho', type: 'MultiLink', linkTo: 'SC Warehouse', childField: 'warehouse',
          emptyText: 'Tất cả kho', hint: 'Để trống = khóa tất cả kho' },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
      { title: 'Khóa / mở lại', dependsOn: 'closed_by', fields: [
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'closed_by', label: 'Người khóa', type: 'Link', linkTo: 'User', readonly: true },
        { name: 'closed_on', label: 'Lúc khóa', type: 'Datetime', readonly: true },
        { name: 'reopened_by', label: 'Người mở lại', type: 'Link', linkTo: 'User', readonly: true },
        { name: 'reopened_on', label: 'Lúc mở lại', type: 'Datetime', readonly: true },
        { name: 'reopen_reason', label: 'Lý do mở lại', type: 'Small Text', readonly: true },
        { name: 'lock_log', label: 'Nhật ký khóa / mở lại', type: 'Small Text', readonly: true, wide: true },
      ]},
    ],
  },
  'SC Cabinet Replenishment': {
    sections: [
      { title: 'Phiếu bù tủ trực', fields: [
        { name: 'cabinet', label: 'Tủ trực', type: 'Link', linkTo: 'SC Warehouse', filters: { sc_is_ward_cabinet: 1 }, required: true,
          fetchFrom: { target_doctype: 'SC Warehouse', target_field: 'sc_supplying_store', into: 'supplying_store' } },
        { name: 'supplying_store', label: 'Kho cấp', type: 'Link', linkTo: 'SC Warehouse', filters: { sc_is_usable: 1, is_group: 0 }, required: true },
        { name: 'posting_date', label: 'Ngày', type: 'Date', required: true, default: 'today' },
        { name: 'mode', label: 'Hình thức', type: 'Select', options: ['Tự động', 'Tay'], required: true, default: 'Tay' },
        // UX-V8-04: không tick sẵn — đổi lô sinh thêm phiếu trả kho, người lập chủ động chọn
        { name: 'swap_near_expiry', label: 'Đổi lô sắp hết hạn (≤ 60 ngày) cùng lần bù', type: 'Check', default: 0 },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'par_level', label: 'Cơ số áp dụng', type: 'Link', linkTo: 'SC Cabinet Par Level', readonly: true },
        { name: 'linked_transfer', label: 'Phiếu chuyển kho', type: 'Link', linkTo: 'SC Transfer Request', readonly: true },
        { name: 'total_replenish_qty', label: 'Tổng SL bù', type: 'Float', readonly: true },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
    tables: [
      { field: 'items', label: 'Vật tư cần bù (SL bù = cơ số − tồn tủ)',
        hint: 'Để trống bảng rồi Lưu: hệ thống tự điền theo cơ số. Lập tay: thêm dòng, chọn vật tư có trong cơ số của tủ.',
        columns: [
          // UX-V8-02: lập tay phải chọn được vật tư (trước đây ô chỉ đọc nên không gõ được)
          { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', required: true, width: '22%' },
          { name: 'par_qty', label: 'Cơ số', type: 'Float', readonly: true, width: '8%' },
          { name: 'current_qty', label: 'Tồn tủ', type: 'Float', readonly: true, width: '8%' },
          { name: 'consumed_qty_since_last', label: 'Đã dùng', type: 'Float', readonly: true, width: '8%' },
          { name: 'replenish_qty', label: 'SL bù', type: 'Float', width: '9%' },
          { name: 'issued_qty', label: 'Đã cấp', type: 'Float', readonly: true, width: '8%' },
          { name: 'near_expiry_qty', label: 'Đổi lô', type: 'Float', readonly: true, width: '8%' },
          { name: 'note', label: 'Ghi chú', type: 'Data', width: '29%' },
        ] },
    ],
  },
  'Bin Location': {
    sections: [
      { title: 'Vị trí lưu trữ', fields: [
        { name: 'warehouse', label: 'Kho', type: 'Link', linkTo: 'SC Warehouse', required: true },
        { name: 'bin_code', label: 'Mã vị trí', type: 'Data', required: true,
          hint: 'VD: A-01-03-02 (Khu-Hàng-Kệ-Tầng)' },
        { name: 'description', label: 'Mô tả', type: 'Data' },
        { name: 'enabled', label: 'Hiệu lực', type: 'Check', default: 1 },
        { name: 'is_quarantine', label: 'Vị trí cách ly', type: 'Check',
          hint: 'Hàng QC chưa duyệt' },
      ]},
      { title: 'Sơ đồ kho (tuỳ chọn)', fields: [
        { name: 'zone', label: 'Khu', type: 'Data' },
        { name: 'aisle', label: 'Lối (hàng)', type: 'Data' },
        { name: 'rack', label: 'Giá', type: 'Data' },
        { name: 'shelf', label: 'Kệ', type: 'Data' },
        { name: 'level', label: 'Tầng', type: 'Data' },
      ]},
      { title: 'Sức chứa & sử dụng', fields: [
        { name: 'capacity_qty', label: 'Sức chứa', type: 'Float' },
        { name: 'capacity_uom', label: 'ĐVT sức chứa', type: 'Link', linkTo: 'SC UOM' },
        { name: 'current_qty', label: 'Hiện đang chứa', type: 'Float', readonly: true,
          hint: 'Tự cập nhật theo sổ kho khi xếp hàng lên kệ' },
        { name: 'occupancy_pct', label: 'Tỷ lệ đầy (%)', type: 'Percent', readonly: true },
        { name: 'status', label: 'Trạng thái', type: 'Select',
          options: [
            { value: 'Empty', label: 'Trống' },
            { value: 'In Use', label: 'Đang dùng' },
            { value: 'Full', label: 'Đầy' },
          ], default: 'Empty' },
      ]},
      { title: 'Điều kiện bảo quản', fields: [
        { name: 'temperature_controlled', label: 'Kiểm soát nhiệt độ', type: 'Check' },
        { name: 'min_temperature', label: 'Nhiệt độ tối thiểu (°C)', type: 'Float',
          dependOn: 'temperature_controlled' },
        { name: 'max_temperature', label: 'Nhiệt độ tối đa (°C)', type: 'Float',
          dependOn: 'temperature_controlled' },
      ]},
      { title: 'Khác', fields: [
        { name: 'barcode', label: 'Mã vạch', type: 'Data' },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
  },
  'SC Department': {
    sections: [
      { title: 'Khoa phòng', fields: [
        { name: 'department_name', label: 'Tên khoa', type: 'Data', required: true },
        { name: 'department_code', label: 'Mã khoa', type: 'Data' },
        { name: 'department_type', label: 'Loại', type: 'Select',
          options: [
            { value: 'Clinical', label: 'Lâm sàng' },
            { value: 'Surgical', label: 'Phẫu thuật' },
            { value: 'Lab', label: 'Xét nghiệm' },
            { value: 'Pharmacy', label: 'Dược' },
            { value: 'Admin', label: 'Hành chính' },
            { value: 'Other', label: 'Khác' },
          ] },
        { name: 'head_user', label: 'Trưởng khoa', type: 'Link', linkTo: 'User' },
        { name: 'disabled', label: 'Vô hiệu hoá', type: 'Check' },
      ]},
      { title: 'Ngân sách vật tư (F32)', fields: [
        { name: 'sc_cost_center_code', label: 'Mã trung tâm chi phí', type: 'Data' },
        { name: 'sc_budget_basis', label: 'Cách lập ngân sách', type: 'Select', options: ['Cố định', '% doanh thu'], default: 'Cố định' },
        { name: 'monthly_dispensing_quota', label: 'Ngân sách vật tư / tháng', type: 'Currency',
          hint: 'Báo cáo R-05, cảnh báo 90% / 100%; đồng thời là hạn mức chặn phiếu lĩnh' },
        { name: 'sc_budget_revenue_pct', label: 'Ngân sách = % doanh thu BHYT', type: 'Float', dependsOn: "eval:doc.sc_budget_basis=='% doanh thu'" },
      ]},
    ],
  },
  'SC Patient': {
    sections: [
      // UX-V15-03 (F31-BR01): không nhập / hiện họ tên, ngày sinh, điện thoại, địa chỉ, số thẻ BHYT
      { title: 'Thông tin BN', fields: [
        { name: 'patient_id', label: 'Mã BN', type: 'Data', required: true },
      ]},
      { title: 'BHYT', fields: [
        { name: 'bhyt_type', label: 'Loại BHYT', type: 'Select',
          options: ['Đúng tuyến', 'Trái tuyến', 'Không có BHYT'] },
        { name: 'bhyt_payment_rate', label: 'Tỷ lệ BHYT (%)', type: 'Percent', default: 80 },
        { name: 'bhyt_valid_to', label: 'Thẻ BHYT hết hạn', type: 'Date' },
      ]},
      { title: 'Nhập viện', fields: [
        { name: 'current_department', label: 'Khoa hiện tại', type: 'Link', linkTo: 'SC Department' },
        { name: 'current_bed', label: 'Giường', type: 'Data' },
        { name: 'admission_date', label: 'Ngày nhập viện', type: 'Date' },
        { name: 'discharge_date', label: 'Ngày xuất viện', type: 'Date' },
      ]},
    ],
  },
  'SC BHYT Code Config': {
    sections: [
      { title: 'Mã BHYT', fields: [
        { name: 'bhyt_code', label: 'Mã BHYT', type: 'Data', required: true },
        { name: 'bhyt_name', label: 'Tên BHYT', type: 'Data', required: true },
        { name: 'bhyt_group', label: 'Nhóm BHYT', type: 'Select',
          options: ['N01', 'N02', 'N03', 'N04', 'N05', 'N06', 'N07', 'N08', 'N09'] },
        { name: 'payment_rate', label: 'Tỷ lệ thanh toán (%)', type: 'Percent', required: true, default: 80 },
        { name: 'ceiling_price', label: 'Giá trần', type: 'Currency' },
      ]},
      { title: 'Phạm vi áp dụng', fields: [
        { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item' },
        { name: 'item_group', label: 'Nhóm vật tư', type: 'Link', linkTo: 'SC Item Group' },
        { name: 'effective_from', label: 'Hiệu lực từ', type: 'Date', required: true, default: 'today' },
        { name: 'effective_to', label: 'Hết hiệu lực', type: 'Date', hint: 'Để trống = chưa kết thúc' },
        { name: 'is_active', label: 'Đang áp dụng', type: 'Check', default: 1 },
      ]},
    ],
  },
  'SC GL Account': {
    sections: [
      { title: 'Tài khoản kế toán', fields: [
        { name: 'account_code', label: 'Số tài khoản (VAS)', type: 'Data', required: true,
          hint: 'VD: 152, 331, 642, 1121, 1331' },
        { name: 'account_name', label: 'Tên tài khoản', type: 'Data', required: true },
        { name: 'account_type', label: 'Loại TK', type: 'Select',
          options: [
            { value: 'Asset', label: 'Tài sản' },
            { value: 'Liability', label: 'Nợ phải trả' },
            { value: 'Equity', label: 'Vốn chủ sở hữu' },
            { value: 'Revenue', label: 'Doanh thu' },
            { value: 'Expense', label: 'Chi phí' },
          ] },
        { name: 'parent_account', label: 'TK cha', type: 'Link', linkTo: 'SC GL Account' },
        { name: 'is_group', label: 'Là nhóm', type: 'Check' },
        { name: 'disabled', label: 'Vô hiệu hoá', type: 'Check' },
      ]},
    ],
  },

  // ============================================================
  // M1 Contract
  // ============================================================
  'Framework Contract': {
    sections: [
      { title: 'Thông tin chung', fields: [
        { name: 'supplier', label: 'Nhà cung cấp', type: 'Link', linkTo: 'SC Supplier', required: true },
        { name: 'contract_number', label: 'Tên / Số hợp đồng', type: 'Data', required: true,
          hint: 'Tên hoặc số hợp đồng (vd: HĐ-2026-NCC-A001)' },
        { name: 'contract_date', label: 'Ngày ký', type: 'Date', required: true,
          hint: 'Chọn ngày ký → tự điền Hiệu lực từ = ngày ký, Hết hạn = +1 năm (vẫn sửa được)',
          derive: [{ target: 'valid_from', op: 'copy' }, { target: 'valid_to', op: 'plus1year' }] },
        { name: 'valid_from', label: 'Hiệu lực từ', type: 'Date', required: true },
        { name: 'valid_to', label: 'Hết hạn', type: 'Date', required: true },
      ]},
      { title: 'Giá trị', fields: [
        { name: 'total_value', label: 'Tổng giá trị (VND)', type: 'Currency', readonly: true,
          hint: 'Tự động tính = Σ thành tiền các dòng vật tư bên dưới (hạn mức gốc — không gồm mặt hàng thêm theo phụ lục)' },
        // FC-OPT-ADD: trần mua thêm theo % tùy chọn; giá trị mặt hàng thêm theo phụ lục (ngoài hạn mức gốc)
        { name: 'option_max_value', label: 'Giá trị mua thêm tối đa (tùy chọn %)', type: 'Currency', readonly: true,
          hint: 'Σ (SL mua thêm tối đa × đơn giá) các dòng có "Mua thêm tối đa %"' },
        { name: 'amendment_added_value', label: 'Giá trị bổ sung theo phụ lục', type: 'Currency', readonly: true,
          hint: 'Mặt hàng thêm bằng phụ lục "Thêm mặt hàng" — không tính vào / không bị chặn bởi hạn mức gốc',
          showWhen: (d) => Number(d.amendment_added_value) > 0 },
        { name: 'payment_terms', label: 'Điều khoản thanh toán', type: 'Data' },
        { name: 'delivery_terms', label: 'Điều khoản giao hàng', type: 'Small Text' },
      ]},
      { title: 'Kết quả trúng thầu và bảo đảm', fields: [
        { name: 'award_decision', label: 'Quyết định kết quả LCNT', type: 'Link', linkTo: 'SC Award Decision', readonly: true },
        { name: 'award_decision_no', label: 'Số QĐ trúng thầu', type: 'Data' },
        { name: 'award_decision_date', label: 'Ngày QĐ trúng thầu', type: 'Date' },
        { name: 'is_central_procurement', label: 'Hợp đồng mua sắm tập trung', type: 'Check' },
        { name: 'performance_bond_amount', label: 'Bảo đảm thực hiện HĐ', type: 'Currency',
          hint: 'Bắt buộc với hợp đồng theo kết quả trúng thầu (cùng số HĐ, ngày ký, bản scan) trước khi trình duyệt' },
        { name: 'performance_bond_bank', label: 'Ngân hàng bảo lãnh', type: 'Data' },
        { name: 'performance_bond_expiry', label: 'Hạn bảo lãnh', type: 'Date' },
        { name: 'contract_type', label: 'Loại hợp đồng', type: 'Select', options: ['', 'Trọn gói', 'Theo đơn giá cố định', 'Theo đơn giá điều chỉnh'] },
        { name: 'liquidated_on', label: 'Ngày thanh lý', type: 'Date', readonly: true },
      ]},
      { title: 'Tệp đính kèm & người tạo', fields: [
        { name: 'attachments', label: 'Tài liệu hợp đồng (1 hoặc nhiều tệp)', type: 'AttachMultiple',
          hint: 'Có thể chọn nhiều tệp cùng lúc hoặc thêm dần (PDF/ảnh/Word)' },
        { name: 'owner', label: 'Người tạo', type: 'Data', readonly: true,
          hint: 'Tự động ghi user tạo HĐ — không sửa được' },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
        // UX-V31-Q3: bắt buộc khi có vật tư ngoài nhóm hàng NCC được duyệt
        { name: 'out_of_group_reason', label: 'Lý do ngoại lệ nhóm hàng', type: 'Small Text',
          hint: 'Chỉ nhập khi hợp đồng có vật tư ngoài nhóm hàng NCC được duyệt — Trưởng phòng VT xem xét khi duyệt' },
      ]},
    ],
    items: {
      field: 'items', label: 'Danh mục vật tư',
      columns: [
        { name: 'item_code', label: 'Mã VT', type: 'Link', linkTo: 'SC Item', required: true, width: '16%' },
        // UX-V14-03: thông tin trúng thầu sang hợp đồng
        { name: 'trade_name', label: 'Tên thương mại', type: 'Data', width: '13%' },
        { name: 'brand', label: 'Hãng', type: 'Data', width: '8%' },
        { name: 'origin', label: 'Nước SX', type: 'Data', width: '7%' },
        { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', required: true, width: '7%',
          scope: { itemField: 'item_code' },
          fetchFrom: { source: 'item_code', target_doctype: 'SC Item', target_field: 'uom' } },
        { name: 'contract_qty', label: 'SL HĐ', type: 'Float', required: true, width: '8%' },
        { name: 'option_pct', label: 'Mua thêm tối đa %', type: 'Percent', width: '7%' },
        // FC-OPT-ADD: gõ % thấy ngay SL mua thêm tương ứng (≈ SL HĐ × %); hợp đồng đã ký: số máy chủ tính sau phụ lục
        { name: 'option_cap_qty', label: '≈ SL mua thêm', type: 'Float', readonly: true, width: '6%',
          compute: { from: ['contract_qty', 'option_pct'], op: 'pct' }, storedWhen: (r, d) => d.docstatus === 1 },
        { name: 'unit_price', label: 'Đơn giá', type: 'Currency', required: true, width: '11%' },
        { name: 'vat_pct', label: 'VAT %', type: 'Percent', width: '5%', detail: true },
        { name: 'total_amount', label: 'Thành tiền', type: 'Currency', readonly: true, width: '13%',
          compute: { from: ['contract_qty', 'unit_price'], op: 'mul' } },
        // F39: các cỡ (mã vật tư) dùng chung khối lượng dòng — khai ở bảng "Cỡ của dòng hợp đồng"
        { name: 'sizes_summary', label: 'Các cỡ', type: 'Data', readonly: true, detail: true },
        { name: 'option_qty_used', label: 'SL mua thêm đã dùng', type: 'Float', readonly: true, detail: true },  // FC-OPT-ADD
        { name: 'option_remaining_qty', label: 'SL mua thêm còn được', type: 'Float', readonly: true, detail: true },
        { name: 'added_by_amendment', label: 'Thêm theo phụ lục (ngoài hạn mức gốc)', type: 'Check', readonly: true, detail: true },
        { name: 'source_amendment', label: 'Phụ lục thêm mặt hàng', type: 'Link', linkTo: 'SC Contract Amendment', readonly: true, detail: true },
      ],
    },
    // F16: lịch sử giá theo phụ lục (giá tra cho PO theo ngày đặt)
    tables: [
      // F39: vật tư nhiều cỡ — mỗi cỡ một mã, cùng ĐVT / nhóm hàng với mã của dòng; khối lượng, đơn giá, VAT khai ở dòng
      { field: 'item_sizes', label: 'Cỡ của dòng hợp đồng (dùng chung khối lượng)',
        hint: 'Mỗi cỡ một mã vật tư. "Dòng HĐ" = số thứ tự dòng ở Danh mục vật tư. Hợp đồng đã ký: thêm cỡ bằng phụ lục "Thêm cỡ". '
          + 'Chưa có mã cỡ: bấm "Tạo mã cỡ cho dòng" (kế thừa nhóm hàng, ĐVT, hãng, xuất xứ).',
        columns: [
          { name: 'row_ref', label: 'Dòng HĐ (STT)', type: 'Data', required: true, width: '10%' },
          { name: 'row_item', label: 'Mã gốc của dòng', type: 'Data', readonly: true, width: '16%' },
          { name: 'item_code', label: 'Mã cỡ', type: 'Link', linkTo: 'SC Item', required: true, width: '20%' },
          { name: 'item_name', label: 'Tên mã cỡ', type: 'Data', readonly: true, width: '20%' },
          { name: 'size_label', label: 'Cỡ', type: 'Data', width: '8%' },
          { name: 'mfr_code', label: 'Mã hãng', type: 'Data', width: '12%' },
          { name: 'reg_no', label: 'Số lưu hành', type: 'Data', width: '14%' },
        ] },
      { field: 'rate_history', label: 'Lịch sử giá (theo phụ lục)', readonly: true,
        columns: [
          { name: 'item_code', label: 'Vật tư', type: 'Data', readonly: true, width: '30%' },
          { name: 'rate', label: 'Đơn giá', type: 'Currency', readonly: true, width: '18%' },
          { name: 'valid_from', label: 'Từ ngày', type: 'Date', readonly: true, width: '17%' },
          { name: 'valid_to', label: 'Đến ngày', type: 'Date', readonly: true, width: '17%' },
          { name: 'amendment', label: 'Phụ lục', type: 'Link', linkTo: 'SC Contract Amendment', readonly: true, width: '18%' },
        ] },
    ],
  },

  // ============================================================
  // M2 Planning
  // ============================================================
  'SC Material Request': {
    sections: [
      { title: 'Thông tin chung', fields: [
        { name: 'request_type', label: 'Loại', type: 'Select', required: true,
          options: [
            { value: 'Purchase', label: 'Mua hàng' },
            { value: 'Material Transfer', label: 'Chuyển kho' },
            { value: 'Material Issue', label: 'Xuất kho' },
          ], default: 'Purchase' },
        { name: 'transaction_date', label: 'Ngày tạo', type: 'Date', required: true, default: 'today' },
        { name: 'schedule_date', label: 'Ngày cần', type: 'Date', required: true, warnPastDate: true },
        { name: 'warehouse', label: 'Kho nhận', type: 'Link', linkTo: 'SC Warehouse', filters: { sc_is_usable: 1, is_group: 0 }, required: true },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
    items: {
      field: 'items', label: 'Chi tiết',
      bulkActions: [
        { label: 'Áp dụng Ngày cần cho tất cả dòng', variant: 'primary',
          setFromParent: { schedule_date: 'schedule_date' } },
      ],
      columns: [
        { name: 'item', label: 'Mã VT', type: 'Link', linkTo: 'SC Item', required: true, width: '22%' },
        { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', required: true, width: '10%',
          scope: { itemField: 'item' },
          fetchFrom: { source: 'item', target_doctype: 'SC Item', target_field: 'uom' } },
        { name: 'qty', label: 'SL', type: 'Float', required: true, width: '12%' },
        { name: 'framework_contract', label: 'HĐ khung', type: 'Link', linkTo: 'Framework Contract', width: '18%',
          filters: { docstatus: 1, status: 'Active', valid_today: 1 },  // HDND-B-07
          scope: { itemField: 'item' } },
        { name: 'estimated_unit_cost', label: 'Đơn giá ƯT', type: 'Currency', width: '18%' },
        // F39: mã cỡ → dòng hợp đồng; "Còn lại chung" của dòng (mọi cỡ dùng chung), tính khi lưu
        { name: 'sc_fc_remaining', label: 'Còn lại chung', type: 'Float', readonly: true, width: '9%',
          hint: 'Khối lượng hợp đồng còn lại của cả dòng (mọi cỡ dùng chung) — cập nhật khi lưu' },
        { name: 'sc_size_label', label: 'Cỡ', type: 'Data', readonly: true, detail: true },
        { name: 'schedule_date', label: 'Ngày cần', type: 'Date', width: '15%',
          inheritFrom: 'schedule_date', warnPastDate: true },
      ],
    },
  },

  'SC Purchase Order': {
    sections: [
      { title: 'Thông tin chung', fields: [
        { name: 'supplier', label: 'NCC', type: 'Link', linkTo: 'SC Supplier', required: true, filters: { sc_supplier_status: 'Đã duyệt' },
          readonlyWhenSet: 'framework_contract',
          hint: 'Khi đã chọn HĐ khung, NCC bị khoá theo hợp đồng — bấm "Đặt lại" để chọn NCC khác' },
        { name: 'transaction_date', label: 'Ngày PO', type: 'Date', required: true, default: 'today' },
        { name: 'schedule_date', label: 'Ngày giao DK', type: 'Date', required: true },
        { name: 'to_warehouse', label: 'Kho nhận', type: 'Link', linkTo: 'SC Warehouse', filters: { sc_is_usable: 1, is_group: 0 },
          hint: 'Áp cho mọi dòng chưa chọn kho; sửa riêng từng dòng nếu cần' },
        { name: 'framework_contract', label: 'HĐ khung', type: 'Link', linkTo: 'Framework Contract',
          filters: { docstatus: 1, status: 'Active', valid_today: 1 },  // HDND-B-07: chỉ hợp đồng Active còn hiệu lực
          readonlyWhenSet: 'framework_contract', scope: { itemsTable: 'items', itemKey: 'item' },  // UX-V22-02
          fetchFrom: { target_doctype: 'Framework Contract', target_field: 'supplier' },
          hint: 'Chọn HĐ khung sẽ tự điền & khoá NCC. Bấm "Đặt lại" để chọn HĐ khung khác' },
        { name: 'delivery_terms', label: 'Điều khoản giao', type: 'Small Text' },
      ]},
      { title: 'Tài liệu đính kèm', fields: [
        { name: 'attachments', label: 'Tệp đính kèm (1 hoặc nhiều)', type: 'AttachMultiple',
          hint: 'Báo giá, HĐ scan, phê duyệt…' },
      ]},
      // F19: gửi đơn và phản hồi của NCC (qua link xác nhận hoặc MH nhập thay)
      { title: 'Gửi đơn và phản hồi NCC', dependsOn: 'eval:doc.docstatus === 1 && !!(doc.sent_to_supplier_at || doc.sc_sent_to)', fields: [
        { name: 'sc_sent_to', label: 'Đã gửi tới', type: 'Data', readonly: true },
        { name: 'sent_to_supplier_at', label: 'Gửi lúc', type: 'Datetime', readonly: true },
        { name: 'sc_supplier_ack', label: 'Phản hồi NCC', type: 'Data', readonly: true },
        { name: 'sc_ack_on', label: 'Phản hồi lúc', type: 'Datetime', readonly: true },
        { name: 'sc_ack_source', label: 'Nguồn phản hồi', type: 'Data', readonly: true },
        { name: 'sc_promised_date', label: 'NCC hẹn giao', type: 'Date', readonly: true },
        { name: 'sc_ack_token_expires', label: 'Link xác nhận hết hạn', type: 'Datetime', readonly: true },
        { name: 'sc_ack_note', label: 'Ghi chú NCC', type: 'Small Text', readonly: true },
      ]},
    ],
    tables: [
      { field: 'sc_mr_links', label: 'Yêu cầu vật tư đã gộp vào đơn', readonly: true,
        columns: [
          { name: 'material_request', label: 'Yêu cầu vật tư', type: 'Link', linkTo: 'SC Material Request', readonly: true, width: '30%' },
          { name: 'item', label: 'Vật tư', type: 'Data', readonly: true, width: '30%' },
          { name: 'qty', label: 'SL', type: 'Float', readonly: true, width: '20%' },
          { name: 'released_qty', label: 'Đã trả lại', type: 'Float', readonly: true, width: '20%' },
        ] },
    ],
    items: {
      field: 'items', label: 'Chi tiết',
      // UX-U01: lưới chỉ giữ cột cần nhập; nguồn, báo giá, hợp đồng, tùy chọn, lý do khẩn cấp nằm ở chi tiết dòng
      detailOpen: (r) => (!!r.sc_source_type && r.sc_source_type !== 'Hợp đồng') || !r.warehouse,
      columns: [
        { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', required: true, width: '32%', minWidth: '11rem',
          scope: { contractField: 'framework_contract' } },  // UX-V14-09
        { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', required: true, width: '9%', minWidth: '7rem',
          scope: { itemField: 'item' },
          fetchFrom: { source: 'item', target_doctype: 'SC Item', target_field: 'uom' } },
        { name: 'qty', label: 'SL', type: 'Float', required: true, width: '9%', minWidth: '6.5rem',
          warnWhen: (r) => (r.sc_fc_item && r.sc_remaining_before != null && r.sc_remaining_before !== '' && Number(r.qty) > Number(r.sc_remaining_before) /* UX-R5-G1-03: chỉ dòng có HĐ khung */
            ? `Vượt còn lại chung của dòng HĐ (${Number(r.sc_remaining_before).toLocaleString('vi-VN')})` : '') },
        // F39: dòng hợp đồng nhiều cỡ — các cỡ trên đơn trừ chung một khối lượng
        { name: 'sc_remaining_before', label: 'Còn lại chung', type: 'Float', width: '8%', readonly: true },
        { name: 'sc_size_label', label: 'Cỡ (dòng HĐ nhiều cỡ)', type: 'Data', readonly: true, detail: true },
        // F17: đơn giá khóa theo hợp đồng / báo giá (AC03)
        // UX-V14-09: đơn theo hợp đồng / báo giá — máy chủ điền giá nguồn, không bắt nhập
        { name: 'rate', label: 'Đơn giá', type: 'Currency', required: true, width: '12%',
          requiredWhen: (r, d) => r.sc_source_type === 'Khẩn cấp' || !(r.sc_framework_contract || r.sc_supplier_quotation || d?.framework_contract),
          readonly: (r) => r.sc_source_type !== 'Khẩn cấp' && !!(r.sc_framework_contract || r.sc_supplier_quotation) },
        { name: 'amount', label: 'Thành tiền', type: 'Currency', width: '12%', readonly: true,
          compute: { from: ['qty', 'rate'], op: 'mul' } },
        { name: 'warehouse', label: 'Kho nhận của dòng', type: 'Link', linkTo: 'SC Warehouse', required: true, detail: true,
          filters: { sc_is_usable: 1, is_group: 0 }, fillFromParent: 'to_warehouse' },
        { name: 'sc_source_type', label: 'Nguồn', type: 'Select', default: 'Hợp đồng', detail: true,
          options: ['Hợp đồng', 'Báo giá', 'Khẩn cấp'] },
        { name: 'sc_framework_contract', label: 'Hợp đồng', type: 'Link', linkTo: 'Framework Contract', readonly: true, detail: true },
        { name: 'sc_supplier_quotation', label: 'Báo giá', type: 'Link', linkTo: 'SC Supplier Quotation', detail: true,
          scope: { approvedQuotationOf: 'supplier' },  // UX-V45-05
          readonly: (r) => r.sc_source_type !== 'Báo giá' },
        { name: 'sc_use_option', label: 'Mua thêm theo tùy chọn HĐ', type: 'Check', detail: true },
        { name: 'sc_emergency_reason', label: 'Lý do khẩn cấp', type: 'Data', detail: true,
          readonly: (r) => r.sc_source_type !== 'Khẩn cấp' },
        // F19: chỉ có ý nghĩa sau khi đơn đã gửi NCC
        { name: 'sc_confirmed_qty', label: 'NCC xác nhận', type: 'Float', readonly: true, detail: true, showWhen: (d) => d.docstatus === 1 },
        { name: 'sc_promised_date', label: 'NCC hẹn', type: 'Date', readonly: true, detail: true, showWhen: (d) => d.docstatus === 1 },
      ],
    },
  },

  // ============================================================
  // M3 Receiving
  // ============================================================
  'SC Purchase Receipt': {
    sections: [
      // UX-S02: phiếu trả NCC (is_return) dùng nhãn theo nghĩa trả hàng
      { title: 'Thông tin nhập kho', returnTitle: 'Thông tin trả hàng', fields: [
        { name: 'supplier', label: 'NCC', type: 'Link', linkTo: 'SC Supplier', required: true },
        { name: 'purchase_order', label: 'PO tham chiếu', type: 'Link', linkTo: 'SC Purchase Order' },
        // UX-V10-06: lời nhắc "nhập Lý do không có PO" phải có ô để nhập
        { name: 'no_po_reason', label: 'Lý do không có đơn mua', type: 'Small Text', dependsOn: 'eval:!doc.purchase_order && !doc.is_return',
          hint: 'Mua khẩn cấp, mẫu thử… — bắt buộc khi ghi nhập kho không có đơn mua' },
        { name: 'return_against', label: 'Trả theo phiếu nhập', type: 'Link', linkTo: 'SC Purchase Receipt', readonly: true, dependOn: 'is_return',
          hint: 'Lập phiếu trả bằng nút "Lập phiếu trả NCC" trên phiếu nhập gốc — tự điền lô, kho, đơn giá' },
        { name: 'posting_date', label: 'Ngày nhập', returnLabel: 'Ngày trả', type: 'Date', required: true, default: 'today' },
        { name: 'to_warehouse', label: 'Kho đích', returnLabel: 'Kho xuất trả', type: 'Link', linkTo: 'SC Warehouse', required: true },
        { name: 'is_return', label: 'Phiếu trả NCC', type: 'Check' },
        { name: 'return_reason', label: 'Lý do trả', type: 'Small Text', dependOn: 'is_return' },
        { name: 'qc_required', label: 'Cần KCS', type: 'Check', default: 1, dependsOn: 'eval:!doc.is_return' },  // UX-V35-16
        // UX-V26-04: ô được nhắc trong thông báo nhận vượt
        { name: 'over_receipt_acknowledged', label: 'Xác nhận nhận vượt số lượng đơn', type: 'Check', dependsOn: 'eval:doc.has_over_receipt',
          hint: 'Chỉ Trưởng phòng VT / Trưởng khoa Dược' },
      ]},
      { title: 'Tài liệu đính kèm', fields: [
        { name: 'attachments', label: 'Tệp đính kèm (1 hoặc nhiều)', type: 'AttachMultiple',
          hint: 'Phiếu xuất kho NCC, biên bản giao nhận…' },
      ]},
    ],
    items: {
      field: 'items', label: 'Chi tiết',
      columns: [
        { name: 'item', label: 'Mã VT', type: 'Link', linkTo: 'SC Item', required: true, width: '20%' },
        { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', required: true, width: '10%',
          scope: { itemField: 'item' },
          fetchFrom: { source: 'item', target_doctype: 'SC Item', target_field: 'uom' } },
        { name: 'qty', label: 'SL nhận', returnLabel: 'SL trả', type: 'Float', required: true, width: '12%' },
        // UX-V26-01: phiếu theo đơn mua — đơn giá lấy từ đơn, không sửa
        { name: 'rate', label: 'Đơn giá', type: 'Currency', width: '15%', readonly: (r, d) => !!d?.purchase_order && !d?.is_return },
        { name: 'warehouse', label: 'Kho', returnLabel: 'Kho xuất', type: 'Link', linkTo: 'SC Warehouse', width: '15%', filters: { sc_is_usable: 1, is_group: 0 } },
        { name: 'supplier_batch_no', label: 'Số lô NCC', type: 'Data', width: '13%' },
        // UX-V35-01: phiếu trả chọn lô nội bộ (lô đang tồn) — phiếu nhập thì lô tự sinh khi ghi sổ
        { name: 'batch_no', label: 'Lô', type: 'Link', linkTo: 'SC Batch', width: '14%', scope: { itemField: 'item' },
          readonlyWhen: (r, p) => !p?.is_return },
        { name: 'expiry_date', label: 'Hạn dùng *', returnLabel: 'Hạn dùng', type: 'Date', width: '15%' },  // UX-V26-05
      ],
    },
  },

  // F26 — Đợt kiểm kê theo hội đồng
  'SC Stock Count Campaign': {
    sections: [
      { title: 'Đợt kiểm kê', fields: [
        { name: 'title', label: 'Tên đợt', type: 'Data', required: true },
        { name: 'campaign_type', label: 'Loại', type: 'Select', options: ['Định kỳ', 'Đột xuất', 'Cuối năm', 'Luân phiên'], required: true, default: 'Định kỳ' },
        { name: 'warehouses', label: 'Kho kiểm kê', type: 'MultiLink', linkTo: 'SC Warehouse', childField: 'warehouse', required: true },
        { name: 'item_group', label: 'Chỉ nhóm vật tư', type: 'Link', linkTo: 'SC Item Group' },
        { name: 'council', label: 'Hội đồng kiểm kê', type: 'Link', linkTo: 'SC Council', filters: { council_type: 'Kiểm kê', docstatus: 1 } },
        { name: 'blind_count', label: 'Đếm mù (không hiện tồn sổ)', type: 'Check', default: 1 },
        { name: 'freeze_transactions', label: 'Khóa giao dịch kho khi đếm', type: 'Check', default: 1,
          hint: 'Bỏ chọn cho kho cấp cứu: tồn sổ sẽ cộng/trừ giao dịch phát sinh sau thời điểm chốt' },
        { name: 'recount_threshold_pct', label: 'Chênh quá (%) thì đếm lại', type: 'Float', default: 2 },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'cutoff_time', label: 'Thời điểm chốt sổ', type: 'Datetime', readonly: true },
      ]},
      { title: 'Tiến độ và kết quả', fields: [
        { name: 'counted_lines', label: 'Đã đếm', type: 'Int', readonly: true },
        { name: 'total_lines', label: 'Tổng dòng', type: 'Int', readonly: true },
        { name: 'recount_lines', label: 'Dòng chờ đếm lại', type: 'Int', readonly: true },
        // UX-V48-03: chênh lệch chỉ có sau khi chốt đếm — trước đó (nhất là đếm mù) ẩn, khỏi hiểu nhầm "0 chênh lệch"
        { name: 'diff_lines', label: 'Dòng chênh lệch', type: 'Int', readonly: true, dependsOn: "eval:['Chờ ký biên bản', 'Chờ duyệt xử lý', 'Hoàn tất'].includes(doc.status)" },
        { name: 'surplus_value', label: 'Giá trị thừa', type: 'Currency', readonly: true, dependsOn: "eval:['Chờ ký biên bản', 'Chờ duyệt xử lý', 'Hoàn tất'].includes(doc.status)" },
        { name: 'shortage_value', label: 'Giá trị thiếu', type: 'Currency', readonly: true, dependsOn: "eval:['Chờ ký biên bản', 'Chờ duyệt xử lý', 'Hoàn tất'].includes(doc.status)" },
        { name: 'signed_by', label: 'Ký biên bản', type: 'Link', linkTo: 'User', readonly: true },
      ]},
    ],
    tables: [
      { field: 'sheets', label: 'Phiếu đếm theo kho', readonly: true,
        columns: [
          { name: 'sheet', label: 'Phiếu đếm', type: 'Link', linkTo: 'SC Inventory Count Sheet', readonly: true, width: '25%' },
          { name: 'warehouse', label: 'Kho', type: 'Data', readonly: true, width: '25%' },
          { name: 'counted_lines', label: 'Đã đếm', type: 'Int', readonly: true, width: '10%' },
          { name: 'total_lines', label: 'Số dòng', type: 'Int', readonly: true, width: '10%' },
          { name: 'recount_lines', label: 'Chờ đếm lại', type: 'Int', readonly: true, width: '10%' },  // UX-V47-10
          { name: 'stock_reconciliation', label: 'Phiếu điều chỉnh', type: 'Link', linkTo: 'SC Stock Reconciliation', readonly: true, width: '20%' },
        ] },
    ],
  },

  // F25 — Nhiệt độ, độ ẩm
  'SC Monitoring Point': {
    sections: [
      { title: 'Điểm đo', fields: [
        { name: 'point_name', label: 'Tên điểm đo', type: 'Data', required: true },
        { name: 'warehouse', label: 'Kho', type: 'Link', linkTo: 'SC Warehouse', required: true },
        { name: 'bin_location', label: 'Vị trí / tủ', type: 'Link', linkTo: 'Bin Location' },
        { name: 'point_type', label: 'Loại', type: 'Select', options: ['Kho', 'Tủ lạnh 2–8 °C', 'Tủ âm', 'Khác'], required: true, default: 'Kho',
          hint: 'Để trống ngưỡng → lấy mặc định theo loại (tủ lạnh 2–8 °C, tủ âm −25…−15 °C, kho 15–30 °C, RH ≤ 75%)' },
        { name: 'responsible_user', label: 'Người phụ trách đo', type: 'Link', linkTo: 'User' },
        { name: 'is_active', label: 'Đang theo dõi', type: 'Check', default: 1 },
      ]},
      { title: 'Ngưỡng và lịch đo', fields: [
        { name: 'temp_min', label: 'Nhiệt độ tối thiểu (°C)', type: 'Float' },
        { name: 'temp_max', label: 'Nhiệt độ tối đa (°C)', type: 'Float' },
        // UX-V59-09: 0 / 0 (hoặc để trống) = không theo dõi độ ẩm — loại Tủ lạnh / Tủ âm mặc định không xét; loại Kho mặc định ≤ 75%
        { name: 'rh_min', label: 'Độ ẩm tối thiểu (%)', type: 'Float', hint: 'Để 0 = không đặt ngưỡng dưới' },
        { name: 'rh_max', label: 'Độ ẩm tối đa (%)', type: 'Float', hint: 'Để 0 = không theo dõi độ ẩm (tủ lạnh / tủ âm mặc định không xét)' },
        { name: 'reading_times', label: 'Giờ đo', type: 'Data', default: '08:00, 15:00' },
        { name: 'sensor_id', label: 'Mã cảm biến (nếu có)', type: 'Data' },
      ]},
    ],
  },
  'SC Environment Reading': {
    sections: [
      { title: 'Lần đo', fields: [
        { name: 'point', label: 'Điểm đo', type: 'Link', linkTo: 'SC Monitoring Point', required: true },
        { name: 'reading_time', label: 'Thời điểm đo', type: 'Datetime', required: true },
        { name: 'temperature', label: 'Nhiệt độ (°C)', type: 'Float' },
        { name: 'humidity', label: 'Độ ẩm (%)', type: 'Float' },
        { name: 'source', label: 'Nguồn', type: 'Select', options: ['Tay', 'Cảm biến'], default: 'Tay' },
        { name: 'out_of_range', label: 'Ngoài ngưỡng', type: 'Check', readonly: true },
        { name: 'incident', label: 'Sự cố', type: 'Link', linkTo: 'SC Environment Incident', readonly: true },
        { name: 'action_taken', label: 'Hành động đã làm', type: 'Small Text' },
        { name: 'remarks', label: 'Ghi chú bổ sung', type: 'Small Text' },
      ]},
    ],
  },
  'SC Environment Incident': {
    sections: [
      { title: 'Sự cố', fields: [
        { name: 'point', label: 'Điểm đo', type: 'Link', linkTo: 'SC Monitoring Point', required: true },
        { name: 'start_time', label: 'Bắt đầu', type: 'Datetime', required: true },
        { name: 'end_time', label: 'Kết thúc', type: 'Datetime' },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'reading_count', label: 'Số lần ngoài ngưỡng', type: 'Int', readonly: true },
        { name: 'max_temperature', label: 'Nhiệt độ cao nhất', type: 'Float', readonly: true },
        { name: 'min_temperature', label: 'Nhiệt độ thấp nhất', type: 'Float', readonly: true },
        { name: 'max_deviation', label: 'Mức lệch lớn nhất', type: 'Float', readonly: true },
      ]},
      { title: 'Đánh giá và quyết định', fields: [
        { name: 'assessment', label: 'Đánh giá', type: 'Small Text' },
        { name: 'decision', label: 'Quyết định', type: 'Select', options: ['Giữ nguyên', 'Biệt trữ', 'Hủy'],
          hint: 'Biệt trữ / Hủy: khi duyệt, các lô bị ảnh hưởng chuyển sang Biệt trữ (F23)' },
        { name: 'approved_by', label: 'Người duyệt', type: 'Link', linkTo: 'User', readonly: true },
      ]},
    ],
    tables: [
      { field: 'affected_items', label: 'Hàng tồn tại điểm đo', readonly: true,
        columns: [
          { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', width: '25%' },
          { name: 'batch', label: 'Lô', type: 'Link', linkTo: 'SC Batch', width: '18%' },
          { name: 'warehouse', label: 'Kho', type: 'Data', width: '17%' },
          { name: 'qty', label: 'Tồn', type: 'Float', width: '10%' },
          { name: 'storage_condition', label: 'Điều kiện BQ', type: 'Data', width: '15%' },
          { name: 'status_change', label: 'Phiếu đổi trạng thái', type: 'Link', linkTo: 'SC Batch Status Change', width: '15%' },
        ] },
    ],
  },

  // F18 — Dự trù của khoa, tổng hợp dự trù
  'SC Department Forecast': {
    sections: [
      { title: 'Phiếu dự trù', fields: [
        { name: 'department', label: 'Khoa', type: 'Link', linkTo: 'SC Department', required: true },
        { name: 'period_type', label: 'Loại dự trù', type: 'Select', options: ['Năm', 'Quý', 'Bổ sung'], required: true, default: 'Năm' },
        { name: 'fiscal_year', label: 'Năm', type: 'Int', required: true, default: 'nextYear' },
        { name: 'period', label: 'Kỳ', type: 'Select', options: ['Cả năm', 'Quý 1', 'Quý 2', 'Quý 3', 'Quý 4'], default: 'Cả năm',
          // UX-V77-02: loại Quý chỉ chọn Quý 1–4; loại Năm chỉ Cả năm
          optionsFilter: (v, d) => d?.period_type === 'Quý' ? v !== 'Cả năm' : (d?.period_type === 'Năm' ? v === 'Cả năm' : true) },
        { name: 'deadline', label: 'Hạn nộp', type: 'Date', readonly: true },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'total_amount', label: 'Tổng tiền dự kiến', type: 'Currency', readonly: true },
        { name: 'approved_amount', label: 'Tổng tiền duyệt', type: 'Currency', readonly: true },
      ]},
    ],
    items: {
      field: 'items', label: 'Danh mục dự trù (vượt kỳ trước quá ngưỡng phải giải trình)',
      // UX-Q06: chọn vật tư là có ngay SD kỳ trước, tồn khoa, định mức
      autoFetch: { api: 'supplycore.utils.dept_forecast.row_reference', on: ['item'], parent: ['department', 'period_type'],
        recompute: (r) => {
          const used = Number(r.used_last_period || 0), q = Number(r.requested_qty || 0)
          return { variance_pct: used ? Math.round((q - used) / used * 1000) / 10 : (q ? 100 : 0), est_amount: q * Number(r.est_rate || 0) }
        } },
      columns: [
        { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', required: true, width: '20%' },
        { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', width: '7%' },
        { name: 'used_last_period', label: 'SD kỳ trước', type: 'Float', readonly: true, width: '9%' },
        { name: 'stock_on_hand', label: 'Tồn khoa', type: 'Float', readonly: true, width: '8%' },
        { name: 'norm_qty', label: 'Theo định mức', type: 'Float', readonly: true, width: '8%' },  // UX-Q11 (F30-AC02)
        { name: 'requested_qty', label: 'Dự trù', type: 'Float', width: '9%' },
        { name: 'variance_pct', label: 'Chênh %', type: 'Float', readonly: true, width: '7%' },
        { name: 'justification', label: 'Giải trình', type: 'Data', width: '13%' },
        // UX-V78-04: Duyệt / Lý do điều chỉnh là của phòng VT — khóa khi phiếu còn Nháp (khoa đang lập)
        { name: 'approved_qty', label: 'Duyệt', type: 'Float', width: '7%', readonlyWhen: (r, d) => !d?.status || d.status === 'Nháp' },
        { name: 'adjust_reason', label: 'Lý do điều chỉnh', type: 'Data', width: '10%', readonlyWhen: (r, d) => !d?.status || d.status === 'Nháp' },
        { name: 'est_amount', label: 'Thành tiền', type: 'Currency', readonly: true, width: '7%' },
      ],
    },
    tables: [
      { field: 'service_cases', label: 'Số ca dự kiến theo dịch vụ (định mức = số ca × định mức vật tư)',
        columns: [
          { name: 'service', label: 'Dịch vụ', type: 'Link', linkTo: 'SC Medical Service', required: true, width: '35%' },
          { name: 'service_name', label: 'Tên', type: 'Data', readonly: true, width: '45%' },
          { name: 'expected_cases', label: 'Số ca dự kiến', type: 'Int', required: true, width: '20%' },
        ] },
    ],
  },
  'SC Forecast Consolidation': {
    sections: [
      { title: 'Đợt dự trù', fields: [
        { name: 'title', label: 'Tên đợt', type: 'Data', required: true },
        { name: 'period_type', label: 'Loại', type: 'Select', options: ['Năm', 'Quý'], required: true, default: 'Năm' },
        { name: 'fiscal_year', label: 'Năm', type: 'Int', required: true, default: 'nextYear' },
        { name: 'period', label: 'Kỳ', type: 'Select', options: ['Cả năm', 'Quý 1', 'Quý 2', 'Quý 3', 'Quý 4'], default: 'Cả năm' },
        { name: 'deadline', label: 'Hạn nộp', type: 'Date', required: true },
        { name: 'budget_limit', label: 'Hạn mức kinh phí', type: 'Currency' },
        // HDND-XS-06/07: đề xuất mua chỉ trừ tồn của kho này; kế hoạch mua sắm lập cho kho này
        { name: 'warehouse', label: 'Kho mua hàng (trừ tồn)', type: 'Link', linkTo: 'SC Warehouse',
          hint: 'Kho nhận hàng của kế hoạch mua sắm. Đề xuất mua = Σ duyệt − tồn dùng được của kho này + dự trữ an toàn.' },
        { name: 'over_budget', label: 'Vượt hạn mức', type: 'Check', readonly: true },
        { name: 'total_amount', label: 'Tổng đề xuất mua', type: 'Currency', readonly: true },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'procurement_plan', label: 'Kế hoạch mua sắm', type: 'Link', linkTo: 'Procurement Plan', readonly: true },
      ]},
    ],
    tables: [
      { field: 'forecasts', label: 'Phiếu dự trù các khoa', readonly: true,
        columns: [
          { name: 'forecast', label: 'Phiếu', type: 'Link', linkTo: 'SC Department Forecast', readonly: true, width: '30%' },
          { name: 'department', label: 'Khoa', type: 'Data', readonly: true, width: '30%' },
          { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true, width: '20%' },
          { name: 'total_amount', label: 'Tiền', type: 'Currency', readonly: true, width: '20%' },
        ] },
      { field: 'lines', label: 'Tổng hợp theo vật tư', readonly: true,
        columns: [
          { name: 'item', label: 'Vật tư', type: 'Data', readonly: true, width: '22%' },
          { name: 'requested_total', label: 'Σ dự trù', type: 'Float', readonly: true, width: '11%' },
          { name: 'approved_total', label: 'Σ duyệt', type: 'Float', readonly: true, width: '11%' },
          { name: 'main_stock', label: 'Tồn kho mua hàng', type: 'Float', readonly: true, width: '11%' },  // HDND-XS-07
          { name: 'safety_stock', label: 'Dự trữ AT', type: 'Float', readonly: true, width: '10%' },
          { name: 'proposed_qty', label: 'Đề xuất mua', type: 'Float', readonly: true, width: '11%' },
          { name: 'est_rate', label: 'Đơn giá', type: 'Currency', readonly: true, width: '11%' },
          { name: 'est_amount', label: 'Thành tiền', type: 'Currency', readonly: true, width: '13%' },
        ] },
    ],
  },

  // F16 — Phụ lục hợp đồng
  'SC Contract Amendment': {
    sections: [
      { title: 'Phụ lục', fields: [
        // UX-V15-01: chọn hợp đồng (đã ký) + loại → lưới điền sẵn dòng hợp đồng với giá trị cũ; chỉ nhập giá trị mới
        { name: 'framework_contract', label: 'Hợp đồng', type: 'Link', linkTo: 'Framework Contract', required: true,
          filters: { docstatus: 1, status: 'Active' },
          onChange: { method: 'supplycore.utils.contract_amendment.preview_lines', args: ['framework_contract', 'amendment_type'], replace: true } },
        { name: 'amendment_no', label: 'Số phụ lục', type: 'Data', required: true },
        { name: 'amendment_type', label: 'Loại phụ lục', type: 'Select', required: true,
          options: ['Gia hạn', 'Đổi giá', 'Đổi số lượng', 'Tùy chọn mua thêm', 'Thay hàng', 'Thêm cỡ', 'Đổi thuế suất', 'Thêm mặt hàng', 'Thanh lý', 'Khác'],
          onChange: { method: 'supplycore.utils.contract_amendment.preview_lines', args: ['framework_contract', 'amendment_type'], replace: true } },
        { name: 'effective_date', label: 'Hiệu lực từ', type: 'Date', required: true, default: 'today' },
        // UX-R12-G1-05: ô gia hạn / đổi giá chỉ hiện theo loại phụ lục (như JSON)
        { name: 'new_end_date', label: 'Ngày hết hạn mới (gia hạn)', type: 'Date', dependsOn: "eval:doc.amendment_type === 'Gia hạn'" },
        { name: 'apply_to_undelivered', label: 'Áp dụng giá mới cho hàng chưa giao', type: 'Check', dependsOn: "eval:doc.amendment_type === 'Đổi giá'" },
        { name: 'attachment', label: 'Phụ lục (scan)', type: 'Attach' },
        // UX-R12-G1-03 (Q3): mặt hàng thêm ngoài nhóm hàng NCC được duyệt → nhập lý do ngoại lệ (như hợp đồng mới)
        { name: 'out_of_group_reason', label: 'Lý do ngoại lệ nhóm hàng', type: 'Small Text', dependsOn: "eval:doc.amendment_type === 'Thêm mặt hàng'" },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
      ]},
      { title: 'Lý do', fields: [
        { name: 'reason', label: 'Lý do', type: 'Small Text', required: true },
        { name: 'affected_pos', label: 'Đơn hàng bị ảnh hưởng', type: 'Small Text', readonly: true },
      ]},
      { title: 'Thanh lý', dependsOn: "eval:doc.amendment_type === 'Thanh lý'", fields: [  // UX-V69-14
        { name: 'liq_received_value', label: 'Giá trị hàng đã nhận', type: 'Currency', readonly: true },
        { name: 'liq_paid_value', label: 'Đã thanh toán', type: 'Currency', readonly: true },
        { name: 'liq_outstanding', label: 'Công nợ còn lại', type: 'Currency', readonly: true },
        { name: 'liq_summary', label: 'SL đã nhận theo dòng', type: 'Small Text', readonly: true },
      ]},
    ],
    tables: [
      { field: 'lines', label: 'Dòng thay đổi (để trống cột Mới = không đổi)', noAdd: true,
        emptyText: 'Chọn hợp đồng và loại phụ lục — các dòng hợp đồng sẽ được điền sẵn',
        dependsOn: "eval:['Đổi giá','Đổi số lượng','Tùy chọn mua thêm','Thay hàng','Đổi thuế suất'].includes(doc.amendment_type)",
        columns: [
          { name: 'item_code', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', readonly: true, width: '30%' },
          { name: 'field_changed', label: 'Nội dung', type: 'Data', readonly: true, width: '14%' },
          { name: 'old_value', label: 'Hiện tại', type: 'Float', readonly: true, width: '14%' },
          { name: 'new_value', label: 'Mới (đơn giá / SL / SL mua thêm / thuế suất %)', type: 'Float', width: '20%' },
          { name: 'new_item', label: 'Vật tư thay thế', type: 'Link', linkTo: 'SC Item', width: '22%', noCreate: true,
            showWhen: (d) => d.amendment_type === 'Thay hàng' },
        ] },
      // F39: phụ lục "Thêm cỡ" — mỗi dòng: dòng hợp đồng (mã gốc) + mã cỡ mới; không đổi khối lượng, đơn giá
      { field: 'lines', label: 'Cỡ thêm vào dòng hợp đồng (khối lượng, đơn giá giữ nguyên)',
        dependsOn: "eval:doc.amendment_type === 'Thêm cỡ'",
        columns: [
          { name: 'item_code', label: 'Mã gốc của dòng HĐ', type: 'Link', linkTo: 'SC Item', required: true, width: '28%', noCreate: true },
          { name: 'new_item', label: 'Mã cỡ mới', type: 'Link', linkTo: 'SC Item', required: true, width: '28%' },
          { name: 'size_label', label: 'Cỡ', type: 'Data', width: '14%' },
          { name: 'mfr_code', label: 'Mã hãng', type: 'Data', width: '18%' },
          { name: 'old_value', label: 'Khối lượng dòng', type: 'Float', readonly: true, width: '12%' },
        ] },
      // FC-OPT-ADD: phụ lục "Thêm mặt hàng" — vật tư chưa có trong hợp đồng; giá trị ngoài hạn mức gốc của hợp đồng
      { field: 'lines', label: 'Mặt hàng thêm vào hợp đồng (ngoài hạn mức giá trị gốc)',
        hint: 'Chỉ vật tư CHƯA có trong hợp đồng. Vật tư đã có: dùng phụ lục "Đổi số lượng". Khi phụ lục hiệu lực, mỗi dòng thành một dòng hợp đồng mới, đặt hàng như dòng thường.',
        dependsOn: "eval:doc.amendment_type === 'Thêm mặt hàng'",
        columns: [
          { name: 'item_code', label: 'Vật tư mới', type: 'Link', linkTo: 'SC Item', required: true, width: '30%', noCreate: true,
            filters: { disabled: 0 } },
          { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', width: '10%',
            scope: { itemField: 'item_code' },
            fetchFrom: { source: 'item_code', target_doctype: 'SC Item', target_field: 'uom' } },
          { name: 'qty', label: 'Số lượng', type: 'Float', required: true, width: '12%' },
          { name: 'unit_price', label: 'Đơn giá', type: 'Currency', required: true, width: '16%' },
          // UX-R12-G3-07: thuế suất bắt buộc chọn (không để trống thành 0%); KCT / KKKNT ghi VAT 0
          { name: 'vat_choice', label: 'Thuế suất GTGT', type: 'Select', options: ['', '0%', '5%', '8%', '10%', 'KCT', 'KKKNT'], required: true, width: '10%' },
          { name: 'new_value', label: 'Thành tiền', type: 'Currency', readonly: true, width: '16%',
            compute: { from: ['qty', 'unit_price'], op: 'mul' } },
        ] },
    ],
  },

  // F15 — Kết quả trúng thầu
  'SC Award Decision': {
    sections: [
      { title: 'Quyết định', fields: [
        // UX-V14-02/04: chỉ gói Đang đánh giá; chọn gói → điền sẵn danh sách phần, giá gói
        { name: 'tender_package', label: 'Gói thầu (đang đánh giá)', type: 'Link', linkTo: 'SC Tender Package', filters: { status: 'Đang đánh giá' },
          onChange: { method: 'supplycore.utils.award.package_defaults', arg: 'package' } },
        { name: 'decision_no', label: 'Số quyết định', type: 'Data', required: true },
        { name: 'decision_date', label: 'Ngày quyết định', type: 'Date', required: true, default: 'today' },
        { name: 'signed_by', label: 'Người ký *', type: 'Data', hint: 'Bắt buộc khi ghi nhận' },  // UX-V31-08
        { name: 'attachment', label: 'Quyết định (scan) *', type: 'Attach', hint: 'Bắt buộc khi ghi nhận' },
        { name: 'is_migrated', label: 'Dữ liệu chuyển đổi (không liên kết gói)', type: 'Check' },
        { name: 'is_central', label: 'Mua sắm tập trung', type: 'Check' },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
      ]},
      { title: 'Tổng hợp', fields: [
        { name: 'package_value', label: 'Giá gói', type: 'Currency', readonly: true },
        { name: 'total_amount', label: 'Tổng giá trúng', type: 'Currency', readonly: true, sumOf: { table: 'awards', field: 'amount' } },
        { name: 'price_justification', label: 'Giải trình giá trúng cao hơn dự toán', type: 'Small Text' },
        { name: 'contracts_created', label: 'Hợp đồng đã tạo', type: 'Small Text', readonly: true },
      ]},
    ],
    tables: [
      { field: 'awards', label: 'Kết quả theo phần',
        columns: [
          { name: 'lot_no', label: 'Phần', type: 'Data', required: true, width: '5%' },
          { name: 'supplier', label: 'Nhà thầu', type: 'Link', linkTo: 'SC Supplier', width: '15%' },
          { name: 'supplier_name_new', label: 'Nhà thầu mới', type: 'Data', width: '10%' },
          // UX-V14-04 (F15-E2): vật tư chưa có mã → nút "Tạo đề nghị mã cho dòng chưa có mã", không tạo mã trực tiếp
          { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', width: '13%', noCreate: true,
            hint: 'Chưa có mã: để trống, lưu rồi bấm "Tạo đề nghị mã cho dòng chưa có mã"', hintWhenEmpty: true },
          { name: 'awarded_name', label: 'Tên thương mại', type: 'Data', width: '10%' },
          { name: 'brand', label: 'Hãng', type: 'Data', width: '6%' },
          { name: 'model', label: 'Model', type: 'Data', width: '6%' },
          { name: 'origin', label: 'Nước', type: 'Data', width: '5%' },
          { name: 'reg_no', label: 'Số lưu hành / GPNK', type: 'Data', width: '7%' },
          { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', width: '5%' },
          { name: 'qty', label: 'SL', type: 'Float', width: '5%' },
          { name: 'rate', label: 'Đơn giá (gồm VAT)', type: 'Currency', width: '7%' },
          { name: 'vat_pct', label: 'Thuế suất %', type: 'Percent', width: '4%' },
          { name: 'est_rate', label: 'Dự toán', type: 'Currency', readonly: true, width: '6%' },
          { name: 'amount', label: 'Thành tiền', type: 'Currency', readonly: true, width: '7%', compute: { from: ['qty', 'rate'], op: 'mul' } },
          { name: 'common_code', label: 'Mã dùng chung', type: 'Data', width: '6%' },
          { name: 'no_result', label: 'Không KQ', type: 'Check', width: '3%' },
        ] },
      // F39: phần gồm nhiều cỡ (mỗi cỡ một mã) — chép sang bảng Cỡ của hợp đồng khi tạo hợp đồng
      { field: 'award_sizes', label: 'Cỡ của phần (dùng chung số lượng trúng)',
        hint: '"Phần" = số phần ở bảng Kết quả. Mã cỡ cùng ĐVT, cùng nhóm hàng với mã của phần.',
        columns: [
          { name: 'row_ref', label: 'Phần', type: 'Data', required: true, width: '8%' },
          { name: 'row_item', label: 'Mã của phần', type: 'Data', readonly: true, width: '18%' },
          { name: 'item_code', label: 'Mã cỡ', type: 'Link', linkTo: 'SC Item', required: true, width: '22%' },
          { name: 'item_name', label: 'Tên mã cỡ', type: 'Data', readonly: true, width: '20%' },
          { name: 'size_label', label: 'Cỡ', type: 'Data', width: '8%' },
          { name: 'mfr_code', label: 'Mã hãng', type: 'Data', width: '12%' },
          { name: 'reg_no', label: 'Số lưu hành', type: 'Data', width: '12%' },
        ] },
    ],
  },

  // F14 — Kế hoạch lựa chọn nhà thầu, gói thầu
  'SC Tender Plan': {
    sections: [
      { title: 'Kế hoạch', fields: [
        { name: 'plan_name', label: 'Tên kế hoạch', type: 'Data', required: true },
        { name: 'fiscal_year', label: 'Năm', type: 'Int', required: true, default: 'nextYear' },
        { name: 'funding_source', label: 'Nguồn vốn', type: 'Select', options: ['NSNN', 'Quỹ BHYT', 'Nguồn thu sự nghiệp', 'Khác'], required: true, noDefault: true },  // UX-Q10
        { name: 'total_value', label: 'Tổng giá trị kế hoạch', type: 'Currency', required: true },
        { name: 'packages_value', label: 'Tổng giá các gói', type: 'Currency', readonly: true },
        { name: 'procurement_plan', label: 'Từ dự trù tổng hợp', type: 'Link', linkTo: 'Procurement Plan', readonly: true },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
      ]},
      { title: 'Quyết định phê duyệt', fields: [
        { name: 'decision_no', label: 'Số quyết định', type: 'Data' },
        { name: 'decision_date', label: 'Ngày quyết định', type: 'Date' },
        { name: 'decision_file', label: 'Quyết định (scan)', type: 'Attach' },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
    tables: [
      { field: 'packages', label: 'Gói thầu (thêm bằng nút "Thêm gói thầu" hoặc mở gói để sửa phần lô)', readonly: true,
        emptyText: 'Chưa có gói thầu — lưu kế hoạch rồi bấm "Thêm gói thầu" ở khung hành động.',  // UX-V43-08
        columns: [
          { name: 'package', label: 'Gói', type: 'Link', linkTo: 'SC Tender Package', readonly: true, width: '18%' },
          { name: 'package_name', label: 'Tên gói', type: 'Data', readonly: true, width: '32%' },
          { name: 'selection_method', label: 'Hình thức', type: 'Data', readonly: true, width: '18%' },
          { name: 'package_value', label: 'Giá gói', type: 'Currency', readonly: true, width: '17%' },
          { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true, width: '15%' },
        ] },
    ],
  },
  'SC Tender Package': {
    sections: [
      { title: 'Gói thầu', fields: [
        { name: 'tender_plan', label: 'Kế hoạch', type: 'Link', linkTo: 'SC Tender Plan', required: true },
        { name: 'package_code', label: 'Mã gói', type: 'Data', required: true },
        { name: 'package_name', label: 'Tên gói', type: 'Data', required: true },
        { name: 'item_group', label: 'Nhóm hàng', type: 'Link', linkTo: 'SC Item Group' },
        { name: 'selection_method', label: 'Hình thức lựa chọn', type: 'Select', options: ['Đấu thầu rộng rãi', 'Đấu thầu hạn chế', 'Chỉ định thầu', 'Chỉ định thầu rút gọn', 'Chào hàng cạnh tranh', 'Mua sắm trực tiếp', 'Tự thực hiện', 'Mua sắm tập trung', 'Đàm phán giá', 'Khác'], required: true, noDefault: true },
        { name: 'procedure', label: 'Phương thức', type: 'Select', options: ['Một giai đoạn một túi hồ sơ', 'Một giai đoạn hai túi hồ sơ', 'Khác'], required: true, default: 'Một giai đoạn một túi hồ sơ' },
        { name: 'contract_type', label: 'Loại hợp đồng', type: 'Select', options: ['Trọn gói', 'Theo đơn giá cố định', 'Theo đơn giá điều chỉnh'], required: true, noDefault: true },
        { name: 'duration_months', label: 'Thời gian thực hiện HĐ (tháng)', type: 'Int', required: true, default: 12 },
        { name: 'option_pct', label: 'Tùy chọn mua thêm (%)', type: 'Percent' },
        { name: 'allow_multiple_awards', label: 'Cho phép nhiều nhà thầu trúng một phần', type: 'Check' },
        { name: 'package_value', label: 'Giá gói thầu', type: 'Currency', readonly: true },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'egp_ref', label: 'Số TBMT', type: 'Data' },
      ]},
    ],
    tables: [
      { field: 'lots', label: 'Phần / lô',
        columns: [
          { name: 'lot_no', label: 'Phần', type: 'Data', required: true, width: '6%' },
          { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', width: '22%' },
          // UX-Q10: chọn vật tư có ngay ĐVT; Thành tiền tính ngay
          { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', width: '8%',
            fetchFrom: { source: 'item', target_doctype: 'SC Item', target_field: 'uom' } },
          { name: 'qty', label: 'SL', type: 'Float', required: true, width: '9%' },
          { name: 'est_rate', label: 'Đơn giá dự toán', type: 'Currency', width: '12%' },
          { name: 'est_amount', label: 'Thành tiền', type: 'Currency', readonly: true, width: '12%',
            compute: { from: ['qty', 'est_rate'], op: 'mul' } },
          { name: 'price_basis', label: 'Căn cứ giá', type: 'Select', options: ['', 'Báo giá', 'Giá trúng thầu tham khảo', 'Thẩm định giá', 'Khác'], width: '14%' },
          { name: 'price_ref', label: 'Số tham chiếu', type: 'Data', width: '12%', hint: 'Bắt buộc nếu gói chưa đính kèm tài liệu căn cứ giá' },
          { name: 'lot_status', label: 'TT', type: 'Data', readonly: true, width: '5%' },
        ] },
      { field: 'price_basis_docs', label: 'Tài liệu căn cứ giá',
        columns: [
          { name: 'file', label: 'Tệp', type: 'Attach', required: true, width: '50%' },
          { name: 'description', label: 'Mô tả', type: 'Data', width: '50%' },
        ] },
      { field: 'milestones', label: 'Mốc tiến độ',
        columns: [
          { name: 'milestone', label: 'Mốc', type: 'Data', required: true, width: '40%' },
          { name: 'planned_date', label: 'Dự kiến', type: 'Date', width: '20%' },
          { name: 'actual_date', label: 'Thực tế', type: 'Date', width: '20%' },
          { name: 'note', label: 'Ghi chú', type: 'Data', width: '20%' },
        ] },
    ],
  },

  // F12 — Thẩm định NCC mới
  'SC Supplier Onboarding': {
    sections: [
      { title: 'Thẩm định', fields: [
        { name: 'supplier', label: 'Nhà cung cấp', type: 'Link', linkTo: 'SC Supplier', required: true },
        { name: 'onboarding_date', label: 'Ngày lập', type: 'Date', required: true, default: 'today' },
        { name: 'source', label: 'Nguồn', type: 'Select', options: ['Đề nghị mới', 'Trúng thầu', 'Đánh giá lại'] },
        { name: 'doc_status', label: 'Hồ sơ giấy tờ', type: 'Data', readonly: true },
        { name: 'doc_missing', label: 'Giấy tờ còn thiếu', type: 'Small Text', readonly: true },
        { name: 'tax_status', label: 'Tình trạng mã số thuế', type: 'Select', options: ['', 'Đang hoạt động', 'Tạm ngừng', 'Ngừng hoạt động', 'Không tìm thấy'] },
        { name: 'recommendation', label: 'Kiến nghị', type: 'Select', options: ['', 'Đề nghị duyệt', 'Không duyệt', 'Bổ sung hồ sơ'] },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
      ]},
      { title: 'Đánh giá', fields: [
        { name: 'capability_note', label: 'Năng lực cung ứng', type: 'Small Text' },
        { name: 'reference_customers', label: 'Khách hàng tham chiếu', type: 'Small Text' },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
    tables: [
      { field: 'checklist', label: 'Checklist thẩm định',
        columns: [
          { name: 'check_item', label: 'Nội dung', type: 'Data', required: true, width: '50%' },
          // UX-V63-04: mục "Hồ sơ giấy tờ bắt buộc" không có "Không áp dụng"
          { name: 'result', label: 'Kết quả', type: 'Select', options: ['Chưa kiểm', 'Đạt', 'Không đạt', 'Không áp dụng'], width: '18%',
            optionsFor: (r) => /^Hồ sơ giấy tờ bắt buộc/.test(r.check_item || '') ? ['Chưa kiểm', 'Đạt', 'Không đạt'] : ['Chưa kiểm', 'Đạt', 'Không đạt', 'Không áp dụng'] },
          { name: 'note', label: 'Ghi chú', type: 'Data', width: '32%' },
        ] },
      { field: 'approved_groups', label: 'Nhóm hàng được phép cung cấp',
        columns: [
          { name: 'item_group', label: 'Nhóm hàng', type: 'Link', linkTo: 'SC Item Group', required: true, width: '50%' },
          { name: 'remarks', label: 'Ghi chú', type: 'Data', width: '50%' },
        ] },
    ],
  },

  // F09 — Đề nghị mã vật tư (form đơn giản cho khoa)
  // UX-V65-08: phiếu đề nghị thay đổi phần mềm (trợ lý AI lập sau khi người dùng đồng ý); Trưởng phòng / quản trị ghi quyết định
  'SC Change Request': {
    sections: [
      { title: 'Đề nghị', fields: [
        { name: 'title', label: 'Tiêu đề', type: 'Data', readonly: true },
        { name: 'area', label: 'Phân hệ / màn hình', type: 'Data', readonly: true },
        { name: 'requested_by', label: 'Người đề nghị', type: 'Link', linkTo: 'User', readonly: true },
        { name: 'recommendation', label: 'Kết luận của trợ lý', type: 'Data', readonly: true },
        { name: 'status', label: 'Trạng thái', type: 'Select', options: ['Đề xuất', 'Đã duyệt', 'Từ chối', 'Đã thực hiện'] },
      ]},
      { title: 'Nội dung', fields: [
        { name: 'problem', label: 'Vấn đề / nhu cầu', type: 'Small Text', readonly: true },
        { name: 'proposal', label: 'Đề xuất thay đổi', type: 'Small Text', readonly: true },
        { name: 'analysis', label: 'Phân tích của trợ lý', type: 'Small Text', readonly: true },
        { name: 'impact', label: 'Ảnh hưởng', type: 'Small Text', readonly: true },
        { name: 'risks', label: 'Rủi ro', type: 'Small Text', readonly: true },
        { name: 'decision_note', label: 'Ghi chú quyết định', type: 'Small Text' },
      ]},
    ],
  },
  'SC Item Request': {
    sections: [
      { title: 'Đề nghị', fields: [
        { name: 'request_type', label: 'Loại đề nghị', type: 'Select', options: ['Mã mới', 'Sửa thông tin', 'Ngừng sử dụng'], required: true, default: 'Mã mới' },
        // UX-V62-04: chọn mã → điền sẵn thông tin vật tư hiện có (chỉ ô còn trống)
        { name: 'ref_item', label: 'Mã cần sửa / ngừng', type: 'Link', linkTo: 'SC Item', dependsOn: "eval:doc.request_type !== 'Mã mới'",
          required: true, requiredWhen: (d) => d.request_type !== 'Mã mới',  // UX-V64-06
          onChange: { method: 'supplycore.utils.item_request.item_defaults', arg: 'item', fillEmptyOnly: true } },
        { name: 'requested_by_dept', label: 'Khoa đề nghị', type: 'Link', linkTo: 'SC Department', required: true },
        { name: 'is_urgent', label: 'Khẩn cấp', type: 'Check' },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        // UX-V62-09: nhãn theo loại đề nghị
        { name: 'created_item', label: 'Mã vật tư kết quả (tạo mới / dùng mã hiện có / mã được sửa, ngừng)', type: 'Link', linkTo: 'SC Item', readonly: true },
        { name: 'max_score', label: 'Độ giống cao nhất với mã hiện có', type: 'Percent', readonly: true,
          hint: 'Chi tiết ở bảng "Mã gần giống" cuối phiếu' },
      ]},
      { title: 'Vật tư đề xuất', fields: [
        { name: 'proposed_name', label: 'Tên đề xuất', type: 'Data', required: true, requiredWhen: (d) => d.request_type !== 'Ngừng sử dụng' },
        { name: 'technical_spec', label: 'Thông số kỹ thuật', type: 'Small Text', required: true, requiredWhen: (d) => d.request_type !== 'Ngừng sử dụng' },  // UX-V63-06
        { name: 'brand', label: 'Hãng', type: 'Data' },
        { name: 'model', label: 'Model / mã sản phẩm', type: 'Data' },
        { name: 'origin', label: 'Nước sản xuất', type: 'Data' },
        { name: 'item_group', label: 'Nhóm hàng', type: 'Link', linkTo: 'SC Item Group', required: true, requiredWhen: (d) => d.request_type !== 'Ngừng sử dụng' },
        { name: 'uom', label: 'Đơn vị tính', type: 'Link', linkTo: 'SC UOM', required: true, requiredWhen: (d) => d.request_type !== 'Ngừng sử dụng' },
        { name: 'item_type', label: 'Loại hàng', type: 'Select', options: ['', ...ITEM_TYPES] },
        { name: 'chem_cas_nos', label: 'Số CAS (mỗi dòng: CAS; thành phần; %)', type: 'Small Text', dependsOn: "eval:(doc.item_type || '').startsWith('Hóa chất')", required: true },
        { name: 'chem_ghs_classes', label: 'Phân loại GHS', type: 'MultiLink', linkTo: 'SC GHS Class', childField: 'ghs_class', dependsOn: "eval:(doc.item_type || '').startsWith('Hóa chất')" },
        { name: 'chem_signal_word', label: 'Từ cảnh báo', type: 'Select', options: ['', 'Nguy hiểm', 'Cảnh báo', 'Không'], dependsOn: "eval:(doc.item_type || '').startsWith('Hóa chất')" },
        { name: 'chem_sds_file', label: 'SDS', type: 'Attach', dependsOn: "eval:(doc.item_type || '').startsWith('Hóa chất')" },
        { name: 'chem_sds_version_date', label: 'Ngày phiên bản SDS', type: 'Date', dependsOn: "eval:(doc.item_type || '').startsWith('Hóa chất')" },
        { name: 'tbyt_class', label: 'Loại TBYT', type: 'Select', options: ['', 'A', 'B', 'C', 'D', 'Không phải TBYT'] },
        { name: 'reg_no', label: 'Số lưu hành / GPNK', type: 'Data' },
        { name: 'common_code', label: 'Mã dùng chung BHYT', type: 'Data' },
        // UX-V62-04: SL/năm và giá chỉ bắt buộc với mã mới
        { name: 'est_annual_qty', label: 'Dự kiến SL/năm', type: 'Float', required: true, requiredWhen: (d) => d.request_type === 'Mã mới',
          dependsOn: "eval:doc.request_type !== 'Ngừng sử dụng'" },
        { name: 'est_price', label: 'Giá dự kiến', type: 'Currency', required: true, requiredWhen: (d) => d.request_type === 'Mã mới',
          dependsOn: "eval:doc.request_type !== 'Ngừng sử dụng'" },
        { name: 'replaces_item', label: 'Thay thế mã', type: 'Link', linkTo: 'SC Item' },
        { name: 'photo', label: 'Ảnh', type: 'Attach', accept: 'image/*' },  // UX-V42-03
      ]},
      { title: 'Lý do và quyết định', fields: [
        { name: 'reason', label: 'Lý do cần dùng', type: 'Small Text', required: true },
        { name: 'discontinue_from', label: 'Ngừng từ ngày', type: 'Date', dependsOn: "eval:doc.request_type === 'Ngừng sử dụng'" },  // UX-V63-07
        { name: 'decision', label: 'Quyết định', type: 'Data', readonly: true },
        { name: 'decision_note', label: 'Ý kiến', type: 'Small Text', readonly: true },
      ]},
    ],
    tables: [
      { field: 'duplicate_check', label: 'Mã gần giống (kiểm tra trùng tự động)', readonly: true,
        columns: [
          { name: 'item', label: 'Mã', type: 'Data', readonly: true, width: '22%' },
          { name: 'item_name', label: 'Tên', type: 'Data', readonly: true, width: '48%' },
          { name: 'score', label: 'Độ giống', type: 'Float', readonly: true, width: '12%' },
          { name: 'matched_on', label: 'Khớp theo', type: 'Data', readonly: true, width: '18%' },
        ] },
    ],
  },

  // F28 — Xác nhận nhận hàng chuyển kho
  'SC Transfer Receipt': {
    sections: [
      { title: 'Phiếu nhận', fields: [
        { name: 'transfer', label: 'Phiếu chuyển', type: 'Link', linkTo: 'SC Transfer Request', required: true },
        { name: 'from_warehouse', label: 'Kho xuất', type: 'Data', readonly: true },
        { name: 'to_warehouse', label: 'Kho nhận', type: 'Data', readonly: true },
        { name: 'result', label: 'Kết quả', type: 'Data', readonly: true },
        { name: 'shortage_action', label: 'Xử lý phần thiếu', type: 'Data', readonly: true },
        { name: 'photo', label: 'Ảnh hàng nhận', type: 'Attach', accept: 'image/*' },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
    items: {
      field: 'items', label: 'Hàng nhận', noAdd: true,  // UX-V32-15: chỉ nhận đúng các dòng đã gửi
      columns: [
        { name: 'item', label: 'Vật tư', type: 'Data', readonly: true, width: '20%' },
        { name: 'batch_no', label: 'Lô', type: 'Data', readonly: true, width: '18%' },
        { name: 'qty_sent', label: 'SL gửi', type: 'Float', readonly: true, width: '10%' },
        { name: 'qty_received', label: 'Thực nhận', type: 'Float', width: '11%' },
        { name: 'qty_damaged', label: 'Hỏng', type: 'Float', width: '10%' },
        { name: 'qty_short', label: 'Thiếu', type: 'Float', readonly: true, width: '9%', compute: { op: 'sub', from: ['qty_sent', 'qty_received', 'qty_damaged'] } },  // UX-V88-02: tính ngay khi nhập
        { name: 'note', label: 'Ghi chú', type: 'Data', width: '22%' },
      ],
    },
  },

  // F24 — Đề nghị hủy vật tư, hóa chất
  'SC Disposal Request': {
    sections: [
      { title: 'Đề nghị hủy', fields: [
        { name: 'request_date', label: 'Ngày đề nghị', type: 'Date', required: true, default: 'today' },
        { name: 'warehouse', label: 'Kho Chờ hủy', type: 'Link', linkTo: 'SC Warehouse', filters: { sc_warehouse_role: 'Chờ hủy' }, required: true },
        { name: 'reason_type', label: 'Lý do', type: 'Select', required: true, options: ['Hết hạn', 'Hỏng', 'Thu hồi', 'Kém chất lượng', 'Khác'] },
        { name: 'recall_notice', label: 'Lệnh thu hồi', type: 'Link', linkTo: 'SC Recall Notice' },
        { name: 'method', label: 'Hình thức', type: 'Select', required: true, options: ['Thuê đơn vị xử lý', 'Trả NCC', 'Tiêu hủy tại chỗ'] },
        { name: 'disposal_vendor', label: 'Đơn vị xử lý', type: 'Link', linkTo: 'SC Supplier' },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'total_amount', label: 'Tổng giá trị (giá vốn)', type: 'Currency', readonly: true },
      ]},
      // UX-P09: chỉ hiện khi đề nghị đã được duyệt (hoặc đã có dữ liệu thực hiện)
      { title: 'Thực hiện hủy (sau khi duyệt)', dependsOn: "eval:doc.approval_status==='Đã duyệt' || doc.docstatus===1 || !!doc.disposal_date", fields: [
        { name: 'council', label: 'Hội đồng hủy', type: 'Link', linkTo: 'SC Council',
          filters: { council_type: 'Hủy', docstatus: 1, status: 'Hiệu lực' } },  // UX-V35-04
        { name: 'disposal_date', label: 'Ngày hủy', type: 'Date' },
        { name: 'disposal_location', label: 'Địa điểm hủy', type: 'Data' },
        { name: 'waste_manifest_no', label: 'Số chứng từ chất thải nguy hại', type: 'Data' },
        { name: 'council_minutes', label: 'Biên bản hủy đã ký (PF-09)', type: 'Attach' },
        { name: 'onsite_permit', label: 'Giấy phép tiêu hủy tại chỗ', type: 'Attach' },
        { name: 'chem_safety_confirmed_by', label: 'ATHC xác nhận', type: 'Data', readonly: true },
        { name: 'stock_entry', label: 'Phiếu xuất kho', type: 'Link', linkTo: 'SC Stock Entry', readonly: true },
        { name: 'return_receipt', label: 'Phiếu trả NCC', type: 'Link', linkTo: 'SC Purchase Receipt', readonly: true, placeholder: 'Chưa có phiếu trả NCC' },  // UX-V69-15
      ]},
      { title: 'Tài liệu', fields: [
        { name: 'attachments', label: 'Tài liệu đính kèm', type: 'AttachMultiple' },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
    items: {
      field: 'items', label: 'Vật tư đề nghị hủy',
      columns: [
        { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', required: true, width: '18%' },
        { name: 'batch_no', label: 'Lô', type: 'Link', linkTo: 'SC Batch', width: '15%' },
        { name: 'qty', label: 'SL', type: 'Float', required: true, width: '8%' },
        { name: 'valuation_rate', label: 'Giá vốn', type: 'Currency', readonly: true, width: '11%' },
        { name: 'amount', label: 'Thành tiền', type: 'Currency', readonly: true, width: '11%' },
        { name: 'return_to_supplier', label: 'Trả NCC', type: 'Check', width: '7%' },
        { name: 'reason_detail', label: 'Tình trạng', type: 'Data', width: '18%' },
        { name: 'photo', label: 'Ảnh', type: 'Attach', accept: 'image/*', width: '12%' },
      ],
    },
  },

  // F21 — Biên bản kiểm nhập theo hội đồng
  'SC Receiving Inspection Record': {
    sections: [
      { title: 'Biên bản', fields: [
        { name: 'inspection_date', label: 'Ngày kiểm nhập', type: 'Date', required: true, default: 'today' },
        { name: 'supplier', label: 'Nhà cung cấp', type: 'Link', linkTo: 'SC Supplier', required: true },
        { name: 'council', label: 'Hội đồng kiểm nhập', type: 'Link', linkTo: 'SC Council', required: true,
          filters: { council_type: 'Kiểm nhập', docstatus: 1 } },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'conclusion', label: 'Kết luận chung', type: 'Data', readonly: true },
        { name: 'return_receipt', label: 'Phiếu trả NCC', type: 'Link', linkTo: 'SC Purchase Receipt', readonly: true, placeholder: 'Chưa có phiếu trả NCC' },  // UX-V69-15
      ]},
      { title: 'Ý kiến hội đồng', fields: [
        { name: 'remarks', label: 'Ý kiến hội đồng', type: 'Small Text' },
        { name: 'attachments', label: 'Ảnh, tài liệu', type: 'AttachMultiple' },
      ]},
    ],
    tables: [
      { field: 'receipts', label: 'Phiếu nhận',
        columns: [
          { name: 'purchase_receipt', label: 'Phiếu nhận', type: 'Link', linkTo: 'SC Purchase Receipt', required: true, width: '40%' },
          { name: 'posting_date', label: 'Ngày nhận', type: 'Date', readonly: true, width: '25%' },
          { name: 'to_warehouse', label: 'Kho', type: 'Data', readonly: true, width: '35%' },
        ] },
      { field: 'members', label: 'Thành viên tham dự', hint: 'Thành viên vắng: thêm người dự khuyết cùng hội đồng, ghi "Thay cho" (E1)',
        columns: [
          { name: 'member', label: 'Thành viên', type: 'Link', linkTo: 'User', required: true, width: '22%' },
          { name: 'position', label: 'Chức danh', type: 'Data', width: '18%' },
          { name: 'role_in_council', label: 'Vai trò', type: 'Select', options: ['Chủ tịch', 'Phó chủ tịch', 'Thư ký', 'Ủy viên'], width: '13%' },
          { name: 'substitute_for', label: 'Thay cho', type: 'Link', linkTo: 'User', width: '17%' },
          { name: 'confirmed', label: 'Đã xác nhận', type: 'Check', readonly: true, width: '10%' },
          { name: 'dissent', label: 'Bảo lưu', type: 'Check', readonly: true, width: '7%' },  // UX-V98-02
          { name: 'opinion', label: 'Ý kiến', type: 'Data', readonly: true, width: '13%' },
        ] },
    ],
    items: {
      field: 'items', label: 'Kết quả theo dòng', noAdd: true,
      // UX-T04: lưới 7 cột chính; các ô kiểm và lý do nằm trong phần chi tiết dòng (▸) — trước đây 14 cột phải cuộn ngang.
      // Tự mở chi tiết khi dòng cần lý do (Không đạt / Có điều kiện) hoặc hạn dùng chưa đủ.
      detailOpen: (r) => ['Không đạt', 'Đạt có điều kiện'].includes(r.result) || (r.item && !r.check_expiry_min) || Number(r.qty_rejected) > 0  // UX-V26-05
        || (r.note || '').startsWith('⚠'),  // UX-V98-01
      columns: [
        { name: 'item', label: 'Vật tư', type: 'Data', readonly: true, width: '20%' },
        { name: 'batch_no', label: 'Lô', type: 'Data', readonly: true, width: '15%' },
        { name: 'expiry_date', label: 'Hạn dùng', type: 'Date', readonly: true, width: '12%' },
        { name: 'qty_received', label: 'SL nhận', type: 'Float', readonly: true, width: '10%' },
        { name: 'qty_accepted', label: 'SL đạt', type: 'Float', width: '10%', hint: 'Không đạt tự tính khi lưu' },
        { name: 'qty_rejected', label: 'Không đạt', type: 'Float', width: '10%' },
        { name: 'result', label: 'Kết quả', type: 'Select', options: ['', 'Đạt', 'Đạt có điều kiện', 'Không đạt'], width: '15%' },
        { name: 'check_packaging', label: 'Bao bì nguyên vẹn', type: 'Check', detail: true },
        { name: 'check_label_vn', label: 'Nhãn tiếng Việt', type: 'Check', detail: true },
        { name: 'check_quality', label: 'Chất lượng cảm quan', type: 'Check', detail: true },
        { name: 'check_expiry_min', label: 'Hạn dùng đủ', type: 'Check', readonly: true, detail: true },
        { name: 'check_docs', label: 'Đủ chứng từ', type: 'Check', readonly: true, detail: true },
        { name: 'reject_reason', label: 'Lý do không đạt', type: 'Select', detail: true,
          options: ['', 'Sai quy cách', 'Hư hỏng', 'Thiếu chứng từ', 'Hạn dùng ngắn', 'Không đúng hãng-nước sản xuất', 'Khác'] },
        { name: 'conditional_reason', label: 'Lý do có điều kiện', type: 'Data', detail: true },
        { name: 'conditional_approved_by', label: 'Người duyệt có điều kiện', type: 'Link', linkTo: 'User', readonly: true, detail: true },  // UX-V98-03
        { name: 'note', label: 'Ghi chú', type: 'Small Text', detail: true },  // UX-V98-01: dấu ⚠ Lệch KCS hiện ở đây
      ],
    },
  },

  // ============================================================
  // M3 Quality Inspection — sửa kết quả KCS
  // ============================================================
  'SC Quality Inspection': {
    sections: [
      { title: 'Thông tin kiểm', fields: [
        { name: 'inspection_date', label: 'Ngày kiểm', type: 'Date', required: true, default: 'today' },
        { name: 'purchase_receipt', label: 'Phiếu nhập', type: 'Link', linkTo: 'SC Purchase Receipt', required: true,
          readonly: true, hint: 'Phiếu QC tạo tự động từ phiếu nhập — không sửa',
          fetchFrom: { target_doctype: 'SC Purchase Receipt', target_field: 'supplier' } },
        { name: 'supplier', label: 'Nhà cung cấp', type: 'Link', linkTo: 'SC Supplier', readonly: true,
          hint: 'Tự fetch từ Phiếu nhập' },
        { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', required: true, readonly: true,
          fetchFrom: { target_doctype: 'SC Item', target_field: 'item_name' } },
        { name: 'item_name', label: 'Tên vật tư', type: 'Data', readonly: true },
        { name: 'batch', label: 'Lô', type: 'Link', linkTo: 'SC Batch', readonly: true,
          hint: 'Lấy theo phiếu nhập — QC không đổi lô' },
        { name: 'received_qty', label: 'SL nhận', type: 'Float', readonly: true,
          hint: 'Lấy từ phiếu nhập — QC chỉ kết luận Đạt/Không đạt' },
        { name: 'inspected_by', label: 'Người kiểm', type: 'Link', linkTo: 'User', readonly: true,
          hint: 'Tự ghi nhận theo người kết luận QC' },
        { name: 'purchase_order', label: 'Đơn mua (PO)', type: 'Link', linkTo: 'SC Purchase Order', readonly: true,
          hint: 'Truy xuất — tự gắn từ phiếu nhập' },
        { name: 'framework_contract', label: 'HĐ khung', type: 'Link', linkTo: 'Framework Contract', readonly: true,
          hint: 'Truy xuất — tự gắn từ PO' },
        { name: 'material_request', label: 'Yêu cầu vật tư (YCVT)', type: 'Link', linkTo: 'SC Material Request', readonly: true,
          hint: 'Truy xuất — tự gắn từ PO' },
      ]},
      { title: 'Kết quả', fields: [
        { name: 'manual_inspection', label: 'Kiểm thủ công', type: 'Check' },
        { name: 'overall_status', label: 'Kết quả tổng', type: 'Select',
          options: [
            { value: 'Pending', label: 'Chờ kiểm' },
            { value: 'Accepted', label: 'Đạt' },
            { value: 'Rejected', label: 'Không đạt' },
            { value: 'Conditional', label: 'Đạt có điều kiện' },
            { value: 'On Hold', label: 'Tạm giữ' },
          ],
          default: 'Pending' },
        { name: 'action_taken', label: 'Hành động', type: 'Select',
          options: [
            { value: 'Pending', label: 'Chờ xử lý' },
            { value: 'Accept', label: 'Chấp nhận' },
            { value: 'Conditional Accept', label: 'Chấp nhận có điều kiện' },
            { value: 'Return to Supplier', label: 'Trả NCC' },
            { value: 'Request Replacement', label: 'Yêu cầu đổi hàng' },
          ] },
        { name: 'failure_reason', label: 'Lý do (không đạt / điều kiện / tạm giữ)', type: 'Small Text', dependsOn: "eval:['Rejected','Conditional','On Hold'].includes(doc.overall_status)" },  // UX-V94-06
        { name: 'remarks', label: 'Ghi chú KCS', type: 'Small Text' },
      ]},
      { title: 'Tài liệu đính kèm', fields: [
        { name: 'attachments', label: 'Tệp đính kèm (1 hoặc nhiều)', type: 'AttachMultiple',
          hint: 'HĐ scan, biên bản, phiếu xuất kho NCC…' },
      ]},
    ],
    items: {
      field: 'readings', label: 'Tiêu chí kiểm tra',
      // Bỏ QC Checklist Template: hiện sẵn 5 tiêu chí QC nhập kho mẫu để KCS tick (thêm/bớt được).
      // Giữ ĐỒNG BỘ với backend sc_purchase_receipt.py::_DEFAULT_QI_CRITERIA.
      defaultRows: [
        { specification: 'Bao bì, nhãn mác nguyên vẹn, đầy đủ thông tin', status: '' },
        { specification: 'Số lô khớp chứng từ', status: '' },
        { specification: 'Hạn sử dụng còn đủ theo quy định', status: '' },
        { specification: 'Quy cách, số lượng đúng đặt hàng', status: '' },
        { specification: 'Cảm quan đạt (màu sắc, hình thức, không hư hỏng/biến chất)', status: '' },
      ],
      bulkActions: [
        { label: 'Đạt tất cả', variant: 'success', set: { status: 'Accepted' } },
        { label: 'Không đạt tất cả', variant: 'danger',  set: { status: 'Rejected' } },
      ],
      columns: [
        { name: 'specification', label: 'Tiêu chí', type: 'Data', required: true, width: '30%' },
        { name: 'value', label: 'Giá trị đo', type: 'Data', width: '25%' },
        { name: 'status', label: 'Kết quả', type: 'Select',
          options: [
            { value: 'Pending', label: 'Chờ' },
            { value: 'Accepted', label: 'Đạt' },
            { value: 'Rejected', label: 'Không đạt' },
          ], required: true, width: '15%' },
        { name: 'is_critical', label: 'Tới hạn', type: 'Check', width: '10%' },
        { name: 'remarks', label: 'Ghi chú', type: 'Data', width: '20%' },
      ],
    },
  },

  // ============================================================
  // M4 WMS
  // ============================================================
  'SC Batch': {
    sections: [
      { title: 'Thông tin lô', fields: [
        { name: 'batch_id', label: 'Mã lô', type: 'Data', required: true },
        { name: 'barcode', label: 'Barcode lô', type: 'Data',
          hint: 'Tự sinh = Mã lô khi lưu. Để trống nếu muốn dùng mã lô.' },
        { name: 'item', label: 'Mã VT', type: 'Link', linkTo: 'SC Item', required: true },
        { name: 'supplier', label: 'NCC', type: 'Link', linkTo: 'SC Supplier' },
        { name: 'supplier_batch_no', label: 'Số lô NCC', type: 'Data' },
        { name: 'manufacturing_date', label: 'Ngày SX', type: 'Date' },
        { name: 'expiry_date', label: 'Hạn dùng', type: 'Date', required: true },
        { name: 'manufacturer', label: 'NSX', type: 'Data' },
        { name: 'country_of_origin', label: 'Xuất xứ', type: 'Data' },
      ]},
      { title: 'Trạng thái', fields: [
        { name: 'qc_status', label: 'KCS', type: 'Select', readonly: true,  // UX-V34-02
          hint: 'Đổi qua biên bản kiểm nhập hoặc phiếu đổi trạng thái lô',
          options: [
            { value: 'Pending', label: 'Chờ' },
            { value: 'Accepted', label: 'Đạt' },
            { value: 'Rejected', label: 'Không đạt' },
            { value: 'Conditional', label: 'Đạt có điều kiện' },  // UX-V100-01
          ], default: 'Pending' },
        // UX-V54-02: trạng thái lô và ghi chú phần đang ở kho tạm (Chờ hủy, Biệt trữ…)
        { name: 'sc_batch_status', label: 'Trạng thái lô', type: 'Data', readonly: true },
        { name: 'sc_status_reason', label: 'Ghi chú trạng thái', type: 'Small Text', readonly: true, dependsOn: 'sc_status_reason' },
        { name: 'disabled', label: 'Đã tắt (không dùng nữa)', type: 'Check', readonly: true, dependsOn: 'disabled' },  // UX-V61-07
        { name: 'short_expiry_ack', label: 'Xác nhận nhập lô hạn ngắn', type: 'Check' },
      ]},
    ],
  },

  // ============================================================
  // M6 Transfer
  // ============================================================
  'SC Transfer Request': {
    sections: [
      { title: 'Thông tin', fields: [
        { name: 'request_date', label: 'Ngày yêu cầu', type: 'Date', required: true, default: 'today' },
        { name: 'required_by', label: 'Cần trước ngày', type: 'Date', required: true, default: 'today' },
        { name: 'transfer_type', label: 'Loại yêu cầu', type: 'Select', required: true,
          options: [
            { value: 'Routine', label: 'Thường quy' },
            { value: 'Urgent', label: 'Khẩn cấp' },
            { value: 'Replenishment', label: 'Bổ sung' },
            { value: 'Return to Main', label: 'Trả về kho chính' },
          ], default: 'Routine' },
        { name: 'urgent_reason', label: 'Lý do khẩn', type: 'Small Text', required: true, requiredWhen: (d) => d.transfer_type === 'Urgent',
          dependsOn: "eval:doc.transfer_type === 'Urgent'", hint: 'UX-V31-D22-03: thủ kho kho nguồn nhận thông báo ngay' },
        { name: 'requested_by', label: 'Người yêu cầu', type: 'Link', linkTo: 'User' },
      ]},
      { title: 'Kho', fields: [
        { name: 'from_warehouse', label: 'Kho nguồn', type: 'Link', linkTo: 'SC Warehouse', filters: { sc_is_usable: 1, is_group: 0 }, required: true },
        { name: 'to_warehouse', label: 'Kho đích', type: 'Link', linkTo: 'SC Warehouse', filters: { sc_is_usable: 1, is_group: 0 }, required: true },
        // UX-V40-04: cách chuyển — để trống thì hệ thống tự chọn (khác kho chính → hai bước qua kho Đang chuyển)
        { name: 'sc_transfer_mode', label: 'Cách chuyển', type: 'Select', options: ['', 'Một bước', 'Hai bước'],
          hint: 'Để trống: hệ thống tự chọn (khác kho chính → Hai bước, bên nhận xác nhận)' },
        { name: 'sc_in_transit_wh', label: 'Kho đang chuyển', type: 'Link', linkTo: 'SC Warehouse', readonly: true },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
    items: {
      field: 'items', label: 'Chi tiết',
      columns: [
        { name: 'item', label: 'Mã VT', type: 'Link', linkTo: 'SC Item', required: true, width: '25%' },
        { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', required: true, width: '12%',
          scope: { itemField: 'item' },
          fetchFrom: { source: 'item', target_doctype: 'SC Item', target_field: 'uom' } },
        { name: 'batch', label: 'Lô (nếu chỉ định)', type: 'Link', linkTo: 'SC Batch', width: '23%',
          scope: { itemField: 'item' } },
        // UX-R05: tồn khả dụng ở kho nguồn (server tính lại khi lưu) — SL yêu cầu để trống cho người dùng nhập
        { name: 'available_at_source', label: 'Tồn nguồn', type: 'Float', readonly: true, width: '11%' },
        { name: 'requested_qty', label: 'SL yêu cầu', type: 'Float', required: true, width: '13%' },
        { name: 'approved_qty', label: 'SL duyệt', type: 'Float', width: '12%', showWhen: (d) => d.docstatus === 1 || !!d.name },
      ],
    },
  },

  'SC Stock Entry': {
    sections: [
      { title: 'Thông tin', fields: [
        { name: 'entry_type', label: 'Loại giao dịch', type: 'Select', required: true,
          options: [
            { value: 'Material Receipt', label: 'Nhập kho' },
            { value: 'Material Issue', label: 'Xuất kho' },
            { value: 'Material Transfer', label: 'Chuyển kho' },
            { value: 'Manufacture', label: 'Sản xuất' },
            { value: 'Repack', label: 'Đóng gói lại' },
          ],
          default: 'Material Transfer' },
        { name: 'posting_date', label: 'Ngày', type: 'Date', required: true, default: 'today' },
        { name: 'from_warehouse', label: 'Kho nguồn', type: 'Link', linkTo: 'SC Warehouse' },
        { name: 'to_warehouse', label: 'Kho đích', type: 'Link', linkTo: 'SC Warehouse' },
        { name: 'purpose', label: 'Mục đích', type: 'Data', readonly: (d, p) => String(d?.purpose || p?.purpose || '').startsWith('Dispensing Request '),
          format: (v) => String(v || '').replace(/^Dispensing Request /, 'Cấp phát theo yêu cầu ') },  // UX-V73-06
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
        { name: 'sc_chem_purpose', label: 'Mục đích dùng hóa chất kiểm soát đặc biệt', type: 'Small Text', dependsOn: 'from_warehouse',
          hint: 'Bắt buộc khi xuất hóa chất kiểm soát đặc biệt' },
        { name: 'sc_chem_receiver', label: 'Người nhận hóa chất kiểm soát đặc biệt', type: 'Data', dependsOn: 'from_warehouse' },
      ]},
    ],
    items: {
      field: 'items', label: 'Chi tiết',
      columns: [
        { name: 'item', label: 'Mã VT', type: 'Link', linkTo: 'SC Item', required: true, width: '22%',
          scope: { warehouseField: 'from_warehouse', warehouseFromParent: true } },
        { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', required: true, width: '10%',
          scope: { itemField: 'item' },
          fetchFrom: { source: 'item', target_doctype: 'SC Item', target_field: 'uom' } },
        { name: 'qty', label: 'SL', type: 'Float', required: true, width: '15%' },
        // UX-V34-03: Nhập kho phải nhập đơn giá; Chuyển / Xuất kho máy tự lấy giá vốn kho nguồn (bỏ qua giá gõ)
        { name: 'valuation_rate', label: 'Đơn giá', type: 'Currency', width: '18%',
          labelFor: (p) => p?.entry_type === 'Material Receipt' ? 'Đơn giá *' : 'Đơn giá',  // UX-V35-09
          readonlyWhen: (row, parent) => parent?.entry_type !== 'Material Receipt',
          hint: 'Nhập kho: bắt buộc. Chuyển / xuất: tự tính theo giá vốn kho nguồn' },
        { name: 'batch', label: 'Lô', type: 'Link', linkTo: 'SC Batch', width: '20%',
          scope: { itemField: 'item' } },
        { name: 'fefo_override', label: 'Bỏ qua FEFO', type: 'Check', width: '10%' },
        // UX-V71-02: tích Bỏ qua FEFO thì nhập lý do ngay tại dòng
        { name: 'fefo_override_reason', label: 'Lý do bỏ qua FEFO', type: 'Data', width: '18%',
          readonlyWhen: (row) => !Number(row.fefo_override), requiredWhen: (row) => !!Number(row.fefo_override), required: true,
          blankWhen: (row) => !Number(row.fefo_override) },
      ],
    },
  },

  // ============================================================
  // M7 Dispensing
  // ============================================================
  'SC Dispensing Request': {
    sections: [
      { title: 'Thông tin', fields: [
        { name: 'request_date', label: 'Ngày YC', type: 'Date', required: true, default: 'today' },
        { name: 'purpose', label: 'Mục đích', type: 'Select',
          options: [
            { value: 'Routine', label: 'Thường quy' },
            { value: 'Patient-Specific', label: 'Theo bệnh nhân' },
            { value: 'Urgent', label: 'Khẩn / cấp cứu' },  // UX-V31-D22-03: khớp lựa chọn máy chủ (trước gửi "Emergency" không hợp lệ)
          ], default: 'Routine' },
        { name: 'urgent_reason', label: 'Lý do khẩn', type: 'Small Text', required: true, requiredWhen: (d) => d.purpose === 'Urgent',
          dependsOn: "eval:doc.purpose === 'Urgent'", hint: 'Thủ kho kho cấp nhận thông báo ngay; quá 30 phút chưa xử lý thì báo Quản lý' },
        { name: 'required_by', label: 'Cần trước', type: 'Date' },
        // UX-V30-04: điền sẵn khoa duy nhất trong phạm vi của người lập
        { name: 'department', label: 'Khoa yêu cầu', type: 'Link', linkTo: 'SC Department', required: true, default: 'myDepartment' },
        { name: 'encounter_id', label: 'Mã lượt khám (HIS)', type: 'Data', dependsOn: "eval:doc.purpose === 'Patient-Specific'",
          hint: 'Chỉ lưu mã lượt khám, không lưu họ tên người bệnh' },
        // UX-R9-G1-02 (tạm, chờ BA chốt cách tính BHYT cho phiếu từ yêu cầu): chọn người bệnh để phiếu cấp người bệnh
        // lấy được quyền lợi BHYT (loại thẻ, tỷ lệ). Bỏ trống mà có mã lượt khám đã dùng trước đó thì máy chủ tự điền.
        { name: 'patient', label: 'Bệnh nhân', type: 'Link', linkTo: 'SC Patient', dependsOn: "eval:doc.purpose === 'Patient-Specific'",
          hint: 'Để tính quyền lợi BHYT khi lập phiếu cấp cho người bệnh' },
        { name: 'from_warehouse', label: 'Kho cấp', type: 'Link', linkTo: 'SC Warehouse', filters: { sc_is_usable: 1, is_group: 0 } },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
    items: {
      field: 'items', label: 'Chi tiết',
      columns: [
        { name: 'item', label: 'Mã VT', type: 'Link', linkTo: 'SC Item', required: true, width: '26%',
          scope: { warehouseField: 'from_warehouse', warehouseFromParent: true } },
        { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', required: true, width: '10%',
          scope: { itemField: 'item' },
          fetchFrom: { source: 'item', target_doctype: 'SC Item', target_field: 'uom' } },
        { name: 'requested_qty', label: 'SL YC', type: 'Float', required: true, width: '12%' },
        // UX-V20-02: SL duyệt do hệ thống đặt theo SL yêu cầu, không quá SL yêu cầu — người lập không tự nhập
        { name: 'approved_qty', label: 'SL duyệt', type: 'Float', width: '11%', readonly: true },
        // UX-V78-15: tồn kho cấp ngay trên bảng đang lập (tính khi mở / sau khi Lưu)
        { name: 'available_at_source', label: 'Kho cấp còn (dùng được)', type: 'Float', width: '12%', readonly: true },
        { name: 'blocked_at_source', label: 'Biệt trữ / chưa đạt KCS', type: 'Float', width: '12%', readonly: true },
        { name: 'remarks', label: 'Ghi chú', type: 'Data', width: '17%' },
      ],
    },
  },

  'SC Patient Dispensing': {
    sections: [
      { title: 'Thông tin', fields: [
        { name: 'dispensing_date', label: 'Ngày cấp', type: 'Date', required: true, default: 'today' },
        { name: 'encounter_id', label: 'Mã lượt khám (HIS)', type: 'Data', required: true },
        { name: 'ward', label: 'Khoa', type: 'Link', linkTo: 'SC Department' },
        { name: 'dispensing_request', label: 'DR liên quan', type: 'Link', linkTo: 'SC Dispensing Request' },
        // UX-V55-04: tỷ lệ chỉ đến từ thẻ BHYT do HIS gửi (SupplyCore không nhập số thẻ — F31) → phiếu nhập tay chỉ xem
        { name: 'bhyt_payment_rate', label: 'Tỷ lệ BHYT (%)', type: 'Percent', readonly: true,
          hint: 'Theo thẻ BHYT do HIS gửi. Phiếu nhập tay không có thẻ → 0% (người bệnh tự trả); cấp phát có BHYT phải đi qua HIS.' },  // UX-V35-08
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
    items: {
      field: 'items', label: 'Vật tư cấp phát',
      autoFetch: {
        on: ['item', 'warehouse'],
        api: 'supplycore.api.frontend.pd_item_autofetch',
        clearOnNull: ['batch'],
      },
      columns: [
        { name: 'item', label: 'Mã VT', type: 'Link', linkTo: 'SC Item', required: true, width: '24%',
          scope: { warehouseField: 'warehouse' } },
        { name: 'warehouse', label: 'Kho', type: 'Link', linkTo: 'SC Warehouse', filters: { sc_is_usable: 1, is_group: 0 }, required: true, width: '18%' },
        { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', required: true, width: '10%',
          scope: { itemField: 'item' } },
        { name: 'qty', label: 'SL', type: 'Float', required: true, width: '10%' },
        { name: 'unit_cost', label: 'Đơn giá (giá vốn lô)', type: 'Currency', readonly: true, width: '14%' },  // UX-V55-01: máy chủ tính theo giá vốn
        { name: 'batch', label: 'Lô (FEFO)', type: 'Link', linkTo: 'SC Batch', width: '18%',
          scope: { itemField: 'item', warehouseField: 'warehouse' } },  // UX-V36-06
      ],
    },
  },

  // ============================================================
  // M8 Accounting
  // ============================================================
  'SC Purchase Invoice': {
    sections: [
      { title: 'Thông tin hóa đơn', fields: [
        { name: 'supplier', label: 'NCC', type: 'Link', linkTo: 'SC Supplier', required: true },
        { name: 'invoice_date', label: 'Ngày HĐ', type: 'Date', required: true, default: 'today' },
        { name: 'due_date', label: 'Hạn thanh toán', type: 'Date', hint: 'Để trống: ngày HĐ + thời hạn thanh toán của hợp đồng (mặc định 90 ngày)' },
        { name: 'purchase_receipt', label: 'Phiếu nhập tham chiếu', type: 'Link', linkTo: 'SC Purchase Receipt' },
        { name: 'purchase_order', label: 'Đơn mua', type: 'Link', linkTo: 'SC Purchase Order', readonly: true },  // UX-V31-07
        { name: 'supplier_invoice_no', label: 'Số HĐ NCC', type: 'Data', required: true },  // UX-V42-01: bắt buộc theo DocType
        { name: 'sc_invoice_series', label: 'Ký hiệu hóa đơn', type: 'Data' },
        { name: 'sc_tax_authority_code', label: 'Mã cơ quan thuế', type: 'Data' },
        { name: 'sc_einvoice', label: 'Hóa đơn điện tử', type: 'Link', linkTo: 'SC E-Invoice Inbox', readonly: true },
        { name: 'sc_match_status', label: 'Đối chiếu hóa đơn điện tử', type: 'Data', readonly: true },
        // UX-V31-Q11: KTT ghi nhận chênh lệch hóa đơn điện tử
        { name: 'sc_einvoice_ack_by', label: 'KTT ghi nhận chênh lệch', type: 'Link', linkTo: 'User', readonly: true, dependsOn: "eval:doc.sc_match_status=='Ghi nhận có duyệt KTT'" },
        // UX-V31-Q9: hóa đơn dịch vụ không qua kho (không có phiếu nhập) — chỉ Kế toán trưởng duyệt
        { name: 'service_invoice', label: 'Hóa đơn dịch vụ không qua kho', type: 'Check', dependsOn: 'eval:!doc.purchase_receipt',
          hint: 'Hóa đơn không có phiếu nhập (dịch vụ, sửa chữa…) — bắt buộc lý do, chỉ Kế toán trưởng duyệt' },
        { name: 'service_invoice_reason', label: 'Lý do hóa đơn không qua kho', type: 'Small Text', required: true, dependsOn: 'service_invoice' },
      ]},
      // UX-V27-03: thuế suất chọn rõ (0, 5, 8, 10%) và ba số tiền hiện ngay trên form nháp (sau khi Lưu)
      { title: 'Tiền và thuế', fields: [
        { name: 'vat_rate', label: 'Thuế suất GTGT (%)', type: 'Select', required: true,
          options: [{ value: '0', label: '0%' }, { value: '5', label: '5%' }, { value: '8', label: '8%' }, { value: '10', label: '10%' }],
          hint: 'Theo hóa đơn của NCC' },
        // UX-V31-C1: KCT (không chịu thuế) / KKKNT (không kê khai, tính nộp thuế) — thuế = 0
        { name: 'vat_category', label: 'Loại thuế suất đặc biệt', type: 'Select',
          options: [{ value: '', label: '—' }, { value: 'KCT', label: 'KCT — không chịu thuế GTGT' }, { value: 'KKKNT', label: 'KKKNT — không kê khai, tính nộp thuế' }],
          hint: 'Chọn khi hóa đơn ghi KCT / KKKNT; thuế suất tự về 0' },
        // UX-R10-G1-02: dòng hợp đồng chưa có thuế suất — 0% là mặc định khi tạo từ phiếu nhập, nên 0% phải xác nhận
        { name: 'sc_vat_zero_confirmed', label: 'Xác nhận thuế suất 0% theo hóa đơn NCC', type: 'Check',
          dependsOn: 'eval:Number(doc.vat_rate || 0) == 0 && !doc.vat_category && !!doc.purchase_order',
          hint: 'Tích khi hóa đơn NCC ghi thuế suất 0% cho dòng hợp đồng chưa có thuế suất' },
        { name: 'subtotal', label: 'Tiền hàng', type: 'Currency', readonly: true, sumOf: { table: 'items', field: 'qty', mul: 'rate' } },
        // UX-R10-G3-04: hóa đơn nhiều thuế suất — VAT = tổng VAT từng dòng (cột "Thuế suất dòng" trong bảng chi tiết)
        { name: 'sc_vat_by_line', label: 'Thuế suất theo từng dòng', type: 'Check', readonly: true, dependsOn: 'sc_vat_by_line',
          hint: 'Hóa đơn nhiều thuế suất — chọn thuế suất / loại thuế ở từng dòng trong bảng Chi tiết' },
        { name: 'vat_amount', label: 'Tiền thuế GTGT', type: 'Currency', readonly: true,
          calc: (d) => d.sc_vat_by_line ? lineVat(d) : Number(d.subtotal || 0) * Number(d.vat_rate || 0) / 100 },
        { name: 'grand_total', label: 'Tổng thanh toán', type: 'Currency', readonly: true,
          calc: (d) => Number(d.subtotal || 0) + (d.sc_vat_by_line ? lineVat(d) : Number(d.subtotal || 0) * Number(d.vat_rate || 0) / 100) },
        { name: 'three_way_match_status', label: 'Đối chiếu ba chiều', type: 'Data', readonly: true },
        // UX-V27-04: ô được nhắc khi hóa đơn lệch đơn mua / phiếu nhập
        // UX-V31-07: hiện ngay khi hóa đơn gắn đơn mua (lệch hay không chỉ biết sau khi Lưu)
        { name: 'mismatch_explanation', label: 'Giải trình chênh lệch', type: 'Small Text', dependsOn: 'eval:!!doc.purchase_order',
          hint: 'Bắt buộc nếu đơn giá / số lượng lệch đơn mua hoặc phiếu nhập' },
        // UX-V82-03: ghi chú hệ thống (phần không đạt không tính tiền, tách giá đã gồm VAT…) hiện trên hóa đơn
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text',
          hint: 'Phần mềm ghi tự động khi tạo từ phiếu nhập (hàng không đạt không tính tiền; giá hợp đồng đã gồm VAT được tách ra giá chưa VAT)' },
      ]},
      { title: 'Tài liệu đính kèm', fields: [
        { name: 'attachments', label: 'Tệp đính kèm (1 hoặc nhiều)', type: 'AttachMultiple',
          hint: 'Hoá đơn scan, chứng từ thanh toán…' },
      ]},
    ],
    items: {
      field: 'items', label: 'Chi tiết',
      columns: [
        { name: 'item', label: 'Mã VT', type: 'Link', linkTo: 'SC Item', required: true, width: '25%' },
        { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', required: true, width: '12%',
          scope: { itemField: 'item' },
          fetchFrom: { source: 'item', target_doctype: 'SC Item', target_field: 'uom' } },
        { name: 'qty', label: 'SL', type: 'Float', required: true, width: '15%' },
        { name: 'rate', label: 'Đơn giá', type: 'Currency', required: true, width: '18%' },
        { name: 'warehouse', label: 'Kho', type: 'Link', linkTo: 'SC Warehouse', width: '15%' },
        { name: 'batch_no', label: 'Lô', type: 'Link', linkTo: 'SC Batch', width: '12%' },
        // UX-R10-G3-04: hóa đơn tính VAT theo dòng → hiện / cho sửa thuế suất và loại thuế của từng dòng
        // UX-R11-G1-03: hóa đơn nháp theo đơn mua (hợp đồng) chưa tính VAT theo dòng cũng hiện cột — nhập thuế suất ở dòng
        // hợp đồng chưa có thuế suất thì phiếu tự chuyển sang VAT theo dòng (_adopt_line_vat), không chỉ qua API / Excel
        { name: 'vat_rate', label: 'Thuế suất dòng (%)', type: 'Select', width: '10%', showWhen: piLineVatCol,
          options: [{ value: '0', label: '0%' }, { value: '5', label: '5%' }, { value: '8', label: '8%' }, { value: '10', label: '10%' }] },
        { name: 'vat_category', label: 'Loại thuế dòng', type: 'Select', width: '10%', showWhen: piLineVatCol,
          options: [{ value: '', label: '—' }, { value: 'KCT', label: 'KCT' }, { value: 'KKKNT', label: 'KKKNT' }] },
        // UX-R3-G3-01: trường thật của dòng hóa đơn là pr_item_ref (trước ghi nhầm purchase_receipt_item nên không lưu được);
        // điền bởi "Lấy từ Phiếu nhập" / nút "Lập hóa đơn bổ sung"
        // UX-R11-G1-03: mã dòng nội bộ (vd 6opl5c7ek1) không có nghĩa với người dùng — giữ trong dữ liệu, ẩn cột
        // (phiếu nhập ở đầu hóa đơn, lô ở cột Lô)
        { name: 'pr_item_ref', label: 'Tham chiếu dòng phiếu nhập', type: 'Data', width: '15%', readonly: true, showWhen: () => false },
      ],
    },
  },

  'SC Payment Entry': {
    sections: [
      { title: 'Thông tin thanh toán', fields: [
        { name: 'payment_date', label: 'Ngày thanh toán', type: 'Date', required: true, default: 'today' },
        { name: 'supplier', label: 'NCC', type: 'Link', linkTo: 'SC Supplier', required: true },
        { name: 'amount', label: 'Số tiền', type: 'Currency', required: true },
        { name: 'payment_method', label: 'Phương thức', type: 'Select',
          options: [
            { value: 'Bank Transfer', label: 'Chuyển khoản' },
            { value: 'Cash', label: 'Tiền mặt' },
            { value: 'Check', label: 'Séc' },  // UX-V51-02: giá trị đúng của DocType
          ], default: 'Bank Transfer' },
        // UX-V27-01: phiếu chi theo đề nghị đã duyệt — tài khoản thụ hưởng lấy từ đề nghị, không sửa
        { name: 'bank_account', label: 'Tài khoản thụ hưởng', type: 'Data', readonlyWhenSet: 'sc_payment_request',
          hint: 'Theo đề nghị thanh toán đã duyệt' },
        { name: 'sc_payment_request', label: 'Đề nghị thanh toán', type: 'Link', linkTo: 'SC Payment Request', readonly: true },
        // UX-D4-16: bắt buộc khi chi ít hơn số còn nợ của hóa đơn
        { name: 'partial_reason', label: 'Lý do thanh toán một phần', type: 'Small Text',
          hint: 'Bắt buộc khi số chi nhỏ hơn số còn nợ của hóa đơn' },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
    ],
    items: {
      field: 'references', label: 'Hóa đơn thanh toán',
      columns: [
        // UX-V51-01: chỉ hóa đơn đã ghi sổ, còn nợ, của NCC trên phiếu chi
        { name: 'purchase_invoice', label: 'Hóa đơn', type: 'Link', linkTo: 'SC Purchase Invoice', required: true, width: '50%',
          filters: { docstatus: 1 }, scope: { supplierFromParent: 'supplier' } },
        { name: 'allocated_amount', label: 'Số tiền phân bổ', type: 'Currency', required: true, width: '50%' },
      ],
    },
  },

  // ============================================================
  // M9 Stocktake
  // ============================================================
  'SC Inventory Count Sheet': {
    sections: [
      { title: 'Thông tin chung', fields: [
        { name: 'count_date', label: 'Ngày kiểm', type: 'Date', required: true, default: 'today' },
        { name: 'warehouse', label: 'Kho', type: 'Link', linkTo: 'SC Warehouse', required: true },
        { name: 'planned_by', label: 'Người lập', type: 'Link', linkTo: 'User' },
        { name: 'counted_by', label: 'Người đếm', type: 'Link', linkTo: 'User' },
      ]},
      { title: 'Phạm vi đếm', fields: [
        { name: 'count_scope', label: 'Phạm vi', type: 'Select', required: true,
          options: [
            { value: 'All Items', label: 'Toàn bộ vật tư' },
            { value: 'By Item Group', label: 'Theo nhóm vật tư' },
            { value: 'By Zone', label: 'Theo khu vực kệ' },
          ], default: 'All Items' },
        { name: 'item_group', label: 'Nhóm vật tư', type: 'Link', linkTo: 'SC Item Group',
          dependOn: 'count_scope', hint: 'Bắt buộc khi phạm vi = Theo nhóm vật tư' },
        { name: 'bin_zone', label: 'Khu vực kệ', type: 'Data',
          hint: 'VD: A1, B2 — dùng khi phạm vi = Theo khu vực kệ' },
        { name: 'recount_threshold_pct', label: 'Ngưỡng đếm lại (%)', type: 'Percent',
          hint: 'Mặt hàng lệch quá ngưỡng → người khác đếm lại lần 2 (ngưỡng lấy theo đợt kiểm kê; phiếu lẻ mặc định 5%)' },  // UX-V56-06
        { name: 'hide_system_qty', label: 'In phiếu ẩn SL hệ thống', type: 'Check',
          hint: 'Chỉ áp dụng cho bản in phiếu đếm. Đếm mù trên màn hình: lập Đợt kiểm kê có bật "Đếm mù"' },  // UX-V33-03
      ]},
      { title: 'Tổng hợp', fields: [
        { name: 'total_items', label: 'Tổng số mặt hàng', type: 'Int', readonly: true },
        { name: 'mismatched_items', label: 'Số mặt hàng lệch', type: 'Int', readonly: true },
        { name: 'total_variance_qty', label: 'Tổng SL lệch', type: 'Float', readonly: true },
        { name: 'total_variance_value', label: 'Tổng giá trị lệch (VND)', type: 'Currency', readonly: true },
        { name: 'manager_witness', label: 'Trưởng phòng chứng kiến (lần 3)', type: 'Link', linkTo: 'User',
          hint: 'Bắt buộc khi có mặt hàng cần đếm lần 3' },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
        { name: 'stock_reconciliation', label: 'Phiếu điều chỉnh tồn', type: 'Link', linkTo: 'SC Stock Reconciliation', readonly: true,
          dependsOn: 'eval:doc.stock_reconciliation' },  // UX-V70-05: chỉ hiện khi đã có phiếu
      ]},
    ],
    items: {
      field: 'items', label: 'Mặt hàng kiểm kê',
      columns: [
        { name: 'item', label: 'Mã VT', type: 'Link', linkTo: 'SC Item', required: true, width: '18%' },
        { name: 'item_name', label: 'Tên', type: 'Data', readonly: true, width: '15%',
          warnWhen: (r) => Number(r.added_in_count) === 1 ? 'Phát hiện khi đếm (ngoài sổ)' : '' },  // UX-V68-03
        { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', width: '7%',
          scope: { itemField: 'item' }, fetchFrom: { source: 'item', target_doctype: 'SC Item', target_field: 'uom' } },  // UX-V58-06
        { name: 'batch', label: 'Lô', type: 'Link', linkTo: 'SC Batch', width: '12%',
          scope: { itemField: 'item' } },
        { name: 'bin_location', label: 'Vị trí', type: 'Link', linkTo: 'Bin Location', width: '10%' },
        // UX-V34-08: đang đếm mù thì che SL HT; ô chưa đếm để trống (không hiện 0)
        { name: 'system_qty', label: 'SL HT', type: 'Float', readonly: true, width: '8%',
          blankWhen: (r, p) => Number(p?.blind_active) === 1 },
        { name: 'actual_qty', label: 'SL đếm', type: 'Float', required: true, width: '8%',
          blankWhen: (r) => Number(r.is_counted) !== 1 && !Number(r.actual_qty) },
        { name: 'variance_pct', label: '% lệch', type: 'Float', readonly: true, width: '7%', minWidth: '6.5rem',  // UX-V68-10
          blankWhen: (r, p) => Number(r.is_counted) !== 1 || Number(p?.blind_active) === 1 },  // UX-V35-14
        { name: 'needs_recount', label: 'Đếm lại', type: 'Check', readonly: true, width: '5%' },
        { name: 'recount_actual_qty', label: 'SL đếm lần 2', type: 'Float', width: '8%',
          blankWhen: (r) => !Number(r.recount_actual_qty) && !r.counted_by_2,
          hint: 'Nhập khi cần đếm lại' },
        { name: 'third_count_qty', label: 'SL đếm lần 3', type: 'Float', width: '8%',
          blankWhen: (r) => !Number(r.third_count_qty),
          hint: 'Cần trưởng phòng chứng kiến' },
      ],
    },
  },

  'SC Stock Reconciliation': {
    sections: [
      { title: 'Thông tin', fields: [
        { name: 'posting_date', label: 'Ngày đối soát', type: 'Date', required: true, default: 'today' },
        { name: 'warehouse', label: 'Kho', type: 'Link', linkTo: 'SC Warehouse', required: true },
        { name: 'count_sheet', label: 'Phiếu kiểm kê nguồn', type: 'Link', linkTo: 'SC Inventory Count Sheet' },
        { name: 'expense_account', label: 'TK chi phí điều chỉnh', type: 'Link', linkTo: 'SC GL Account' },
        { name: 'remarks', label: 'Ghi chú', type: 'Small Text' },
      ]},
      { title: 'Điều tra', fields: [
        { name: 'investigation_notes', label: 'Ghi chú điều tra', type: 'Small Text',
          hint: 'Bắt buộc khi chênh lệch giá trị vượt ngưỡng cấu hình (Cấu hình hệ thống)' },
      ]},
    ],
    items: {
      field: 'items', label: 'Vật tư điều chỉnh',
      columns: [
        { name: 'item', label: 'Mã VT', type: 'Link', linkTo: 'SC Item', required: true, width: '20%' },
        { name: 'uom', label: 'ĐVT', type: 'Link', linkTo: 'SC UOM', required: true, width: '10%',
          scope: { itemField: 'item' },
          fetchFrom: { source: 'item', target_doctype: 'SC Item', target_field: 'uom' } },
        { name: 'batch', label: 'Lô', type: 'Link', linkTo: 'SC Batch', width: '15%',
          scope: { itemField: 'item' } },
        { name: 'system_qty', label: 'SL hệ thống', type: 'Float', width: '14%' },
        { name: 'actual_qty', label: 'SL thực tế', type: 'Float', required: true, width: '14%' },
        { name: 'valuation_rate', label: 'Đơn giá', type: 'Currency', width: '12%' },
        { name: 'reason', label: 'Lý do', type: 'Select',
          // UX-R2-G2-06: cùng danh sách với hộp ký biên bản kiểm kê (giá trị tiếng Việt có trong Select của SC SR Item);
          // "Hết hạn" lưu giá trị hợp lệ "Expired/Discarded"
          options: [
            { value: 'Hư hỏng', label: 'Hư hỏng' },
            { value: 'Thất thoát', label: 'Thất thoát' },
            { value: 'Sai ghi chép', label: 'Sai ghi chép' },
            { value: 'Nhầm lô', label: 'Nhầm lô' },
            { value: 'Expired/Discarded', label: 'Hết hạn / loại bỏ' },
            { value: 'Chưa rõ', label: 'Chưa rõ' },
          ], width: '15%' },
      ],
    },
  },

  // ============================================================
  // M10 Traceability
  // ============================================================
  'SC Recall Notice': {
    sections: [
      { title: 'Thông báo thu hồi', fields: [
        { name: 'recall_date', label: 'Ngày thu hồi', type: 'Date', required: true, default: 'today' },
        { name: 'recall_type', label: 'Loại', type: 'Select',
          options: [
            { value: 'Voluntary', label: 'Tự nguyện' },
            { value: 'Mandatory', label: 'Bắt buộc' },
            { value: 'Precautionary', label: 'Phòng ngừa' },
          ], default: 'Voluntary' },
        { name: 'severity', label: 'Mức độ', type: 'Select',
          options: [
            { value: 'Class I (Critical)', label: 'Loại I — Nguy hiểm' },
            { value: 'Class II (High)', label: 'Loại II — Cao' },
            { value: 'Class III (Low)', label: 'Loại III — Thấp' },
          ], default: 'Class II (High)' },
        { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', required: true },
        { name: 'batch_no', label: 'Lô', type: 'Link', linkTo: 'SC Batch', required: true,
          scope: { itemField: 'item' } },
        { name: 'supplier', label: 'NCC', type: 'Link', linkTo: 'SC Supplier' },
      ]},
      { title: 'Lý do', fields: [
        { name: 'recall_reason', label: 'Lý do thu hồi', type: 'Small Text', required: true },
        { name: 'regulatory_reference', label: 'Tham chiếu pháp lý', type: 'Data',
          hint: 'VD: CV BYT số ..., TT ...' },
      ]},
      { title: 'Tổng hợp thu hồi', fields: [
        { name: 'total_affected_qty', label: 'Tổng SL ảnh hưởng', type: 'Float', readonly: true },
        { name: 'recovered_qty', label: 'Đã thu hồi', type: 'Float', readonly: true },
        { name: 'destroyed_qty', label: 'Đã hủy', type: 'Float', readonly: true },
        { name: 'outstanding_qty', label: 'Còn lại', type: 'Float', readonly: true },
        { name: 'recall_resolution_pct', label: 'Tiến độ (%)', type: 'Percent', readonly: true },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
      ]},
      { title: 'Liên kết xử lý', fields: [
        { name: 'return_pr', label: 'Phiếu trả NCC', type: 'Link', linkTo: 'SC Purchase Receipt', readonly: true },
        { name: 'write_off_entry', label: 'Phiếu hủy', type: 'Link', linkTo: 'SC Stock Entry', readonly: true },
        { name: 'clinical_notified_at', label: 'Thời điểm báo BS', type: 'Datetime', readonly: true },
        { name: 'approved_by', label: 'Người duyệt', type: 'Link', linkTo: 'User', readonly: true },
      ]},
    ],
    items: {
      field: 'affected_items', label: 'Vị trí ảnh hưởng (tự điền)',
      readonly: true,
      columns: [
        // UX-R2-G2-07: giá trị tiếng Anh hiển thị tiếng Việt
        { name: 'location_type', label: 'Loại', type: 'Select', width: '10%',
          options: [{ value: 'Warehouse', label: 'Kho' }, { value: 'Department', label: 'Khoa' }, { value: 'Patient', label: 'Người bệnh' }, { value: 'Supplier', label: 'NCC' }] },
        { name: 'warehouse', label: 'Kho', type: 'Link', linkTo: 'SC Warehouse', width: '12%' },
        { name: 'department', label: 'Khoa', type: 'Link', linkTo: 'SC Department', width: '12%' },
        { name: 'voucher_type', label: 'Chứng từ', type: 'Select', width: '10%',
          options: [{ value: 'Stock Balance', label: 'Tồn kho hiện tại' }, { value: 'SC Patient Dispensing', label: 'Cấp người bệnh' },
                    { value: 'SC Stock Entry', label: 'Phiếu kho' }, { value: 'SC Purchase Receipt', label: 'Phiếu nhập' }] },
        { name: 'voucher_no', label: 'Số chứng từ', type: 'Data', width: '12%' },
        { name: 'qty_dispensed', label: 'SL', type: 'Float', width: '8%' },
        { name: 'recovered_qty', label: 'Đã thu', type: 'Float', width: '8%' },
        { name: 'destroyed_qty', label: 'Đã hủy', type: 'Float', width: '8%' },
        { name: 'outstanding_qty', label: 'Còn', type: 'Float', width: '8%' },
        { name: 'status', label: 'Trạng thái', type: 'Select', width: '12%',
          options: [{ value: 'Pending', label: 'Chưa xử lý' }, { value: 'Notified', label: 'Đã thông báo' }, { value: 'In Progress', label: 'Đang xử lý' },
                    { value: 'Recovered', label: 'Đã thu hồi' }, { value: 'Destroyed', label: 'Đã hủy' }, { value: 'Used (No Recovery)', label: 'Đã dùng (không thu hồi được)' },
                    { value: 'Closed', label: 'Đã đóng' }] },
      ],
    },
  },

  'SC Investigation Report': {
    sections: [
      { title: 'Điều tra', fields: [
        { name: 'investigation_date', label: 'Ngày bắt đầu', type: 'Date', required: true, default: 'today' },
        { name: 'investigation_type', label: 'Loại sự cố', type: 'Select', required: true,
          options: [
            { value: 'Stock Loss', label: 'Thất thoát kho' },
            { value: 'Discrepancy', label: 'Sai lệch' },
            { value: 'Fraud', label: 'Gian lận' },
            { value: 'System Error', label: 'Lỗi hệ thống' },
            { value: 'Other', label: 'Khác' },
          ], default: 'Discrepancy' },
        { name: 'triggered_by', label: 'Người kích hoạt', type: 'Link', linkTo: 'User', readonly: true },
        { name: 'status', label: 'Trạng thái', type: 'Data', readonly: true },
      ]},
      { title: 'Phạm vi điều tra', fields: [  // UX-R6-G2-08: bỏ nhãn lẫn tiếng Anh
        { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item',
          hint: 'Chọn ít nhất một trong: Vật tư / Kho / Lô' },
        { name: 'warehouse', label: 'Kho', type: 'Link', linkTo: 'SC Warehouse' },
        { name: 'batch', label: 'Lô', type: 'Link', linkTo: 'SC Batch',
          scope: { itemField: 'item' } },
        { name: 'period_start', label: 'Từ ngày', type: 'Date', required: true },
        { name: 'period_end', label: 'Đến ngày', type: 'Date', required: true, default: 'today' },
        { name: 'filter_user', label: 'Lọc theo người thao tác', type: 'Link', linkTo: 'User',
          hint: 'Để trống: xét mọi người thao tác' },
      ]},
      { title: 'Mô tả', fields: [
        { name: 'description', label: 'Mô tả phát hiện', type: 'Small Text' },
      ]},
      { title: 'Kết quả so sánh tồn kho (sau chạy "So sánh tồn kho")', fields: [
        { name: 'theoretical_qty', label: 'SL lý thuyết', type: 'Float', readonly: true },
        { name: 'actual_qty', label: 'SL thực tế (đếm tay)', type: 'Float',
          hint: 'Nhập số đếm thực tế rồi bấm "So sánh tồn kho"' },
        { name: 'variance_qty', label: 'Chênh lệch SL', type: 'Float', readonly: true },
        { name: 'variance_value', label: 'Chênh lệch giá trị (VND)', type: 'Currency', readonly: true },
      ]},
      { title: 'Phát hiện (sau khi chạy "Phát hiện bất thường" / "Rà soát nhật ký thay đổi")', fields: [
        { name: 'anomalies_detected', label: 'Bất thường phát hiện', type: 'Long Text', readonly: true,
          hint: 'Hệ thống tự điền khi bấm "Phát hiện bất thường"' },
        { name: 'system_error_adjustment', label: 'SR điều chỉnh đã tạo', type: 'Link',
          linkTo: 'SC Stock Reconciliation', readonly: true },
      ]},
      { title: 'Kết luận & Khắc phục', fields: [
        { name: 'recommendation', label: 'Biện pháp khắc phục', type: 'Long Text' },
        { name: 'conclusion', label: 'Kết luận', type: 'Long Text' },
        { name: 'approved_by', label: 'Người duyệt', type: 'Link', linkTo: 'User', readonly: true },
        { name: 'remarks', label: 'Ghi chú thêm', type: 'Small Text' },
      ]},
    ],
  },

  // ============================================================
  // M11 Alerts
  // ============================================================
  'SC Alert Rule': {
    sections: [
      { title: 'Quy tắc', fields: [
        { name: 'title', label: 'Tiêu đề', type: 'Data', required: true },
        { name: 'alert_type', label: 'Loại cảnh báo', type: 'Select', required: true,
          options: ['low_stock', 'expiring_batch', 'contract_expiring', 'fc_remaining_low',
                     'overdue_payment', 'qc_pending', 'recall_outstanding'] },
        { name: 'severity', label: 'Mức độ', type: 'Select',
          options: [
            { value: 'Critical', label: 'Nghiêm trọng' },
            { value: 'Warning', label: 'Cảnh báo' },
            { value: 'Info', label: 'Thông tin' },
          ], default: 'Warning' },
        { name: 'enabled', label: 'Bật', type: 'Check', default: 1 },
      ]},
      { title: 'Tần suất', fields: [
        { name: 'frequency', label: 'Tần suất', type: 'Select',
          options: [
            { value: 'Daily', label: 'Hàng ngày' },
            { value: 'Hourly', label: 'Hàng giờ' },
            { value: 'Realtime', label: 'Thời gian thực' },
            { value: 'Weekly', label: 'Hàng tuần' },
          ], default: 'Daily' },
        { name: 'scheduled_time', label: 'Giờ chạy', type: 'Time', default: '08:00:00' },
        { name: 'day_of_week', label: 'Thứ', type: 'Select',
          options: [
            { value: 'Mon', label: 'Thứ 2' },
            { value: 'Tue', label: 'Thứ 3' },
            { value: 'Wed', label: 'Thứ 4' },
            { value: 'Thu', label: 'Thứ 5' },
            { value: 'Fri', label: 'Thứ 6' },
            { value: 'Sat', label: 'Thứ 7' },
            { value: 'Sun', label: 'Chủ nhật' },
          ], default: 'Mon' },
      ]},
      { title: 'Ngưỡng', fields: [
        { name: 'threshold_value', label: 'Giá trị ngưỡng', type: 'Float', default: 30 },
        { name: 'threshold_operator', label: 'Phép so sánh', type: 'Select',
          options: ['<', '<=', '=', '>=', '>'], default: '<=' },
        { name: 'threshold_unit', label: 'Đơn vị', type: 'Select',
          options: [
            { value: 'days', label: 'Ngày' },
            { value: 'percent', label: '%' },
            { value: 'VND', label: 'VNĐ' },
            { value: 'qty', label: 'Số lượng' },
          ], default: 'days' },
        // HDND-C-05: lô sắp hết hạn có nhiều mức (mặc định 90/60/30 ngày)
        { name: 'threshold_levels', label: 'Các mức cảnh báo (ngày)', type: 'Data', default: '90,60,30',
          dependsOn: "eval:doc.alert_type=='expiring_batch'",
          hint: 'Cách nhau dấu phẩy, vd 90,60,30. Mức thấp nhất: cách ly lô; các mức trên: ưu tiên cấp phát. Để trống = 90,60,30.' },
      ]},
      { title: 'Kênh', fields: [
        { name: 'channel_email', label: 'Email', type: 'Check', default: 1 },
        { name: 'channel_inapp', label: 'Trong ứng dụng', type: 'Check', default: 1 },
        { name: 'channel_sms', label: 'SMS', type: 'Check', default: 0 },
        { name: 'sms_phones', label: 'Số điện thoại SMS (phẩy)', type: 'Small Text', dependOn: 'channel_sms' },
      ]},
      { title: 'Người nhận', fields: [
        { name: 'recipient_roles', label: 'Roles (phẩy)', type: 'Small Text' },
        { name: 'extra_emails', label: 'Email bổ sung (phẩy)', type: 'Small Text' },
      ]},
    ],
  },
}

// ============================================================
// CR-03 · Quick-create — cấu hình "Tạo nhanh" trong droplist.
// Mọi Link field có linkTo nằm trong registry này sẽ tự hiện
// nút "➕ Tạo mới" + mở QuickCreateModal (không rời trang).
// Field tối thiểu = field bắt buộc của doctype (để insert thành công).
// ============================================================
export const QUICK_CREATE = {
  // UX-V40-03: tạo lô ngay trên phiếu (không rời trang), điền sẵn mã lô đã gõ và vật tư của dòng
  'SC Batch': {
    title: 'Tạo nhanh lô',
    prefillField: 'batch_id',
    rowPrefill: { item: 'item' },
    fields: [
      { name: 'batch_id', label: 'Mã lô', type: 'Data', required: true },
      { name: 'item', label: 'Vật tư', type: 'Link', linkTo: 'SC Item', required: true },
      { name: 'expiry_date', label: 'Hạn dùng', type: 'Date', required: true },
      { name: 'manufacturing_date', label: 'Ngày sản xuất', type: 'Date' },
      { name: 'supplier_batch_no', label: 'Số lô NCC', type: 'Data' },
    ],
  },
  'SC Supplier': {
    title: 'Tạo nhanh Nhà cung cấp',
    prefillField: 'supplier_name',
    fields: [
      { name: 'supplier_name', label: 'Tên NCC', type: 'Data', required: true },
      { name: 'supplier_type', label: 'Loại NCC', type: 'Select', required: true, options: [
        { value: 'Nhà sản xuất', label: 'Nhà sản xuất' },
        { value: 'Nhà phân phối', label: 'Nhà phân phối' },
        { value: 'Đại lý', label: 'Đại lý' },
        { value: 'Khác', label: 'Khác' },
      ] },
      { name: 'tax_id', label: 'Mã số thuế', type: 'Data', required: true },
      { name: 'email_id', label: 'Email', type: 'Data', required: true },
      { name: 'mobile_no', label: 'Điện thoại', type: 'Data', required: true },
      { name: 'address', label: 'Địa chỉ', type: 'Small Text', required: true },
    ],
  },
  'SC Item': {
    title: 'Tạo nhanh Vật tư',
    prefillField: 'item_name',
    fields: [
      { name: 'item_code', label: 'Mã VT', type: 'Data', required: true },
      { name: 'item_name', label: 'Tên vật tư', type: 'Data', required: true },
      { name: 'uom', label: 'Đơn vị tồn (UOM)', type: 'Link', linkTo: 'SC UOM', required: true },
    ],
  },
  'SC Warehouse': {
    title: 'Tạo nhanh Kho',
    prefillField: 'warehouse_name',
    fields: [
      { name: 'warehouse_name', label: 'Tên kho', type: 'Data', required: true },
    ],
  },
  'SC Department': {
    title: 'Tạo nhanh Khoa/Phòng',
    prefillField: 'department_name',
    fields: [
      { name: 'department_name', label: 'Tên khoa/phòng', type: 'Data', required: true },
    ],
  },
}
