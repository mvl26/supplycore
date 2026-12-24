app_name = "supplycore"
app_title = "SupplyCore"
app_publisher = "SupplyCore Project"
app_description = "Hospital medical supply chain management — Frappe-only custom app (no ERPNext dependency)"
app_email = "info@miyano.com.vn"
app_license = "MIT"
required_apps = ["frappe/frappe"]  # ERPNext không còn bắt buộc kể từ v0.2

# ---------------------------------------------------------------------------
# Includes
# ---------------------------------------------------------------------------
app_include_css = []
app_include_js = []
web_include_css = []
web_include_js = []
doctype_js = {}

# ---------------------------------------------------------------------------
# Document Events — chỉ trên SC* DocTypes (không còn target ERPNext)
# ---------------------------------------------------------------------------
doc_events = {
    "SC Warehouse": {
        "on_update": "supplycore.utils.scope.on_warehouse_update",  # F02-BR02
        "validate": "supplycore.utils.batch_status.validate_warehouse",  # F23
        "after_insert": "supplycore.utils.batch_status.create_temp_children",  # F23-AC04
    },
    "SC Quality Inspection": {
        "on_update": "supplycore.utils.batch_status.on_qi_update",  # F23: kiểm nhập xong → kho chính / biệt trữ
    },
    "File": {
        "on_trash": "supplycore.utils.disposal.protect_files",  # F24-BR04: hồ sơ hủy lưu 10 năm
        "validate": "supplycore.utils.private_files.check_file_type",  # UX-V31-D18-02
    },
    "SC Recall Notice": {
        "on_submit": "supplycore.utils.batch_status.on_recall_submit",  # F23: Thu hồi → Biệt trữ
        "on_cancel": "supplycore.utils.batch_status.on_recall_cancel",
    },
    "SC Dispensing Request": {
        "validate": "supplycore.utils.batch_status.check_source_warehouse",  # F23-BR01
    },
    "SC Purchase Receipt": {
        "before_validate": ["supplycore.utils.item_master.set_stock_qty",  # F08-BR03
                            "supplycore.utils.receipt_docs.generate"],  # F20: danh mục chứng từ theo dòng hàng
        "on_update_after_submit": "supplycore.utils.receipt_docs.on_update_after_submit",  # F20: bổ sung sau
        "validate": ["supplycore.utils.legal.block_lines",  # F06-BR01
                     "supplycore.utils.item_master.check_doc_storage",  # F08-BR04
                     "supplycore.utils.supplier_docs.warn_pr",  # F11-E1
                     "supplycore.utils.supplier_onboarding.warn_pr",  # F12-AC02
                     "supplycore.utils.chemical.receipt_sds_reminder"],  # UX-V17-04: SDS cũ / thiếu
        "before_submit": ["supplycore.utils.legal.block_lines_on_submit",
                          "supplycore.utils.receipt_docs.before_submit",  # F20: thiếu chặn
                          "supplycore.utils.chemical.receipt_check"],  # F37: SDS, ngưỡng, Bin tương kỵ
    },
    "SC Supplier": {
        "validate": ["supplycore.utils.supplier_onboarding.validate_supplier",  # F12
                     "supplycore.utils.supplier_docs.validate_supplier"],  # F11
    },
    "SC Item": {
        "before_insert": "supplycore.utils.item_request.guard_item_insert",  # F09-AC03
        "validate": ["supplycore.utils.item_request.validate_unique",  # F09-BR01
                     "supplycore.utils.legal.validate_item",  # F06
                     "supplycore.utils.bhyt_catalog.validate_item",  # F07
                     "supplycore.utils.item_master.validate_item",  # F08
                     "supplycore.utils.chemical.item_validate"],  # F37
    },
    "Release Order": {
        "validate": "supplycore.utils.legal.block_lines",  # F06-BR01/BR02
    },
    "SC Stock Entry": {
        # Logic FEFO + SLE đã nằm trong sc_stock_entry.py controller
        "before_validate": "supplycore.utils.item_master.set_stock_qty",  # F08-BR03
        "validate": ["supplycore.utils.item_master.check_doc_storage",  # F08-BR04
                     "supplycore.utils.batch_status.check_source_warehouse",  # F23-BR01
                     "supplycore.m4_wms.api.bin_helpers.check_bin_capacity"],  # UX-D5-05
        "before_submit": "supplycore.utils.chemical.stock_entry_check",  # F37: KSĐB mục đích/người nhận, ngưỡng, Bin
        "on_submit": "supplycore.utils.batch_status.refresh_after_move",  # HDND-C-01: kho tạm hết hàng → lô Khả dụng
        "on_cancel": "supplycore.utils.batch_status.refresh_after_move",
    },

    "SC Batch": {
        "after_insert": "supplycore.m5_fefo.api.fefo_picker.register_batch",
        "validate": ["supplycore.utils.item_master.validate_batch_doc",  # F08-BR01
                     "supplycore.utils.batch_status.guard_batch_fields"],  # F23-BR02
    },
    "Bin Location": {
        "validate": "supplycore.utils.item_master.bin_validate",  # F08: đồng bộ nhiệt độ từ điều kiện bảo quản
    },
}

# F03: bộ máy duyệt dùng chung — mọi chứng từ trong supplycore.utils.approval.REGISTRY
_APPROVAL_EVENTS = {
    "validate": "supplycore.utils.approval.on_validate",      # chứng từ mới về Nháp; E4 sửa sau duyệt
    "on_update": "supplycore.utils.approval.on_update",
    "before_submit": "supplycore.utils.approval.before_submit",  # F03-BR01
}
for _dt in ("SC Purchase Order", "Framework Contract", "SC Purchase Invoice", "SC Payment Entry",
            "SC Material Request", "SC Council", "SC Supplier Quotation", "SC Disposal Request", "SC Supplier Onboarding",
            "SC Tender Plan", "SC Contract Amendment", "SC Forecast Consolidation", "SC Stock Count Campaign",
            "SC Cabinet Par Level", "SC Payment Request", "SC Supplier Reconciliation", "SC VEN Review", "SC Supplier Scorecard", "SC Consumption Norm",
            "SC Transfer Request",  # UX-R02
            "SC Dispensing Request",  # UX-V20-02
            "SC Batch Status Change",  # UX-W03
            "Procurement Plan"):  # UX-D5-04: kế hoạch mua sắm qua quy trình duyệt
    doc_events.setdefault(_dt, {}).update(_APPROVAL_EVENTS)
    # UX-P03: người duyệt không xóa chứng từ đang chờ duyệt — GỘP với on_trash sẵn có (vd F24-BR04 giữ hồ sơ hủy)
    _cur = doc_events[_dt].get("on_trash")
    doc_events[_dt]["on_trash"] = ["supplycore.utils.approval.on_trash"] + ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur]))

# F06-BR01/BR02: vật tư bị thu hồi số lưu hành / GPNK hết hạn — chạy trước bộ máy duyệt; F09-E2: vật tư ngừng sử dụng
for _dt in ("SC Purchase Order", "SC Material Request"):
    doc_events[_dt]["before_validate"] = ["supplycore.utils.item_master.set_stock_qty"]  # F08-BR03
    _v = doc_events[_dt]["validate"]
    doc_events[_dt]["validate"] = ["supplycore.utils.legal.block_lines"] + (
        ["supplycore.utils.item_request.block_discontinued"]) + (  # HDND-A-06: cả Yêu cầu vật tư
        _v if isinstance(_v, list) else [_v])
# F12-BR01/BR02: chỉ giao dịch với NCC Đã duyệt, vật tư thuộc nhóm NCC được phép — chạy trước bộ máy duyệt
for _dt in ("SC Purchase Order", "SC Supplier Quotation", "Framework Contract"):
    _v = doc_events[_dt]["validate"]
    doc_events[_dt]["validate"] = ["supplycore.utils.supplier_onboarding.check_doc"] + (_v if isinstance(_v, list) else [_v])
# HDND-A-06 (F09-E2): báo giá, hợp đồng, lệnh gọi hàng cũng chặn mã ngừng sử dụng (dòng mới / đổi mã)
for _dt in ("SC Supplier Quotation", "Framework Contract", "Release Order"):
    _v = doc_events.setdefault(_dt, {}).get("validate") or []
    doc_events[_dt]["validate"] = ["supplycore.utils.item_request.block_discontinued"] + (_v if isinstance(_v, list) else [_v])
# F06-BR04: vật tư mua sắm tập trung — PO chỉ theo hợp đồng tập trung (F15), cấm báo giá
doc_events["SC Purchase Order"]["validate"].insert(0, "supplycore.utils.legal.check_central_po")
doc_events["SC Purchase Order"]["validate"].append("supplycore.utils.chemical.block_banned")  # F37-E3
doc_events["SC Purchase Order"]["validate"].append("supplycore.utils.supplier_docs.warn_on_draft_po")  # UX-V10-01: báo ngay khi lưu
doc_events["SC Supplier Quotation"]["validate"].insert(0, "supplycore.utils.legal.block_central_quotation")
doc_events["SC Payment Entry"]["validate"] = ["supplycore.utils.supplier_docs.check_payment",  # F11-BR03
                                              doc_events["SC Payment Entry"]["validate"]]
# F11-E1/E4: NCC thiếu / hết hạn giấy tờ bắt buộc → chặn (hoặc cảnh báo) submit PO; chạy trước bộ máy duyệt
doc_events["SC Purchase Order"]["before_submit"] = ["supplycore.utils.supplier_docs.check_po",
                                                    "supplycore.utils.po_source.before_submit_po",  # F17-BR01
                                                    doc_events["SC Purchase Order"]["before_submit"]]
# F17: nguồn của dòng PO (hợp đồng / báo giá / khẩn cấp)
doc_events["SC Purchase Order"]["before_validate"].append("supplycore.utils.po_source.prepare_po")
doc_events["SC Purchase Order"]["validate"].insert(1, "supplycore.utils.po_source.validate_po")
doc_events["SC Purchase Order"].update({"on_submit": "supplycore.utils.po_source.on_po_change",
                                        "on_cancel": ["supplycore.utils.po_source.on_po_change",
                                                      "supplycore.utils.po_dispatch.on_po_cancel"],  # F19: trả dòng đề nghị
                                        "on_trash": ["supplycore.utils.approval.on_trash",  # UX-P03
                                                     "supplycore.utils.po_dispatch.on_po_trash"]})
doc_events["SC Purchase Receipt"].update({"on_submit": ["supplycore.utils.po_source.on_pr_change",
                                                        "supplycore.utils.batch_status.after_pr_submit",  # F23
                                                        "supplycore.utils.receipt_docs.on_submit",  # F20
                                                        "supplycore.utils.disposal.on_return_receipt_change",  # UX-W02
                                                        "supplycore.utils.batch_status.refresh_after_move"],  # HDND-C-01
                                          "on_cancel": ["supplycore.utils.po_source.on_pr_change",
                                                        "supplycore.utils.disposal.on_return_receipt_change",
                                                        "supplycore.utils.batch_status.refresh_after_move"]})
doc_events.setdefault("Framework Contract", {}).setdefault("validate", [])
if isinstance(doc_events["Framework Contract"]["validate"], str):
    doc_events["Framework Contract"]["validate"] = [doc_events["Framework Contract"]["validate"]]
doc_events["Framework Contract"]["validate"].append("supplycore.utils.po_source.validate_fc")

# UX-V19-01/02: tệp đính kèm của quyết định trúng thầu, hợp đồng, phụ lục để riêng tư (giấy tờ NCC xử lý trong supplier_docs)
# UX-V39-03: thêm biên bản hủy, quyết định hội đồng, báo giá, biên bản kiểm nhập, hồ sơ thanh toán / đối chiếu, thầu
for _dt in ("SC Award Decision", "Framework Contract", "SC Contract Amendment", "SC Council", "SC Disposal Request",
            "SC Supplier Quotation", "SC Receiving Inspection Record", "SC Purchase Invoice", "SC Payment Request",
            "SC Supplier Reconciliation", "SC Tender Plan", "SC Tender Package", "SC Stock Count Campaign",
            "SC Chemical Incident", "SC Environment Incident"):
    _ev = doc_events.setdefault(_dt, {})
    _cur = _ev.get("validate")
    _ev["validate"] = ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur])) + ["supplycore.utils.private_files.privatize"]

# F27: khóa kỳ — chặn tạo / sửa / hủy chứng từ kho, kế toán thuộc kỳ đã khóa (BR04 gồm SC GL Entry)
for _dt in ("SC Purchase Receipt", "SC Stock Entry", "SC Stock Reconciliation", "SC Patient Dispensing",
            "SC Disposal Request", "SC Purchase Invoice", "SC Payment Entry"):
    _ev = doc_events.setdefault(_dt, {})
    for _e in ("validate", "before_cancel"):
        _cur = _ev.get(_e)
        _ev[_e] = ["supplycore.utils.period_lock.check_doc"] + ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur]))
# UX-R8-G3-05: chứng từ đã chuyển KTT ghi sổ lùi ngày → khóa nội dung / xóa nháp (trừ KTT) cho tới khi người lập "Rút lại"
for _dt in ("SC Purchase Receipt", "SC Stock Entry", "SC Stock Reconciliation", "SC Patient Dispensing",
            "SC Disposal Request", "SC Payment Entry"):
    _ev = doc_events.setdefault(_dt, {})
    for _e, _fn in (("validate", "lock_while_pending"), ("on_trash", "block_trash_while_pending")):
        _cur = _ev.get(_e)
        _ev[_e] = ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur])) + ["supplycore.utils.backdate_post." + _fn]
# UX-V20-04 (V10-07): hủy chứng từ thì đóng cảnh báo đang mở của chứng từ đó
for _ev_name in ("on_cancel",):
    _cur = doc_events.setdefault("*", {}).get(_ev_name)
    doc_events["*"][_ev_name] = ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur])) + [
        "supplycore.utils.alerts_cleanup.resolve_for_doc"]
doc_events.setdefault("SC Stock Ledger Entry", {})["before_insert"] = ["supplycore.utils.period_lock.check_sle",
                                                                     "supplycore.utils.stock_count.check_freeze"]  # F26
doc_events["SC Stock Ledger Entry"]["after_insert"] = "supplycore.utils.stock_levels.on_sle"  # UX-B06
doc_events.setdefault("SC GL Entry", {})["before_insert"] = "supplycore.utils.period_lock.check_gl"

# F33: hóa đơn mua — chặn submit khi hóa đơn điện tử còn chênh lệch; BR02 bắt buộc phiếu nhận (cấu hình)
_ev = doc_events.setdefault("SC Purchase Invoice", {})
_cur = _ev.get("before_submit")
_ev["before_submit"] = ["supplycore.utils.einvoice.pi_before_submit"] + ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur]))

# F10-BR01: phân loại VEN chỉ đổi qua đợt rà soát
_ev = doc_events.setdefault("SC Item", {})
_cur = _ev.get("validate")
_ev["validate"] = ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur])) + ["supplycore.utils.ven.item_validate"]

# F34: phiếu chi → cập nhật đề nghị thanh toán (Đã chi một phần / Đã chi), tạm ứng hợp đồng
_ev = doc_events.setdefault("SC Payment Entry", {})
for _e in ("on_submit", "on_cancel"):
    _cur = _ev.get(_e)
    _ev[_e] = ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur])) + ["supplycore.utils.payment_request.on_pe_change"]

# F29-BR01/AC02: chỉ cấp vào tủ trực vật tư có trong cơ số hiệu lực
for _dt, _fn in (("SC Transfer Request", "guard_transfer"), ("SC Stock Entry", "guard_stock_entry")):
    _ev = doc_events.setdefault(_dt, {})
    _cur = _ev.get("validate")
    _ev["validate"] = ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur])) + [f"supplycore.utils.ward_cabinet.{_fn}"]


# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------
scheduler_events = {
    "daily": [
        "supplycore.utils.ward_cabinet.daily_replenish",  # F29
        "supplycore.utils.dept_cost.daily_budget_check",  # F32-BR03
        "supplycore.utils.payment_request.daily_due_alert",  # F34: invoice_due
        "supplycore.utils.ven.daily_check",  # F10-E1/E2: hàng V dưới dự trữ an toàn / không có hợp đồng
        "supplycore.utils.scorecard.monthly_job",  # F13: ngày đầu kỳ đánh giá → phiếu nháp cho kỳ vừa kết thúc
        "supplycore.utils.consumption_norm.refresh_status",  # F30-BR01: phiên bản định mức đến ngày hiệu lực
        "supplycore.utils.consumption_norm.monthly_norm_check",  # F30-E1: đầu tháng, tiêu hao vượt định mức tháng trước
        "supplycore.utils.his_consumption.purge_logs",  # F31-BR03: log tích hợp HIS giữ 90 ngày
        "supplycore.utils.chemical.daily_check",  # F37-E1/E2: ngưỡng tồn trữ, SDS cũ
        "supplycore.m1_contract.tasks.check_contract_expiry",
        "supplycore.m2_planning.tasks.check_reorder_levels",
        "supplycore.m3_receiving.tasks.check_return_responses",
        "supplycore.m5_fefo.api.fefo_picker.scan_expiring_batches",
        "supplycore.m11_dashboard.tasks.scan_alerts",
        "supplycore.m11_dashboard.tasks.send_daily_kpi",
        "supplycore.m11_dashboard.tasks.auto_resolve_alerts",
        "supplycore.m11_dashboard.tasks.escalate_overdue_alerts",
        "supplycore.utils.scope.daily_sync_scopes",  # F02-E2: phạm vi hết hạn
        "supplycore.utils.council.daily_update_status",  # F05: hết hiệu lực, thu hồi vai trò
        "supplycore.utils.legal.daily_check",  # F06: GPNK sắp hết hạn, số lưu hành bị thu hồi còn tồn
        "supplycore.utils.bhyt_catalog.daily_check",  # F07-E2: mã BHYT sắp hết hiệu lực
        "supplycore.utils.supplier_docs.daily_check",  # F11: giấy tờ NCC sắp hết hạn, trạng thái hồ sơ
        "supplycore.utils.po_source.daily_check",  # F17: PO khẩn cấp chưa gắn nguồn, HĐ sắp hết, báo giá hết hạn
        "supplycore.utils.batch_status.daily_check",  # F23: lô hết hạn → Tạm khóa, quá hạn kiểm nhập
        "supplycore.utils.receipt_docs.daily_check",  # F20-E2: quá hạn bổ sung chứng từ → lô Tạm khóa
        "supplycore.utils.disposal.daily_check",  # F24: đề xuất danh sách lô cần hủy
        "supplycore.utils.dept_forecast.daily_check",  # F18-E1: nhắc hạn nộp dự trù
        "supplycore.utils.contract_amendment.daily_sync",  # F16: giá phụ lục có hiệu lực hôm nay
        "supplycore.utils.supplier_onboarding.daily_check",  # F12-AC03: đến hạn đánh giá lại NCC
        "supplycore.utils.item_request.daily_check",  # F09: ngừng mã hết tồn, phiếu khẩn chưa phê chuẩn
    ],
    "weekly": [
        "supplycore.m2_planning.tasks.generate_procurement_forecast",
    ],
    "hourly": [
        "supplycore.api.webhook.flush_outbound_queue",
        "supplycore.utils.approval.check_overdue_approvals",  # F03-E2: quá SLA duyệt
        "supplycore.utils.transfer_receipt.hourly_check",  # F28-E3: chuyển kho chưa xác nhận nhận
        "supplycore.utils.einvoice.poll_mailbox",  # F33: hộp thư hóa đơn điện tử (nếu cấu hình)
        "supplycore.m2_planning.tasks.check_po_response",  # F19-E1/E4: NCC chưa phản hồi, email đơn lỗi
        "supplycore.utils.env_monitor.hourly_check",  # F25: nhắc giờ đo, báo bỏ đo
    ],
    "cron": {
        "0 1 * * *": ["supplycore.m9_stocktake.tasks.create_periodic_count"],
        "*/5 * * * *": ["supplycore.utils.urgent_request.scheduled_check"],  # UX-V31-D22-03: SLA yêu cầu khẩn (chỉ khi bật scheduler)
    },
}

# ---------------------------------------------------------------------------
# SPA route: tất cả /supplycore/* trả về same SPA shell (Vue Router xử lý)
# ---------------------------------------------------------------------------
website_route_rules = [
    {"from_route": "/supplycore/po-confirm/<token>", "to_route": "po_confirm"},  # F19: NCC xác nhận đơn (public)
    {"from_route": "/supplycore/recon-confirm/<token>", "to_route": "recon_confirm"},  # F35: NCC xác nhận công nợ (public)
    {"from_route": "/supplycore/<path:app_path>", "to_route": "supplycore"},
]

# Phục vụ /sw.js ở gốc để service worker kiểm soát được scope /supplycore/
page_renderer = ["supplycore.pwa.ServiceWorkerRenderer"]

# Khi truy cập domain root → đưa thẳng vào SPA SupplyCore (ko show Frappe Desk).
website_redirects = [
    {"source": "/", "target": "/supplycore/", "redirect_http_status": 302},
]

# ---------------------------------------------------------------------------
# Permission hooks (target SC*)
# ---------------------------------------------------------------------------
# F02: chứng từ nhiều phía — thấy nếu kho xuất HOẶC kho nhận / khoa thuộc phạm vi (BR04).
# Các field kho/khoa của những doctype này đặt ignore_user_permissions để Frappe không AND chúng.
_MULTI_SIDE = ("SC Cabinet Replenishment", "SC Stock Entry", "SC Transfer Request", "SC Dispensing Request", "SC Material Request",
               "SC Department Forecast", "SC Transfer Receipt")
permission_query_conditions = {dt: "supplycore.utils.scope.multi_side_query" for dt in _MULTI_SIDE}
permission_query_conditions["SC User Scope"] = "supplycore.utils.scope.scope_query"
has_permission = {dt: "supplycore.utils.scope.multi_side_has_permission" for dt in _MULTI_SIDE}
has_permission["SC User Scope"] = "supplycore.utils.scope.scope_has_permission"
# UX-D6-10: đơn mua theo kho đầu đơn hoặc kho dòng (gồm cả phạm vi hết hạn của D6-01)
permission_query_conditions["SC Purchase Order"] = "supplycore.utils.scope.po_query"
has_permission["SC Purchase Order"] = "supplycore.utils.scope.po_has_permission"
# UX-D6-05: lập / sửa chứng từ nhiều phía phải chạm phạm vi của người lập
for _dt in _MULTI_SIDE:
    _cur = doc_events.setdefault(_dt, {}).get("validate")
    doc_events[_dt]["validate"] = ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur])) + [
        "supplycore.utils.scope.validate_multi_side_scope"]
# UX-D6-01: phạm vi hết hạn không được xem chứng từ theo kho
for _dt in ("SC Purchase Order", "SC Purchase Receipt", "SC Stock Ledger Entry", "SC Stock Reconciliation", "Bin Location",
            "SC Disposal Request", "SC Inventory Count Sheet", "SC Batch Status Change", "SC Consumption Record",
            "Procurement Plan", "SC Investigation Report",
            # UX-RT-G3-05: các loại lộ thêm khi phạm vi hết hạn (User Permission đã gỡ)
            "SC Patient Dispensing", "SC Warehouse", "SC Environment Reading", "SC Monitoring Point",
            "SC Environment Incident", "SC Chemical Incident", "SC Cabinet Par Level", "SC Batch"):
    permission_query_conditions.setdefault(_dt, "supplycore.utils.scope.expired_scope_query")
    has_permission.setdefault(_dt, "supplycore.utils.scope.expired_scope_has_permission")
# UX-R11-G4-06: tiêu hao HIS — vai có phạm vi chỉ thấy bản ghi kho / khoa mình; bản ghi chưa có kho chỉ HIS_ADMIN / người nhập
permission_query_conditions["SC Consumption Record"] = "supplycore.utils.his_consumption.consumption_query"
has_permission["SC Consumption Record"] = "supplycore.utils.his_consumption.consumption_has_permission"
# UX-R2-G2-04 (D4-12): sổ kho — thêm loại kho đang đếm mù (gồm cả phạm vi hết hạn)
permission_query_conditions["SC Stock Ledger Entry"] = "supplycore.utils.stock_count.sle_query"
# UX-R13-G2-01: client.get theo tên đi qua has_permission — người đếm không đọc SLE / cảnh báo hạn dùng của kho đang đếm mù
has_permission["SC Stock Ledger Entry"] = "supplycore.utils.stock_count.sle_has_permission"
permission_query_conditions["Batch Expiry Alert"] = "supplycore.utils.stock_count.blind_wh_query"
has_permission["Batch Expiry Alert"] = "supplycore.utils.stock_count.blind_wh_has_permission"
# UX-R9-G2-03: vị trí kệ (current_qty) — loại kho đang đếm mù với người đếm (gồm cả phạm vi hết hạn)
permission_query_conditions["Bin Location"] = "supplycore.m4_wms.doctype.bin_location.bin_location.bin_location_query"
# UX-R6-G2-05: đếm mù — get_list / get_value bảng con phiếu đếm không trả dòng mà người hỏi là người đếm lần 1 (lộ cờ Đếm lại)
permission_query_conditions["SC ICS Item"] = "supplycore.utils.stock_count.ics_item_query"
# UX-RT-G3-04: phạm vi hết hạn không lập chứng từ mới (thông báo tiếng Việt, trước kiểm quyền mặc định không có lời)
for _dt in ("SC Purchase Order", "SC Purchase Receipt", "SC Stock Reconciliation", "SC Disposal Request", "SC Inventory Count Sheet",
            "SC Batch Status Change", "SC Consumption Record", "Procurement Plan", "SC Investigation Report", "SC Patient Dispensing",
            "SC Environment Reading", "SC Environment Incident", "SC Chemical Incident") + _MULTI_SIDE:
    _cur = doc_events.setdefault(_dt, {}).get("before_validate")
    doc_events[_dt]["before_validate"] = ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur])) + [
        "supplycore.utils.scope.block_expired_scope_create"]
# UX-V46-01: cảnh báo theo vai / người nhận
permission_query_conditions["SC Alert"] = "supplycore.utils.alert_scope.query"
has_permission["SC Alert"] = "supplycore.utils.alert_scope.has_permission"

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
fixtures = [
    {"dt": "Role", "filters": [["name", "in", [
        "SupplyCore Manager", "SupplyCore User", "SupplyCore Auditor",
        "SupplyCore Storekeeper", "SupplyCore Ward Staff",
        "SupplyCore Accountant", "SupplyCore Executive", "SupplyCore Purchaser",
        "Warehouse Officer", "QC Officer", "Pharmacy Officer", "BHYT Officer", "Department Requester",
        "SupplyCore Council Member",
    ]]]},
    {"dt": "Workflow",       "filters": [["name", "like", "SupplyCore%"]]},
    {"dt": "Workflow State", "filters": [["name", "like", "SupplyCore%"]]},
    {"dt": "Workflow Action Master", "filters": [["name", "like", "SupplyCore%"]]},
    {"dt": "Print Format",   "filters": [["module", "in", [
        "Supplycore", "M1 Contract", "M2 Planning", "M3 Receiving",
        "M4 WMS", "M5 FEFO", "M6 Transfer", "M7 Dispensing",
        "M8 Accounting", "M9 Stocktake", "M10 Traceability", "M11 Dashboard"]]]},
    {"dt": "Email Template", "filters": [["module", "like", "%Supplycore%"]]},
]

boot_session = "supplycore.boot.boot_session"
after_install = "supplycore.install.after_install"
before_uninstall = "supplycore.uninstall.before_uninstall"

# Outbound webhooks (HIS / Cổng BHYT) — runtime qua DocType "Webhook"
webhooks = []


# F04 — hàm dùng trong biểu mẫu in Jinja
jinja = {
    "methods": [f"supplycore.utils.printing.{fn}" for fn in (
        "sc_money_in_words", "sc_fmt_money", "sc_fmt_qty", "sc_fmt_date", "sc_date_line", "sc_print_header",
        "sc_signer", "sc_watermark", "sc_qty", "sc_item", "sc_setting", "sc_code128", "sc_ghs",
        "sc_period_label", "sc_forecast_left", "sc_entry_type", "sc_open_invoices", "sc_forecast_matrix", "sc_pr_inspection",
        "sc_pi_links")],  # UX-R9-G4-09
}
# PRINT-CFG: helper của mẫu in tự cấu hình (templates/sc_print/configurable.html)
jinja["methods"] += [f"supplycore.utils.print_template.{fn}" for fn in (
    "sc_print_cfg", "sc_cfg_value", "sc_cfg_table", "sc_cfg_money")]

# UX-V34-07: vai chỉ đọc không chạy nút hành động làm đổi dữ liệu (Frappe chỉ kiểm quyền đọc)
override_whitelisted_methods = {"run_doc_method": "supplycore.api.doc_method.run_doc_method",
                                "upload_file": "supplycore.api.doc_method.upload_file"}  # UX-V41-07

# UX-V41-01: tệp ở ô nhiều tệp / ô đính kèm của bảng con → gắn vào chứng từ cha để người đọc chứng từ mở được
_star = doc_events.setdefault("*", {})
_cur = _star.get("on_update")
_star["on_update"] = ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur])) + ["supplycore.utils.private_files.attach_extra"]
_cur = _star.get("on_update_after_submit")
_star["on_update_after_submit"] = ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur])) + ["supplycore.utils.private_files.attach_extra"]
_cur = _star.get("validate")
_star["validate"] = ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur])) + ["supplycore.utils.private_files.check_image_fields"]  # UX-V42-03
_star["validate"].append("supplycore.utils.stock_count.check_qty_max_any")  # UX-R10-G2-05: SL > 1e9 → câu tiếng Việt, không 500

# Trợ lý AI: dựng lại kho tri thức (tài liệu + mô tả hệ thống tự sinh) sau mỗi lần migrate
after_migrate = ["supplycore.assistant.kb.rebuild_safe"]

# UX-V31-D18-02: X-Content-Type-Options nosniff cho phản hồi của ứng dụng (kể cả tệp riêng tư /private/files)
after_request = ["supplycore.utils.private_files.nosniff"]
# Frappe v16: hook quyền của bảng con (SC ICS Item) — cài bản vá trước khi xử lý request / job
before_request = ["supplycore.utils.v16_compat.install"]
before_job = ["supplycore.utils.v16_compat.install"]

# UX-R12-G4-01/05: mẫu in tự cấu hình (SC Print Template) chạy trong sandbox Jinja riêng khi in / PDF; Print Format sinh ra
# bị sửa trực tiếp (desk/API) được kiểm lại danh sách chặn
get_print_format_template = "supplycore.utils.print_template.get_print_format_template"
_pfev = doc_events.setdefault("Print Format", {})
_cur = _pfev.get("validate")
_pfev["validate"] = ([] if not _cur else (_cur if isinstance(_cur, list) else [_cur])) + [
    "supplycore.utils.print_template.validate_print_format"]
