"""PRINT-CFG — Mẫu in người dùng tự cấu hình (SC Print Template).

Mỗi SC Print Template sinh ra một Print Format thật (custom_format=1, standard="No", module Supplycore) cùng tên với
mẫu → nút In / PDF / printview dùng đúng cơ chế cũ. Mẫu "Cấu hình nhanh" render qua templates/sc_print/configurable.html
bằng các helper sẵn có; mẫu "Nâng cao" là HTML/Jinja do Quản trị (System Manager) viết, chạy trong sandbox Jinja của Frappe.
"""

import json
import re
import sys

import frappe
from frappe import _
from frappe.utils import cint, escape_html, flt

from supplycore.utils import printing as pr

DT = "SC Print Template"
MODE_QUICK = "Cấu hình nhanh"
MODE_ADV = "Nâng cao"
MANAGER_ROLES = ("System Manager", "SupplyCore Manager")  # PRINT-CFG: như feature "settings"
ADV_ROLES = ("System Manager",)  # PRINT-CFG: chỉ Quản trị hệ thống sửa HTML/Jinja

# PRINT-CFG: chứng từ chính của app được tạo mẫu cấu hình nhanh (ngoài các doctype đã có PF-xx)
EXTRA_DOCTYPES = [
    "SC Purchase Order", "SC Purchase Receipt", "SC Purchase Invoice", "SC Material Request", "SC Stock Entry",
    "SC Patient Dispensing", "SC Dispensing Request", "SC Transfer Request", "SC Transfer Receipt", "Framework Contract",
    "SC Contract Amendment", "SC Receiving Inspection Record", "SC Quality Inspection", "SC Payment Request",
    "SC Payment Entry", "SC Disposal Request", "SC Batch Status Change", "SC Supplier Quotation",
    "SC Quotation Comparison", "SC Recall Notice", "SC Investigation Report", "SC Inventory Count Sheet",
    "SC Stock Reconciliation", "SC Stock Count Campaign", "SC Department Forecast", "SC Forecast Consolidation",
    "SC Supplier Reconciliation", "SC Item Request", "SC Tender Plan", "SC Award Decision", "SC Cabinet Replenishment",
    "SC Chemical Incident", "Procurement Plan",
]

DEFAULT_SIGNERS = {
    "SC Purchase Receipt": ["Người lập phiếu", "Người giao hàng", "Thủ kho", "Kế toán trưởng", "Thủ trưởng đơn vị"],
    "SC Stock Entry": ["Người lập phiếu", "Người nhận hàng", "Thủ kho", "Kế toán trưởng", "Thủ trưởng đơn vị"],
    "SC Dispensing Request": ["Người lĩnh", "Trưởng khoa", "Thủ kho", "Trưởng phòng Vật tư"],
    "SC Purchase Invoice": ["Người lập", "Kế toán trưởng", "Thủ trưởng đơn vị"],
    "SC Payment Entry": ["Người lập phiếu", "Thủ quỹ", "Kế toán trưởng", "Thủ trưởng đơn vị"],
    # UX-R12-G3-04/06: như PF-10 / PF-11
    "SC Payment Request": ["Người đề nghị", "Kế toán trưởng", "Thủ trưởng đơn vị"],
    "SC Supplier Reconciliation": ["Kế toán", "Kế toán trưởng", "Đại diện nhà cung cấp"],
}
# UX-R12-G3-02/03/04: mặc định riêng theo loại chứng từ (trường đầu phiếu / cột / trường tiền bằng chữ) — như mẫu chuẩn
_DEFAULT_HEAD = {
    "SC Payment Entry": ["supplier", "payment_date", "payment_method", "bank_account", "reference_no",
                         "sc_payment_request", "amount", "remarks"],
    "SC Supplier Reconciliation": ["supplier", "from_date", "to_date", "previous_reconciliation", "opening", "purchases",
                                   "returns", "payments", "other_adjustments", "closing", "supplier_closing",
                                   "difference"],
}
_DEFAULT_HEAD_LABEL = {  # nhãn rõ nghĩa trên bản in (meta ngắn gọn)
    ("SC Supplier Reconciliation", "opening"): "Số dư đầu kỳ (theo BV)",
    ("SC Supplier Reconciliation", "purchases"): "Phát sinh tăng (mua trong kỳ)",
    ("SC Supplier Reconciliation", "returns"): "Giảm do trả hàng / giảm trừ",
    ("SC Supplier Reconciliation", "payments"): "Giảm do đã thanh toán",
    ("SC Supplier Reconciliation", "other_adjustments"): "Điều chỉnh khác",
    ("SC Supplier Reconciliation", "closing"): "Số dư cuối kỳ (theo BV)",
    ("SC Supplier Reconciliation", "supplier_closing"): "Số dư cuối kỳ (theo NCC)",
    ("SC Supplier Reconciliation", "difference"): "Chênh lệch (BV − NCC)",
    ("SC Payment Entry", "amount"): "Số tiền chi",
    ("SC Payment Entry", "remarks"): "Nội dung chi",
}
_DEFAULT_COLS = {
    "SC Purchase Invoice": ["item_name", "uom", "qty", "rate", "vat_rate", "amount"],
}
_DEFAULT_MONEY = {"SC Purchase Invoice": "grand_total", "SC Payment Entry": "amount",
                  "SC Payment Request": "net_total", "SC Supplier Reconciliation": "closing"}
# UX-R12-G3-03: nhãn trường meta còn tiếng Anh / viết tắt → nhãn tiếng Việt trên bản in
_LABEL_VI = {"PI": "Hóa đơn mua", "UOM": "ĐVT", "Status": "Trạng thái", "Amended From": "Sửa đổi từ",
             "PO Item ref": "Dòng đơn mua", "PR Item ref": "Dòng phiếu nhập",
             # UX-R12-G2-03: nhãn meta phiếu kho / lô / kiểm kê còn tiếng Anh
             "Ngày posting": "Ngày ghi sổ", "Giờ posting": "Giờ ghi sổ", "Loại giao dịch": "Loại phiếu",
             "Đã sử dụng (PO submitted)": "Đã sử dụng (đơn mua đã duyệt)",  # UX-R13-G3-03
             "Đang gọi (RO Approved)": "Đang gọi hàng (lệnh gọi hàng đã duyệt)",
             # UX-R13-G2-04: nhãn còn tiếng Anh của sổ kho / ô kệ / vật tư (panel xem nhanh)
             "Δ Qty": "SL thay đổi", "Δ Stock Value": "Giá trị tồn thay đổi", "Giá trị tồn sau GD": "Giá trị tồn sau giao dịch",
             "Bin": "Ô kệ", "Mã bin": "Mã ô kệ", "Barcode bin": "Mã vạch ô kệ", "Zone (khu)": "Khu", "Aisle (lối)": "Lối",
             "Rack (giá)": "Giá", "Shelf (kệ)": "Kệ", "Level (tầng)": "Tầng", "Nhiệt độ min (°C)": "Nhiệt độ thấp nhất (°C)",
             "Nhiệt độ max (°C)": "Nhiệt độ cao nhất (°C)", "Đơn vị tồn kho (stock UOM)": "Đơn vị tồn kho",
             "Tỷ lệ chiếm dụng (%)": "Tỷ lệ lấp đầy (%)", "Detail row name": "Dòng chi tiết",
             "Batch ID": "Mã lô", "Batch": "Lô", "Batch No": "Lô", "QC status": "Trạng thái KCS",
             "Source Bin": "Ô lấy hàng", "Target Bin": "Ô cất hàng", "Barcode lô": "Mã vạch lô", "NCC": "Nhà cung cấp",
             "Items": "Danh sách vật tư", "SC Transfer Request": "Yêu cầu chuyển kho",
             "SC Recall Notice": "Lệnh thu hồi", "PDA Session ID": "Phiên PDA", "Disabled": "Ngừng dùng",
             "FEFO Override": "Bỏ qua FEFO", "Manager xác nhận": "Quản lý xác nhận", "Tên VT": "Tên vật tư",
             "Mã VT": "Mã vật tư", "SL": "Số lượng", "Tổng items": "Tổng số dòng", "Items chênh lệch": "Số dòng chênh",
             "Tổng Δ qty": "Tổng chênh lệch SL", "Tổng Δ giá trị": "Tổng chênh lệch giá trị", "Zone bin": "Khu kệ",
             "SR đã tạo": "Phiếu điều chỉnh tồn", "Ẩn system_qty khi in": "Ẩn tồn sổ khi in",
             "Block (recall hoặc lý do khác)": "Khóa lô", "CoA (Certificate of Analysis)": "Phiếu kiểm nghiệm (CoA)"}
# UX-R12-G2-03: nhãn theo tên trường (dùng khi nhãn meta không có trong _LABEL_VI)
_FIELD_VI = {"posting_date": "Ngày ghi sổ", "posting_time": "Giờ ghi sổ", "uom": "ĐVT", "stock_uom": "ĐVT gốc",
             "batch": "Lô", "batch_no": "Lô", "qc_status": "Trạng thái KCS", "expiry_date": "Hạn dùng",
             "item": "Mã vật tư", "item_code": "Mã vật tư", "item_name": "Tên vật tư", "bin_location": "Ô kệ",
             "source_bin": "Ô lấy hàng", "target_bin": "Ô cất hàng", "entry_type": "Loại phiếu",
             "system_qty": "Tồn sổ", "book_qty": "Tồn sổ", "actual_qty": "SL đếm lần 1",
             "recount_actual_qty": "SL đếm lại", "counted_by_1": "Người đếm 1", "counted_by_2": "Người đếm 2"}
# UX-R12-G2-03: cột tính sẵn (không phải trường của bảng con) — "Hạn dùng" của lô trên dòng
VIRTUAL_COLS = {"__expiry": "Hạn dùng"}
# UX-R12-G3-03: giá trị Select lưu tiếng Anh → nhãn tiếng Việt (như Vue modules.js / PF-26)
_SELECT_VI = {
    "Bank Transfer": "Chuyển khoản", "Cash": "Tiền mặt", "Check": "Séc", "Cheque": "Séc", "Credit Card": "Thẻ tín dụng",
    "Other": "Khác", "Material Receipt": "Nhập kho", "Material Issue": "Xuất kho", "Material Transfer": "Chuyển kho",
    "Manufacture": "Sản xuất", "Repack": "Đóng gói lại", "Match": "Khớp", "Mismatch": "Lệch",
    "Force Approved": "Chấp nhận chênh lệch", "Not Applicable": "Không áp dụng", "Pending": "Chờ xử lý",
    "Draft": "Nháp", "Pending Approval": "Chờ duyệt", "Approved": "Đã duyệt", "Partly Paid": "Đã trả một phần",
    "Paid": "Đã thanh toán", "Overdue": "Quá hạn", "Cancelled": "Đã hủy", "Cleared": "Đã ghi sổ", "Submitted": "Đã ghi sổ",
    "Completed": "Hoàn thành", "Rejected": "Từ chối", "Manager": "Trưởng phòng", "Executive": "Giám đốc",
    "Auto": "Tự động", "Routine": "Thường xuyên", "Urgent": "Khẩn", "Emergency": "Khẩn cấp", "Open": "Đang mở",
    "Closed": "Đã đóng", "Yes": "Có", "No": "Không",
    # UX-R12-G2-03: trạng thái KCS / lô / kho
    "Pass": "Đạt", "Passed": "Đạt", "Fail": "Không đạt", "Failed": "Không đạt", "Conditional": "Có điều kiện",
    "Partial Pass": "Đạt một phần", "Quarantine": "Biệt trữ", "Accepted": "Đã chấp nhận", "Accept": "Chấp nhận",
    "In Progress": "Đang xử lý", "In Transit": "Đang chuyển", "Received": "Đã nhận",
    "Partially Received": "Nhận một phần", "Issued": "Đã xuất", "Partially Issued": "Xuất một phần",
    "Expired": "Hết hạn", "Active": "Đang dùng", "Damage": "Hư hỏng", "Return to Supplier": "Trả nhà cung cấp",
    "Destroy": "Tiêu hủy", "Destroyed": "Đã tiêu hủy", "Counting Error": "Lỗi đếm", "Receiving Error": "Lỗi nhận hàng",
    "Theft": "Mất cắp", "Stock Loss": "Hao hụt", "Write Off": "Xóa sổ", "Counted": "Đã đếm", "Resolved": "Đã xử lý",
    "Empty": "Trống", "In Use": "Đang dùng", "Full": "Đầy",
    # UX-R13-G3-03: giá trị lựa chọn còn tiếng Anh trên cửa sổ xem nhanh (peek) của mọi loại chứng từ
    "Return": "Trả hàng", "Pending Supplier Response": "Chờ NCC xử lý", "Refunded": "NCC đã hoàn tiền",
    "Replaced": "NCC đã đổi hàng", "Sent to Supplier": "Đã gửi NCC", "Ordered": "Đã đặt hàng", "Converted": "Đã chuyển",
    "Exhausted": "Đã dùng hết", "Liquidated": "Đã thanh lý", "Terminated": "Đã chấm dứt", "Generated": "Đã tạo",
    "Reconciled": "Đã đối chiếu", "Review Requested": "Yêu cầu xem lại", "Dispensed": "Đã cấp phát",
    "Investigating": "Đang điều tra", "On Hold": "Tạm giữ", "Conditional Accept": "Chấp nhận có điều kiện",
    "Request Replacement": "Yêu cầu đổi hàng", "Manager Review": "Trưởng phòng duyệt",
    "Executive Review": "Giám đốc duyệt", "Purchase": "Mua hàng", "Internal Transfer": "Chuyển nội bộ",
    "Replenishment": "Bổ sung cơ số", "Return to Main": "Trả về kho chính", "Main": "Kho chính", "Sub": "Kho phụ",
    "Department": "Kho khoa", "Transit": "Kho trung chuyển", "Critical": "Nghiêm trọng", "Warning": "Cảnh báo",
    "Info": "Thông tin", "Mandatory": "Bắt buộc", "Voluntary": "Tự nguyện", "Precautionary": "Phòng ngừa",
    "Class I (Critical)": "Loại I (nghiêm trọng)", "Class II (High)": "Loại II (cao)", "Class III (Low)": "Loại III (thấp)",
    "Manual": "Nhập tay", "HIS Import": "Nhập từ HIS", "Monthly": "Hằng tháng", "Quarterly": "Hằng quý",
    "Yearly": "Hằng năm", "Weekly": "Hằng tuần", "Daily": "Hằng ngày", "Adhoc": "Đột xuất",
    "All Items": "Tất cả vật tư", "By Item Group": "Theo nhóm vật tư", "By Zone": "Theo khu",  # UX-R13-G2-04
    "Weighted Average": "Bình quân gia quyền", "Patient-Specific": "Theo người bệnh", "Email": "Email",
}
# UX-R13-G3-03: giá trị lựa chọn có nghĩa riêng theo trường (ưu tiên hơn _SELECT_VI)
_SELECT_FIELD_VI = {"qc_status": {"Conditional": "Đạt có điều kiện", "Accepted": "Đạt", "Rejected": "Không đạt",
                                  "Pending": "Chờ KCS"},
                    "overall_status": {"Conditional": "Đạt có điều kiện", "Accepted": "Đạt", "Rejected": "Không đạt",
                                       "Pending": "Chờ KCS"}}
_LAYOUT = {"Section Break", "Column Break", "Tab Break", "HTML", "Button", "Image", "Fold", "Heading"}
_SKIP_HEADER = {"naming_series", "amended_from", "status", "docstatus", "workflow_state", "approval_steps", "attachments"}
_MONEY_GUESS = ("grand_total", "rounded_total", "total_amount", "net_total", "total_value", "amount_total", "total",
                "amount", "paid_amount")  # UX-R12-G3-03: phiếu chi (amount)
_PAPER = {"A4 dọc": ("A4", False), "A4 ngang": ("A4", True), "A5 dọc": ("A5", False), "A5 ngang": ("A5", True)}
# UX-R12-G2-04: khổ nhãn (rộng × cao, mm) cho nhãn lô / nhãn vật tư
LABEL_PAPER = {"Nhãn 50×30 mm": (50, 30), "Nhãn 70×40 mm": (70, 40), "Nhãn 100×50 mm": (100, 50)}


def is_manager(user=None):
    return bool(set(frappe.get_roles(user)) & set(MANAGER_ROLES))


def is_adv_admin(user=None):
    user = user or frappe.session.user
    return user == "Administrator" or bool(set(frappe.get_roles(user)) & set(ADV_ROLES))


def check_manager():
    if not is_manager():
        frappe.throw(_("Chỉ Trưởng phòng Vật tư hoặc Quản trị hệ thống được cấu hình mẫu in."), frappe.PermissionError)


def _json(v, default):
    if v in (None, ""):
        return default
    if isinstance(v, (list, dict)):
        return v
    try:
        return json.loads(v)
    except Exception:
        return default


_MIXED_VI = [(re.compile(r"\b" + re.escape(k) + r"\b"), v) for k, v in (
    ("Stock Entry", "phiếu kho"), ("Return", "trả hàng"), ("PR", "phiếu nhập"), ("PO", "đơn mua"), ("PI", "hóa đơn mua"),
    ("RO", "lệnh gọi hàng"), ("TR", "yêu cầu chuyển kho"), ("QC", "KCS"), ("Manager", "Trưởng phòng"), ("block", "khóa"),
    ("Bin", "ô kệ"), ("qty", "SL"), ("submitted", "đã duyệt"), ("Approved", "đã duyệt"))]


def _label(df):
    return vi_label(df.label, df.fieldname)


def vi_label(label, fieldname=None):
    """UX-R13-G3-03: nhãn trường tiếng Việt dùng chung (mẫu in, cửa sổ xem nhanh)."""
    lab = label or fieldname or ""
    if lab in _LABEL_VI:
        return _LABEL_VI[lab]  # UX-R12-G3-03
    t = _(lab)
    # UX-R12-G2-03: nhãn còn tiếng Anh / chữ "posting" (chưa có bản dịch vi) → nhãn theo tên trường
    if fieldname in _FIELD_VI and (t == lab and (lab.isascii() or "posting" in lab.lower())):
        return _FIELD_VI[fieldname]
    if not t.isascii():  # UX-R13-G3-03: nhãn tiếng Việt còn sót từ tiếng Anh / viết tắt ("Trạng thái Return", "Trả của PR")
        for pat, vi in _MIXED_VI:
            t = pat.sub(vi, t)
    return t


def vi_select(value, fieldname=None):
    """UX-R13-G3-03: giá trị Select lưu tiếng Anh → nhãn tiếng Việt (theo trường trước, rồi bảng chung, rồi bản dịch)."""
    if value in (None, ""):
        return ""
    v = str(value)
    return (_SELECT_FIELD_VI.get(fieldname) or {}).get(v) or _SELECT_VI.get(v) or _(v)


# ---------------------------------------------------------------------------
# Meta: trường đầu phiếu / bảng con / trường tiền cho màn cấu hình
# ---------------------------------------------------------------------------
def field_options(doctype):
    meta = frappe.get_meta(doctype)
    head, tables, money = [], [], []
    for df in meta.fields:
        if df.fieldtype in _LAYOUT or df.fieldtype in ("JSON", "Code", "Password", "Attach", "Attach Image", "Signature"):
            continue
        if df.fieldtype in ("Table", "Table MultiSelect"):
            if df.fieldtype == "Table" and df.options:
                tables.append({"fieldname": df.fieldname, "label": _label(df), "fields": _child_fields(df.options)})
            continue
        head.append({"fieldname": df.fieldname, "label": _label(df), "fieldtype": df.fieldtype})
        if df.fieldtype == "Currency":
            money.append({"fieldname": df.fieldname, "label": _label(df)})
    return {"header_fields": head, "tables": tables, "money_fields": money,
            "condition_fields": condition_fields(doctype), "label_papers": list(LABEL_PAPER)}


def condition_fields(doctype):
    """UX-R12-G2-02: trường dùng làm điều kiện áp dụng mẫu (Select / Check của chứng từ: entry_type, is_return…)."""
    out = []
    for df in frappe.get_meta(doctype).fields:
        if df.fieldtype == "Select" and df.options and df.fieldname not in ("naming_series", "workflow_state"):
            vals = [v for v in df.options.split("\n") if v.strip()]
            if 1 < len(vals) <= 30:
                out.append({"fieldname": df.fieldname, "label": _label(df),
                            "options": [{"value": v, "label": _SELECT_VI.get(v) or _(v)} for v in vals]})
        elif df.fieldtype == "Check" and not df.hidden and df.fieldname in ("is_return", "is_emergency", "is_urgent",
                                                                             "is_opening", "sc_is_chemical"):
            out.append({"fieldname": df.fieldname, "label": _label(df),
                        "options": [{"value": "1", "label": "Có"}, {"value": "0", "label": "Không"}]})
    return out


def _batch_field(cmeta):
    """Trường lô (Link SC Batch) của bảng con, nếu có."""
    for fn in ("batch", "batch_no"):
        df = cmeta.get_field(fn)
        if df and df.fieldtype == "Link" and df.options == "SC Batch":
            return fn
    return None


def _child_fields(child_dt):
    out = []
    cmeta = frappe.get_meta(child_dt)
    for df in cmeta.fields:
        if df.fieldtype in _LAYOUT or df.fieldtype in ("Table", "Table MultiSelect", "JSON", "Code", "Password"):
            continue
        out.append({"fieldname": df.fieldname, "label": _label(df), "fieldtype": df.fieldtype})
    if _batch_field(cmeta) and not cmeta.get_field("expiry_date"):  # UX-R12-G2-03: cột tính sẵn Hạn dùng của lô
        out.append({"fieldname": "__expiry", "label": VIRTUAL_COLS["__expiry"], "fieldtype": "Date"})
    return out


def default_config(doctype, based_on=None):
    """Cấu hình nhanh mặc định dựng từ meta (dùng khi tạo mẫu mới / sao chép mẫu chuẩn)."""
    meta = frappe.get_meta(doctype)
    from supplycore.utils.scope import _dt_label
    title = _dt_label(doctype)
    if based_on:
        title = re.sub(r"^PF-\d+\w?\s*", "", based_on).strip() or title
    head = []
    for df in meta.fields:
        if df.fieldtype in _LAYOUT or df.fieldtype in ("Table", "Table MultiSelect", "JSON", "Code", "Check", "Attach",
                                                        "Long Text", "Text Editor", "Datetime", "Currency") \
                or df.fieldname in _SKIP_HEADER or df.hidden:
            continue
        if df.in_list_view or df.in_standard_filter or df.bold or df.reqd:
            head.append({"fieldname": df.fieldname, "label": _label(df)})
        if len(head) >= 6:
            break
    if doctype in _DEFAULT_HEAD:  # UX-R12-G3-03/04
        head = [{"fieldname": fn, "label": _DEFAULT_HEAD_LABEL.get((doctype, fn)) or _label(meta.get_field(fn)),
                 **({"show_empty": 1} if meta.get_field(fn).fieldtype == "Currency" else {})}
                for fn in _DEFAULT_HEAD[doctype] if meta.get_field(fn)]
    table = next((df for df in meta.fields if df.fieldtype == "Table" and df.fieldname == "items"), None) \
        or next((df for df in meta.fields if df.fieldtype == "Table"), None)
    cols = []
    if table:
        cmeta = frappe.get_meta(table.options)
        cands = [df for df in cmeta.fields if df.fieldtype not in _LAYOUT and not df.hidden
                 and df.fieldtype not in ("Table", "JSON", "Code", "Check")]
        picked = [df for df in cands if df.in_list_view] or cands[:6]
        if doctype in _DEFAULT_COLS:  # UX-R12-G3-02: hóa đơn mua như PF-25 + cột thuế suất dòng
            picked = [cmeta.get_field(fn) for fn in _DEFAULT_COLS[doctype] if cmeta.get_field(fn)]
        # tiền và đơn giá luôn có nếu bảng có
        for fn in ("uom", "rate", "amount"):
            df = cmeta.get_field(fn)
            if df and df not in picked:
                picked.append(df)
        order = {df.fieldname: i for i, df in enumerate(cmeta.fields)}
        if doctype not in _DEFAULT_COLS:
            picked.sort(key=lambda d: order.get(d.fieldname, 999))
        cols = [{"fieldname": "__idx", "label": "STT"}] + [{"fieldname": df.fieldname, "label": _label(df)} for df in picked[:9]]
    money = _DEFAULT_MONEY.get(doctype) if meta.get_field(_DEFAULT_MONEY.get(doctype) or "") else None  # UX-R12-G3-02
    money = money or next((fn for fn in _MONEY_GUESS if (meta.get_field(fn)
                                                         and meta.get_field(fn).fieldtype == "Currency")), None)
    signers = DEFAULT_SIGNERS.get(doctype) or ["Người lập", "Thủ trưởng đơn vị"]
    cfg = {
        "doc_type": doctype, "mode": MODE_QUICK, "title": title, "subtitle": "", "form_no": "", "form_symbol": "",
        "paper": "A4 dọc", "font_size": 12.5, "margin_top": 12, "margin_right": 12, "margin_bottom": 14, "margin_left": 14,
        "show_logo": 1, "show_parent_agency": 1, "show_hospital_name": 1, "show_address": 1, "show_tax_id": 0,
        "show_watermark": 1 if meta.is_submittable else 0,  # UX-R12-G2-04: hình mờ chỉ cho chứng từ có ghi sổ
        "header_fields": head, "item_table": table.fieldname if table else "", "columns": cols,
        "show_totals": 1, "show_money_words": 1 if money else 0, "money_field": money or "",
        "signers": [{"title": s, "name": ""} for s in signers], "show_signer_name": 1, "show_sign_hint": 1,
        "show_date_line": 1, "footer_note": "", "based_on": based_on or "", "condition_field": "", "condition_value": "",
        "show_barcode": 0, "show_ghs": 0,
    }
    _apply_spec(cfg, meta, based_on)
    return cfg


# UX-R12-G2-03: cấu hình đề xuất giống mẫu chuẩn (cột, mẫu số, chữ ký) khi "Tạo mẫu từ mẫu chuẩn" — theo loại chứng từ và
# mẫu chuẩn gốc (tiền tố PF-xx). Khóa (doctype, "PF-xx" | None); None = mọi mẫu gốc của doctype.
# UX-R12-G2-02: "condition" = điều kiện áp dụng mặc định (trường Select, giá trị) — phiếu xuất / phiếu chuyển tách mẫu.
_SPECS = {
    ("SC Stock Entry", "PF-02"): {
        "title": "Phiếu xuất kho", "form_no": "C31-HD",
        "head": [("entry_type", "Loại xuất"), ("posting_date", "Ngày ghi sổ"), ("from_warehouse", "Xuất tại kho"),
                 ("to_warehouse", "Nơi nhận"), ("remarks", "Lý do")],
        "table": "items",
        "cols": [("__idx", "STT"), ("item", "Mã"), ("item_name", "Tên vật tư"), ("uom", "ĐVT"), ("batch", "Lô"),
                 ("__expiry", "Hạn dùng"), ("qty", "Số lượng"), ("valuation_rate", "Đơn giá"), ("amount", "Thành tiền")],
        "signers": ["Người lập", "Người nhận", "Thủ kho", "Kế toán trưởng"], "money": "total_value",
        "condition": ("entry_type", ["Material Issue"]),
    },
    ("SC Stock Entry", "PF-03"): {
        "title": "Phiếu chuyển kho",
        "head": [("posting_date", "Ngày ghi sổ"), ("from_warehouse", "Kho xuất"), ("to_warehouse", "Kho nhận"),
                 ("transfer_request", "Yêu cầu chuyển"), ("remarks", "Ghi chú")],
        "table": "items",
        "cols": [("__idx", "STT"), ("item", "Mã"), ("item_name", "Tên vật tư"), ("uom", "ĐVT"), ("batch", "Lô"),
                 ("__expiry", "Hạn dùng"), ("qty", "SL xuất")],
        "signers": ["Bên giao", "Bên nhận", "Trưởng khoa Dược"], "money": "", "totals": 0,
        "condition": ("entry_type", ["Material Transfer"]),
    },
    ("SC Stock Entry", None): {
        "head": [("entry_type", "Loại phiếu"), ("posting_date", "Ngày ghi sổ"), ("from_warehouse", "Kho xuất"),
                 ("to_warehouse", "Kho nhận"), ("remarks", "Ghi chú")],
        "table": "items",
        "cols": [("__idx", "STT"), ("item", "Mã"), ("item_name", "Tên vật tư"), ("uom", "ĐVT"), ("batch", "Lô"),
                 ("__expiry", "Hạn dùng"), ("qty", "Số lượng"), ("valuation_rate", "Đơn giá"), ("amount", "Thành tiền")],
    },
    ("SC Inventory Count Sheet", None): {
        "title": "Biên bản kiểm kê",
        "head": [("count_date", "Ngày kiểm kê"), ("warehouse", "Kho"), ("campaign", "Đợt kiểm kê"),
                 ("counted_by", "Thủ kho đếm"), ("remarks", "Ghi chú")],
        "table": "items",
        "cols": [("__idx", "STT"), ("item", "Mã"), ("item_name", "Tên vật tư"), ("uom", "ĐVT"), ("batch", "Lô"),
                 ("__expiry", "Hạn dùng"), ("system_qty", "Sổ sách"), ("final_qty", "Thực tế"),  # UX-R13-G2-03: SL chốt
                 ("difference", "Chênh"), ("variance_value", "Giá trị chênh"), ("reason", "Nguyên nhân")],
        "signers": ["Người kiểm đếm", "Thủ kho", "Kế toán", "Trưởng khoa Dược"], "money": "", "totals": 1,
    },
    ("SC Stock Count Campaign", None): {
        "title": "Biên bản kiểm kê vật tư",
        "head": [("title", "Đợt kiểm kê"), ("campaign_type", "Hình thức"), ("cutoff_time", "Chốt sổ lúc"),
                 ("council", "Hội đồng kiểm kê"), ("status", "Trạng thái")],
        "table": "book_lines",
        "cols": [("__idx", "STT"), ("warehouse", "Kho"), ("item", "Mã"), ("batch", "Lô"), ("__expiry", "Hạn dùng"),
                 ("book_qty", "Tồn sổ tại thời điểm chốt")],
        "signers": ["Người kiểm đếm", "Thủ kho", "Kế toán", "Trưởng khoa Dược"], "money": "", "totals": 0,
    },
    # UX-R13-G1-C04: yêu cầu vật tư như PF-27 (cột SL đã cấp chỉ có ở mẫu chuẩn — tính từ đơn mua đã duyệt)
    ("SC Material Request", None): {
        "title": "Phiếu yêu cầu vật tư",
        "head": [("department", "Khoa / phòng yêu cầu"), ("warehouse", "Kho nhận"), ("transaction_date", "Ngày yêu cầu"),
                 ("schedule_date", "Ngày cần"), ("requested_by_name", "Người lập"), ("reason", "Lý do")],
        "table": "items",
        "cols": [("__idx", "STT"), ("item", "Mã vật tư"), ("item_name", "Tên vật tư"), ("uom", "ĐVT"), ("qty", "SL yêu cầu"),
                 ("remarks", "Ghi chú")],
        "signers": ["Người lập", "Trưởng khoa", "Thủ kho"], "money": "", "totals": 1,
    },
    ("SC Batch", None): {
        "title": "", "paper": "Nhãn 50×30 mm", "font_size": 9, "margins": (1, 1, 1, 1),
        "head": [("item", "Mã VT"), ("item_name", "Tên VT"), ("supplier_batch_no", "Lô NCC"), ("expiry_date", "HD")],
        "table": "", "cols": [], "signers": [], "money": "", "totals": 0, "label": True,
    },
}


def _apply_spec(cfg, meta, based_on):
    m = re.match(r"^(PF-\d+)", based_on or "")
    exact = _SPECS.get((meta.name, m.group(1))) if m else None
    spec = exact or _SPECS.get((meta.name, None))
    if not spec:
        return
    if spec.get("title") and (exact or not based_on):
        cfg["title"] = spec["title"]
    if spec.get("label"):
        cfg["title"] = spec.get("title") or ""
    if spec.get("form_no"):
        cfg["form_no"] = spec["form_no"]
    if "head" in spec:
        cfg["header_fields"] = [{"fieldname": fn, "label": lab} for fn, lab in spec["head"] if meta.get_field(fn)]
    if "table" in spec:
        tdf = meta.get_field(spec["table"]) if spec["table"] else None
        cfg["item_table"] = tdf.fieldname if tdf and tdf.fieldtype == "Table" else ""
        cols = []
        if cfg["item_table"]:
            ok = {f["fieldname"] for f in _child_fields(tdf.options)} | {"__idx"}
            cols = [{"fieldname": fn, "label": lab} for fn, lab in spec.get("cols") or [] if fn in ok]
        cfg["columns"] = cols
    if "signers" in spec:
        cfg["signers"] = [{"title": s, "name": ""} for s in spec["signers"]]
    if "money" in spec:
        money = spec["money"] if spec["money"] and meta.get_field(spec["money"]) else ""
        cfg["money_field"], cfg["show_money_words"] = money, 1 if money else 0
    if "totals" in spec:
        cfg["show_totals"] = spec["totals"]
    if spec.get("condition"):
        cfg["condition_field"], vals = spec["condition"][0], spec["condition"][1]
        cfg["condition_value"] = "\n".join(vals)
    if spec.get("paper"):
        cfg["paper"] = spec["paper"]
    if spec.get("font_size"):
        cfg["font_size"] = spec["font_size"]
    if spec.get("margins"):
        cfg["margin_top"], cfg["margin_right"], cfg["margin_bottom"], cfg["margin_left"] = spec["margins"]
    if spec.get("label"):  # UX-R12-G2-04: nhãn — mã vạch + GHS, không tiêu đề đơn vị / ngày / chữ ký / hình mờ
        cfg.update(show_barcode=1, show_ghs=1, show_logo=0, show_parent_agency=0, show_hospital_name=0,
                   show_address=0, show_tax_id=0, show_watermark=0, show_date_line=0, show_sign_hint=0,
                   show_signer_name=0, show_totals=0, show_money_words=0)


def standard_html(print_format):
    """Nội dung HTML/Jinja của mẫu chuẩn — mở rộng {% include "templates/sc_print/…" %} để sửa được (chế độ nâng cao)."""
    html = frappe.db.get_value("Print Format", print_format, "html") or ""

    def _inc(m):
        path = m.group(1)
        try:
            with open(frappe.get_app_path("supplycore", path), encoding="utf-8") as fh:
                return fh.read()
        except Exception:
            return m.group(0)
    html = re.sub(r"""\{%-?\s*include\s+["'](templates/sc_print/[\w./-]+)["']\s*-?%\}""", _inc, html)
    # UX-R12-G4-05: mẫu nâng cao không gọi được frappe.db / get_doc / get_all → đổi sang helper kiểm quyền người in
    for a, b in (("frappe.db.get_value(", "sc_get_value("), ("frappe.get_doc(", "sc_get_doc("),
                 ("frappe.get_all(", "sc_get_all(")):
        html = html.replace(a, b)
    return html


# ---------------------------------------------------------------------------
# Cấu hình → dict dùng trong configurable.html
# ---------------------------------------------------------------------------
def _int(v, d):
    return d if v in (None, "") else cint(v)


def cfg_from(src):
    g = (src.get if hasattr(src, "get") else (lambda k, d=None: getattr(src, k, d)))
    size, land = _PAPER.get(g("paper") or "A4 dọc", ("A4", False))
    lbl = LABEL_PAPER.get(g("paper") or "")  # UX-R12-G2-04: khổ nhãn
    return frappe._dict(
        name=g("name"), doc_type=g("doc_type"), title=g("title") or "", subtitle=g("subtitle") or "",
        is_label=1 if lbl else 0, label_w=lbl[0] if lbl else 0, label_h=lbl[1] if lbl else 0,
        show_barcode=cint(g("show_barcode")), show_ghs=cint(g("show_ghs")),
        condition_field=g("condition_field") or "", condition_value=g("condition_value") or "",
        form_no=g("form_no") or "", form_symbol=g("form_symbol") or "", page_size=size, landscape=land,
        font_size=flt(g("font_size")) or 12.5,
        margins=[_int(g("margin_top"), 12), _int(g("margin_right"), 12), _int(g("margin_bottom"), 14),
                 _int(g("margin_left"), 14)],
        show_logo=cint(g("show_logo")), show_parent_agency=cint(g("show_parent_agency")),
        show_hospital_name=cint(g("show_hospital_name")), show_address=cint(g("show_address")),
        show_tax_id=cint(g("show_tax_id")), show_watermark=cint(g("show_watermark")),
        header_fields=_json(g("header_fields"), []), item_table=g("item_table") or "", columns=_json(g("columns"), []),
        show_totals=cint(g("show_totals")), show_money_words=cint(g("show_money_words")), money_field=g("money_field") or "",
        signers=_json(g("signers"), []), show_signer_name=cint(g("show_signer_name")), show_sign_hint=cint(g("show_sign_hint")),
        show_date_line=cint(g("show_date_line")), footer_note=g("footer_note") or "",
    )


def sc_print_cfg(name):
    """Jinja: cấu hình của SC Print Template (đọc không cần quyền — người in chỉ cần quyền đọc chứng từ)."""
    return cfg_from(frappe.get_cached_doc(DT, name))


def _fmt(df, v, doc=None, link_title=False):
    if v in (None, ""):
        return ""
    ft = df.fieldtype if df else None
    if ft == "Date":
        return pr.fmt_date(v)
    if ft == "Datetime":
        from frappe.utils import get_datetime
        d = get_datetime(v)
        return d.strftime("%H:%M %d/%m/%Y") if d else ""
    if ft == "Currency":
        return pr.fmt_money(v)
    if ft in ("Float", "Int"):
        return pr.fmt_qty(v)
    if ft == "Percent":
        return pr.fmt_qty(v) + "%"
    if ft == "Check":
        return "Có" if cint(v) else ""
    if ft in ("Select",):
        return escape_html(vi_select(v, df.fieldname))  # UX-R12-G3-03 / UX-R13-G3-03
    if ft == "Link" and df.options == "User":  # UX-R12-G2-03: người đếm / người lập in họ tên, không in email
        return escape_html(frappe.db.get_value("User", v, "full_name") or str(v))
    if ft == "Link" and df.options == "SC Item":  # UX-R12-G2-03: "Mã VT" in mã (tên vật tư là trường riêng)
        return escape_html(str(v))
    if ft == "Link" and df.options and link_title:
        try:
            m = frappe.get_meta(df.options)
            # UX-R12-G3-04: chứng từ liên kết (đề nghị TT, biên bản kỳ trước…) in số chứng từ, không in tên NCC
            tf = m.title_field if m.title_field and m.title_field != "name" and not m.is_submittable else None
            t = frappe.db.get_value(df.options, v, tf) if tf else None
            if t and t != v:
                return escape_html(f"{t}")
        except Exception:
            pass
    s = escape_html(str(v))
    return s.replace("\n", "<br>")


def sc_cfg_value(doc, fieldname):
    """Jinja: giá trị đã định dạng (tiếng Việt, đã thoát HTML) của một trường đầu phiếu."""
    from markupsafe import Markup
    df = frappe.get_meta(doc.doctype).get_field(fieldname)
    return Markup(_fmt(df, doc.get(fieldname), doc, link_title=True))


# UX-R12-G4-02: giá trị cho phép của cột (căn lề → lớp CSS cố định; độ rộng chỉ số + đơn vị)
_ALIGN = {"": "", "left": "", "l": "", "center": "c", "c": "c", "right": "n", "n": "n", "r": "n"}
_WIDTH_RE = re.compile(r"^\d{1,3}(\.\d{1,2})?(%|mm|px)$")
MAX_SIGNERS = 6  # UX-R12-G4-04


def _bad_cfg(msg):
    frappe.throw(msg, title=_("Cấu hình mẫu in chưa hợp lệ"))


def _text(v, label, maxlen=140):
    if v in (None, ""):
        return ""
    if not isinstance(v, (str, int, float)):
        _bad_cfg(_("{0} phải là chữ.").format(label))
    v = str(v).strip()
    if len(v) > maxlen:
        _bad_cfg(_("{0} tối đa {1} ký tự.").format(label, maxlen))
    return v


def _dt_vi(dt):
    """UX-R13-G4-06: nhãn tiếng Việt loại chứng từ trong câu báo mẫu in."""
    from supplycore.utils.labels import doctype_label
    return doctype_label(dt)


def clean_quick_config(tpl):
    """UX-R12-G4-02/04: kiểm danh sách cho phép mọi giá trị cấu hình nhanh (cột, trường đầu phiếu, chữ ký, chữ) và
    ghi lại JSON chỉ gồm các khóa đã biết. Lỗi → câu báo tiếng Việt."""
    opts = field_options(tpl.doc_type)
    head_ok = {f["fieldname"] for f in opts["header_fields"]}
    tables = {t["fieldname"]: t for t in opts["tables"]}
    money_ok = {f["fieldname"] for f in opts["money_fields"]}
    for f, label, mx in (("title", _("Tiêu đề"), 200), ("subtitle", _("Dòng phụ đề"), 200), ("form_no", _("Mẫu số"), 60),
                         ("form_symbol", _("Ký hiệu"), 60), ("footer_note", _("Ghi chú chân trang"), 2000)):
        tpl.set(f, _text(tpl.get(f), label, mx))
    heads = []
    for h in _json(tpl.get("header_fields"), []) or []:
        if not isinstance(h, dict):
            _bad_cfg(_("Danh sách trường đầu phiếu không hợp lệ."))
        fn = h.get("fieldname")
        if fn not in head_ok:
            _bad_cfg(_("Trường đầu phiếu \"{0}\" không có trong {1}.").format(escape_html(str(fn)), _dt_vi(tpl.doc_type)))
        heads.append({"fieldname": fn, "label": _text(h.get("label"), _("Nhãn trường {0}").format(fn)),
                      "hidden": cint(h.get("hidden")), "show_empty": cint(h.get("show_empty"))})
    tpl.header_fields = json.dumps(heads, ensure_ascii=False)
    it = tpl.get("item_table") or ""
    if it and it not in tables:
        _bad_cfg(_("Bảng dòng hàng \"{0}\" không có trong {1}.").format(escape_html(str(it)), _dt_vi(tpl.doc_type)))
    col_ok = {f["fieldname"] for f in tables[it]["fields"]} | {"__idx"} if it else set()
    cols = []
    for c in _json(tpl.get("columns"), []) or []:
        if not isinstance(c, dict):
            _bad_cfg(_("Danh sách cột không hợp lệ."))
        fn = c.get("fieldname")
        if fn not in col_ok:
            _bad_cfg(_("Cột \"{0}\" không có trong bảng dòng hàng đã chọn.").format(escape_html(str(fn))))
        align = str(c.get("align") or "").strip().lower()
        if align not in _ALIGN:
            _bad_cfg(_("Căn lề cột \"{0}\" chỉ nhận trái / giữa / phải (left, center, right).").format(fn))
        width = str(c.get("width") or "").strip().replace(" ", "")
        if width and not _WIDTH_RE.match(width):
            _bad_cfg(_("Độ rộng cột \"{0}\" phải là số kèm đơn vị %, mm hoặc px (vd 20% hoặc 30mm).").format(fn))
        cols.append({"fieldname": fn, "label": _text(c.get("label"), _("Tiêu đề cột {0}").format(fn)),
                     "align": _ALIGN[align], "width": width, "hidden": cint(c.get("hidden"))})
    tpl.columns = json.dumps(cols, ensure_ascii=False)
    if tpl.get("money_field") and tpl.money_field not in money_ok:
        _bad_cfg(_("Trường số tiền \"{0}\" không phải trường tiền của {1}.").format(escape_html(str(tpl.money_field)),
                                                                                  _dt_vi(tpl.doc_type)))
    if tpl.get("paper") and tpl.paper not in _PAPER and tpl.paper not in LABEL_PAPER:
        _bad_cfg(_("Khổ giấy \"{0}\" không hợp lệ.").format(escape_html(str(tpl.paper))))
    signers = _json(tpl.get("signers"), []) or []
    if len(signers) > MAX_SIGNERS:
        _bad_cfg(_("Tối đa {0} ô chữ ký.").format(MAX_SIGNERS))
    out = []
    for s in signers:
        if not isinstance(s, dict):
            _bad_cfg(_("Danh sách ô chữ ký không hợp lệ."))
        out.append({"title": _text(s.get("title"), _("Chức danh ký")), "name": _text(s.get("name"), _("Họ tên người ký"))})
    tpl.signers = json.dumps(out, ensure_ascii=False)


def clean_condition(tpl):
    """UX-R12-G2-02: điều kiện áp dụng mẫu = một trường Select / Check của chứng từ + các giá trị (mỗi dòng một giá trị)."""
    fn = (tpl.get("condition_field") or "").strip()
    if not fn:
        tpl.condition_field, tpl.condition_value = "", ""
        return
    opts = {f["fieldname"]: f for f in condition_fields(tpl.doc_type)}
    if fn not in opts:
        _bad_cfg(_("Trường điều kiện \"{0}\" không dùng được cho {1} (chỉ trường lựa chọn).").format(
            escape_html(fn), _dt_vi(tpl.doc_type)))
    ok = {o["value"] for o in opts[fn]["options"]}
    raw = tpl.get("condition_value") or ""
    vals = raw if isinstance(raw, list) else re.split(r"[\n,]", str(raw))
    vals = list(dict.fromkeys(str(v).strip() for v in vals if str(v).strip()))
    bad = [v for v in vals if v not in ok]
    if bad:
        _bad_cfg(_("Giá trị điều kiện \"{0}\" không có trong trường {1}.").format(escape_html(bad[0]), opts[fn]["label"]))
    if not vals:
        _bad_cfg(_("Chọn ít nhất một giá trị cho điều kiện áp dụng \"{0}\".").format(opts[fn]["label"]))
    tpl.condition_field, tpl.condition_value = fn, "\n".join(vals)


def condition_matches(tpl, doc_values):
    """UX-R12-G2-02: mẫu (dict có condition_field / condition_value) áp dụng cho chứng từ (dict giá trị trường)?"""
    fn = tpl.get("condition_field")
    if not fn:
        return True
    vals = [v.strip() for v in str(tpl.get("condition_value") or "").split("\n") if v.strip()]
    v = doc_values.get(fn) if doc_values else None
    v = "" if v is None else str(cint(v) if isinstance(v, bool) else v)
    return v in vals


def _cond_vals(t):
    return {v.strip() for v in str(t.get("condition_value") or "").split("\n") if v.strip()}


def overlapping_defaults(tpl):
    """UX-R12-G2-02: mẫu mặc định khác cùng loại chứng từ có điều kiện chồng lấn với `tpl` (cần bỏ mặc định)."""
    out = []
    for t in frappe.get_all(DT, filters={"doc_type": tpl.doc_type, "is_default": 1, "name": ["!=", tpl.name]},
                            fields=["name", "condition_field", "condition_value"]):
        if (t.condition_field or "") != (tpl.get("condition_field") or ""):
            continue
        if not t.condition_field or (_cond_vals(t) & _cond_vals(tpl)):
            out.append(t.name)
    return out


def condition_label(t):
    """UX-R12-G2-02: "Loại phiếu: Xuất kho, Nhập kho" để hiện ở danh sách mẫu."""
    fn = t.get("condition_field")
    if not fn:
        return ""
    f = next((x for x in condition_fields(t.get("doc_type")) if x["fieldname"] == fn), None)
    if not f:
        return fn
    labels = {o["value"]: o["label"] for o in f["options"]}
    return "{0}: {1}".format(f["label"], ", ".join(labels.get(v, v) for v in sorted(_cond_vals(t))))


# UX-R13-G2-02: dòng Tổng cộng theo DANH SÁCH trường cộng được (SL, thành tiền, giá trị, chênh lệch) thay vì loại trừ —
# đơn giá (valuation_rate, rate, unit_price, price…), tỷ lệ, hệ số không bao giờ cộng.
_SUM_QTY_RE = re.compile(r"(^|_)(qty|quantity)($|_)")
_SUM_MONEY_RE = re.compile(r"(^|_)(amount|total|value|difference|subtotal)($|_)")
_NO_SUM_RE = re.compile(r"rate|price|pct|percent|factor|ratio")


def _summable(fn, df):
    if not df or fn.startswith("__") or df.fieldtype not in ("Currency", "Float", "Int"):
        return False
    if _NO_SUM_RE.search(fn):
        return False
    return bool(_SUM_QTY_RE.search(fn) or _SUM_MONEY_RE.search(fn))


def sc_cfg_table(doc, cfg):
    """Jinja: bảng dòng hàng theo cấu hình → {columns:[{label, align}], rows:[[html]], totals:[html|None]}."""
    from markupsafe import Markup
    out = frappe._dict(columns=[], rows=[], totals=[], has_total=False, total_span=0, total_tail=[],
                       total_label=_("Tổng cộng"), summary=[])
    tf = cfg.get("item_table")
    tdf = frappe.get_meta(doc.doctype).get_field(tf) if tf else None
    if not tdf or tdf.fieldtype != "Table":
        return out
    cmeta = frappe.get_meta(tdf.options)
    cols = []
    is_pi = doc.doctype == "SC Purchase Invoice" and tf == "items"
    for c in cfg.get("columns") or []:
        fn = c.get("fieldname")
        if c.get("hidden"):
            continue
        if is_pi and fn in ("vat_rate", "vat_category", "vat_amount") and not doc.get("sc_vat_by_line"):
            continue  # UX-R12-G3-02: cột thuế suất dòng chỉ khi hóa đơn VAT theo từng dòng
        if fn in VIRTUAL_COLS:  # UX-R12-G2-03: cột tính sẵn (Hạn dùng của lô)
            bf = _batch_field(cmeta)
            if not bf:
                continue
            df = frappe._dict(fieldname=fn, fieldtype="Date", label=VIRTUAL_COLS[fn], batch_field=bf)
        else:
            df = cmeta.get_field(fn) if fn != "__idx" else None
        if fn != "__idx" and not df:
            continue
        ft = df.fieldtype if df else "Int"
        align = _ALIGN.get(str(c.get("align") or "").strip().lower())  # UX-R12-G4-02: chỉ lớp căn lề cho phép
        if not align:
            align = ("c" if fn in ("__idx", "uom") or ft == "Date" else
                     ("n" if ft in ("Currency", "Float", "Int", "Percent") else ""))
        cols.append((fn, df, align))
        width = str(c.get("width") or "").strip()
        lab = str(c.get("label") or (_label(df) if df else "STT"))
        out.columns.append(frappe._dict(label=_LABEL_VI.get(lab, lab), align=align,  # UX-R12-G3-03: "PI", "UOM"
                                        width=width if _WIDTH_RE.match(width) else ""))
    sums = {}
    for i, row in enumerate(doc.get(tf) or [], 1):
        cells = []
        for fn, df, _a in cols:
            if fn == "__idx":
                cells.append(Markup(str(i)))
                continue
            if fn == "__expiry":
                b = row.get(df.batch_field)
                cells.append(Markup(pr.fmt_date(frappe.db.get_value("SC Batch", b, "expiry_date")) if b else ""))
                continue
            v = row.get(fn)
            if fn == "final_qty" and df.parent == "SC ICS Item" and not v:
                v = row.get("actual_qty")  # UX-R13-G2-03: như PF-08 — SL chốt, chưa chốt thì số đếm
            if fn == "qty" and df.fieldtype == "Float":
                cells.append(Markup(escape_html(pr.qty_with_conversion(row))))
            elif fn == "vat_rate" and row.get("vat_category") in ("KCT", "KKKNT"):
                cells.append(Markup(escape_html(row.get("vat_category"))))  # UX-R12-G3-02
            else:
                cells.append(Markup(_fmt(df, v, row)))
            # UX-R13-G2-02: chỉ cộng trường tổng hợp được (SL, tiền), không cộng đơn giá; hóa đơn mua có khối tổng tiền
            # riêng (_pi_summary — "Cộng tiền hàng") → chỉ cộng cột tiền, không chèn tổng SL vào hàng đó
            if _summable(fn, df) and not (is_pi and df.fieldtype != "Currency"):
                if v not in (None, ""):
                    sums[fn] = sums.get(fn, 0) + flt(v)
        out.rows.append(cells)
    if cfg.get("show_totals") and sums:
        out.has_total = True
        out.totals = [Markup(pr.fmt_money(sums[fn]) if d.fieldtype == "Currency" else pr.fmt_qty(sums[fn]))
                      if fn in sums else None for fn, d, _a in cols]
        first = next(i for i, x in enumerate(out.totals) if x is not None)
        out.total_span, out.total_tail = first, out.totals[first:]
    if cfg.get("show_totals") and is_pi and cols:
        _pi_summary(doc, out, cols, sums)
    return out


def _pi_summary(doc, out, cols, sums):
    """UX-R12-G3-02: hóa đơn mua — Cộng tiền hàng / Thuế GTGT (theo dòng: liệt kê theo thuế suất) / Tổng thanh toán,
    số đặt dưới cột Thành tiền (hoặc cột cuối). Tiền bằng chữ mặc định = grand_total = dòng Tổng thanh toán."""
    from markupsafe import Markup
    n = len(cols)
    idx = next((i for i, (fn, _d, _a) in enumerate(cols) if fn == "amount"), n - 1)
    if idx == 0 and n > 1:
        idx = n - 1

    def row(label, value, bold=False, italic=False):
        out.summary.append(frappe._dict(label=label, value=Markup(pr.fmt_money(value)), bold=bold, italic=italic,
                                        span=idx, tail=n - idx - 1))
    if out.has_total and "amount" in sums:
        out.total_label = _("Cộng tiền hàng")
    else:
        row(_("Cộng tiền hàng"), doc.get("subtotal"), bold=True)
    vat = pr.pi_vat_summary(doc)
    row(vat["vat_label"], doc.get("vat_amount"))
    if len(vat["vat_lines"]) > 1:
        for g in vat["vat_lines"]:
            row(_("– Thuế suất {0}: tiền hàng {1}, thuế").format(g["rate"], pr.fmt_money(g["base"])), g["vat"],
                italic=True)
    row(_("Tổng thanh toán"), doc.get("grand_total"), bold=True)


def sc_cfg_money(doc, cfg):
    fn = cfg.get("money_field")
    if not fn:
        fn = next((f for f in _MONEY_GUESS if doc.get(f) not in (None, "")), None)
    return flt(doc.get(fn)) if fn else None


# ---------------------------------------------------------------------------
# Render / kiểm tra
# ---------------------------------------------------------------------------
QUICK_INCLUDE = '{%% set sc_cfg = sc_print_cfg("%s") %%}{%% include "templates/sc_print/configurable.html" %%}'


def sample_doc(doctype, docname=None):
    if docname:
        return frappe.get_doc(doctype, docname)
    meta = frappe.get_meta(doctype)
    filters = {"docstatus": ["<", 2]} if meta.is_submittable else {}
    n = frappe.get_all(doctype, filters=filters, pluck="name", limit=1, order_by="modified desc")
    return frappe.get_doc(doctype, n[0]) if n else None


# ---------------------------------------------------------------------------
# UX-R12-G4-01/05: sandbox riêng của mẫu SC Print Template (nhanh + nâng cao), dùng chung cho lưu / xem trước / in thật
# ---------------------------------------------------------------------------
# Không bao giờ đưa module `frappe` thật hay object Python thô vào ngữ cảnh mẫu. Môi trường Jinja riêng chỉ có:
# doc (chứng từ đang in), các biến bố cục của printview, helper sc_* đã đăng ký, `frappe` thu gọn (chỉ định dạng)
# và helper đọc chứng từ liên kết CÓ KIỂM QUYỀN của người in (sc_get_value / sc_get_doc / sc_get_all).
_DOC_METHODS = frozenset({  # UX-R12-G4-01: method của Document/Meta được gọi trong mẫu (chỉ đọc)
    "get", "get_formatted", "is_print_hide", "in_format_data", "get_label_from_fieldname", "get_value",
    "get_field", "get_label", "has_field", "get_options", "get_fieldtype", "get_table_fields", "get_title"})
_DENY_ATTRS = frozenset({  # UX-R12-G4-01: tên thuộc tính / hàm bị chặn trong mẫu (tĩnh khi lưu + lúc chạy)
    "db", "sql", "conf", "get_module", "get_attr", "get_doc", "get_all", "get_list", "get_cached_doc", "get_last_doc",
    "get_single_value", "get_password", "db_set", "db_update", "save", "insert", "delete", "submit", "cancel",
    "run_method", "reload", "set_value", "new_doc", "delete_doc", "rename_doc", "copy_doc", "get_mapped_doc",
    "sendmail", "enqueue", "get_print", "attach_print", "render_template", "make_get_request", "make_post_request",
    "make_put_request", "make_patch_request", "make_delete_request", "qb", "session", "form_dict", "request",
    "response", "get_hooks", "get_system_settings", "log_error", "add_comment", "notify_update", "queue_action",
    "run_script", "subprocess", "os", "sys", "builtins", "globals", "locals", "eval", "exec", "compile", "open",
    "import_module", "getattr", "setattr", "delattr", "mro", "f_globals", "gi_frame", "cr_frame"})
# Chuỗi rõ ràng nguy hiểm trong phần mã Jinja ({{ }}, {% %}) — báo kèm tên để người viết mẫu biết sửa gì
_BLOCK_PATTERNS = [
    (r"__", "__"), (r"(?<!\w)get_module(?!\w)", "get_module"), (r"(?<!\w)get_attr(?!\w)", "get_attr"),
    (r"subprocess", "subprocess"), (r"(?<!\w)conf(?!\w)", "conf"), (r"\.\s*sql(?!\w)|(?<!\w)sql\s*\(", "sql"),
    (r"(?<!\w)db\s*\.", "db."), (r"(?<!\w)get_all(?!\w)", "get_all"), (r"(?<!\w)get_list(?!\w)", "get_list"),
    (r"(?<!\w)get_doc(?!\w)", "get_doc"), (r"(?<!\w)get_cached_doc(?!\w)", "get_cached_doc"),
    (r"(?<!\w)db_set(?!\w)", "db_set"), (r"(?<!\w)(?:os|sys)\s*\.", "os/sys"),
    (r"\|\s*attr(?!\w)|(?<!\w)attr\s*\(", "attr"), (r"(?<!\w)password", "password"),
    (r"(?<!\w)(?:eval|exec|getattr|globals|run_script|FrappeClient|inspect|resolve_class)\s*\(", "hàm hệ thống"),
]
_FRAPPE_OK = frozenset({"format", "format_value", "format_date", "bold", "utils", "date_format", "time_format",
                        "number_format", "lang"})
_UTILS_OK = ("flt", "cint", "cstr", "fmt_money", "money_in_words", "in_words", "formatdate", "format_date",
             "format_datetime", "format_time", "getdate", "get_datetime", "add_days", "add_months", "date_diff",
             "nowdate", "today", "now_datetime", "global_date_format", "rounded", "strip_html", "escape_html",
             "get_first_day", "get_last_day", "pretty_date", "comma_and", "get_url")
_LAYOUT_VARS = frozenset({"doc", "meta", "layout", "letter_head", "footer", "no_letterhead", "print_settings",
                          "trigger_print", "filters", "sc_cfg"})
_BUILTINS_OK = frozenset({"_", "range", "dict", "namespace", "cycler", "joiner", "abs", "all", "any", "bool",
                          "enumerate", "list", "max", "min", "set", "sorted", "sum", "tuple", "frappe", "loop",
                          "caller", "varargs", "kwargs", "super", "true", "false", "none", "True", "False", "None"})
_SC_HELPERS_EXCLUDED = {"sc_open_invoices"}  # đọc công nợ NCC bất kỳ — không dùng trong mẫu tự cấu hình
_FIELD_RE = re.compile(r"^[a-z0-9_]+$")
_ORDER_RE = re.compile(r"^[a-z0-9_]+(\s+(asc|desc))?$", re.I)


class TemplateBlocked(frappe.ValidationError):
    pass


def _jinja_code(src):
    """Phần mã Jinja của mẫu (bỏ HTML tĩnh) để quét chuỗi bị chặn."""
    return "\n".join(m.group(0) for m in re.finditer(r"\{\{.*?\}\}|\{%.*?%\}", src or "", re.S))


def _sc_env():
    """Môi trường Jinja sandbox riêng (cache theo request)."""
    env = getattr(frappe.local, "sc_print_jenv", None)
    if env:
        return env
    import types

    from jinja2 import DebugUndefined
    from jinja2.sandbox import SandboxedEnvironment
    from frappe.model.base_document import BaseDocument
    from frappe.utils.jinja import get_jenv, get_jinja_hooks, get_jloader
    from frappe.utils.safe_exec import UNSAFE_ATTRIBUTES, NamespaceDict

    unsafe = set(UNSAFE_ATTRIBUTES) - {"format", "format_map"}

    class SCSandbox(SandboxedEnvironment):
        def is_safe_attribute(self, obj, attr, value):
            if attr.startswith("_") or attr in unsafe or attr in _DENY_ATTRS:
                return False
            if isinstance(obj, types.ModuleType):
                return False
            if isinstance(obj, BaseDocument) and callable(value) and attr not in _DOC_METHODS:
                return False
            return super().is_safe_attribute(obj, attr, value)

        def is_safe_callable(self, obj):
            owner = getattr(obj, "__self__", None)
            if isinstance(owner, BaseDocument) and getattr(obj, "__name__", "") not in _DOC_METHODS:
                return False
            if isinstance(owner, types.ModuleType) or isinstance(obj, types.ModuleType):
                return False
            return super().is_safe_callable(obj)

    env = SCSandbox(loader=get_jloader(), undefined=DebugUndefined, cache_size=16)
    base = get_jenv()
    env.filters.update({k: v for k, v in base.filters.items() if k in env.filters or k in (
        "flt", "len", "str", "json", "markdown", "global_date_format", "abs_url")})
    import frappe.utils as fu
    methods, _filters = get_jinja_hooks()
    helpers = {k: v for k, v in (methods or {}).items() if k.startswith("sc_") and k not in _SC_HELPERS_EXCLUDED}
    helpers.update(sc_get_value=sc_get_value, sc_get_doc=sc_get_doc, sc_get_all=sc_get_all, sc_setting=_safe_setting,
                   sc_pi_links=_safe_pi_links)
    env.globals.update(helpers)
    env.globals.update(
        _=_, abs=abs, all=all, any=any, bool=bool, enumerate=enumerate, list=list, max=max, min=min, set=set,
        sorted=sorted, sum=sum, tuple=tuple,
        frappe=NamespaceDict(
            format=frappe.format_value, format_value=frappe.format_value, format_date=fu.global_date_format,
            bold=frappe.bold, utils=NamespaceDict({k: getattr(fu, k) for k in _UTILS_OK if hasattr(fu, k)}),
            date_format=fu.get_user_date_format() if frappe.db else "dd-mm-yyyy",
            time_format=fu.get_user_time_format() if frappe.db else "HH:mm:ss",
            number_format=frappe.db.get_default("number_format") if frappe.db else "#.###,##",
            lang=getattr(frappe.local, "lang", "vi")),
    )
    frappe.local.sc_print_jenv = env
    return env


def _safe_setting(field):
    from supplycore.utils.printing import get_settings_value
    df = frappe.get_meta("SupplyCore Settings").get_field(field) if isinstance(field, str) else None
    if not df or df.fieldtype == "Password":
        return None
    return get_settings_value(field)


def _safe_pi_links(doc):
    from supplycore.utils.printing import sc_pi_links
    if isinstance(doc, str):  # chỉ phiếu đang in, không mở hóa đơn bất kỳ theo tên
        return {}
    return sc_pi_links(doc)


def _readable(doctype, name, parent=None, parenttype=None):
    if parenttype:
        return bool(parent) and frappe.has_permission(parenttype, "read", doc=parent)
    return frappe.has_permission(doctype, "read", doc=name)


def _fields_ok(doctype, fields):
    meta = frappe.get_meta(doctype)
    for f in fields:
        if not isinstance(f, str) or not _FIELD_RE.match(f):
            return False
        df = meta.get_field(f)
        if df and df.fieldtype == "Password":
            return False
        if not df and f not in ("name", "owner", "creation", "modified", "modified_by", "docstatus", "idx", "parent",
                                "parenttype", "parentfield"):
            return False  # chỉ trường có thật của doctype
    return True


def sc_get_value(doctype, filters, fieldname="name", as_dict=False):
    """UX-R12-G4-05: thay frappe.db.get_value trong mẫu — chỉ trả dữ liệu người đang in có quyền đọc."""
    if not isinstance(doctype, str) or not frappe.db.exists("DocType", doctype) or not filters:
        return None
    fields = [fieldname] if isinstance(fieldname, str) else list(fieldname or ["name"])
    if not _fields_ok(doctype, fields):
        return None
    meta = frappe.get_meta(doctype)
    keys = ["name", "parent", "parenttype"] if meta.istable else ["name"]
    try:
        hit = frappe.db.get_value(doctype, filters, keys, as_dict=True)
    except Exception:
        return None
    if not hit or not _readable(doctype, hit.name, hit.get("parent"), hit.get("parenttype")):
        return None
    row = frappe.db.get_value(doctype, hit.name, fields, as_dict=True) or frappe._dict()
    if as_dict:
        return frappe._dict(row)
    return row.get(fields[0]) if isinstance(fieldname, str) else tuple(row.get(f) for f in fields)


def sc_get_doc(doctype, name):
    """UX-R12-G4-05: thay frappe.get_doc trong mẫu — bản sao chỉ đọc (dict), cần quyền đọc của người in."""
    from frappe.utils.safe_exec import SafeDoc
    if not isinstance(doctype, str) or not isinstance(name, str) or not frappe.db.exists("DocType", doctype):
        return None
    if frappe.get_meta(doctype).istable or not frappe.db.exists(doctype, name):
        return None
    if not frappe.has_permission(doctype, "read", doc=name):
        return None
    d = frappe.get_doc(doctype, name).as_dict()
    for df in frappe.get_meta(doctype).fields:
        if df.fieldtype == "Password":
            d.pop(df.fieldname, None)
    return SafeDoc(d)


def sc_get_all(doctype, filters=None, fields=None, order_by=None, limit=None):
    """UX-R12-G4-05: thay frappe.get_all trong mẫu — theo quyền của người in (get_list); bảng con cần parent đọc được."""
    if not isinstance(doctype, str) or not frappe.db.exists("DocType", doctype):
        return []
    fields = list(fields or ["name"])
    if not _fields_ok(doctype, fields) or (order_by and not _ORDER_RE.match(str(order_by))):
        return []
    lim = min(cint(limit) or 500, 500)
    if frappe.get_meta(doctype).istable:
        f = filters if isinstance(filters, dict) else {}
        if not (isinstance(f.get("parent"), str) and isinstance(f.get("parenttype"), str)
                and _readable(doctype, None, f["parent"], f["parenttype"])):
            return []
        return frappe.get_all(doctype, filters=f, fields=fields, order_by=order_by or "idx asc", limit_page_length=lim)
    try:
        return frappe.get_list(doctype, filters=filters, fields=fields, order_by=order_by, limit_page_length=lim)
    except frappe.PermissionError:
        return []


def validate_source(html, label=None):
    """UX-R12-G4-01: kiểm tĩnh nội dung mẫu — chặn chuỗi / biến / thuộc tính nguy hiểm. Lỗi → TemplateBlocked tiếng Việt."""
    from jinja2 import TemplateSyntaxError, nodes
    src = html or ""
    code = _jinja_code(src)
    prefix = _("Mẫu in \"{0}\"").format(label) if label else _("Mẫu in")
    for pat, what in _BLOCK_PATTERNS:
        if re.search(pat, code, re.I):
            frappe.throw(_("{0} chứa biểu thức bị chặn vì lý do an toàn: \"{1}\". Mẫu chỉ được dùng dữ liệu của chứng từ "
                           "đang in (doc), các hàm sc_* và sc_get_value / sc_get_doc / sc_get_all (theo quyền người in)."
                           ).format(prefix, what), TemplateBlocked, title=_("Mẫu in bị chặn"))
    try:
        ast = _sc_env().parse(src)
    except TemplateSyntaxError:
        return  # lỗi cú pháp báo ở bước biên dịch (có số dòng)

    def bad(what):
        frappe.throw(_("{0} dùng \"{1}\" — không được phép trong mẫu in tự cấu hình (lý do an toàn).").format(prefix, what),
                     TemplateBlocked, title=_("Mẫu in bị chặn"))

    local = set()
    for n in ast.find_all(nodes.Name):
        if n.ctx in ("store", "param"):
            local.add(n.name)
    for n in ast.find_all(nodes.Macro):
        local.add(n.name)
    for n in ast.find_all((nodes.Import, nodes.FromImport, nodes.Include, nodes.Extends)):
        t = n.template
        if not (isinstance(t, nodes.Const) and isinstance(t.value, str) and t.value.startswith("templates/sc_print/")
                and ".." not in t.value):
            bad("include/import ngoài templates/sc_print/")
        if isinstance(n, nodes.Import):
            local.add(n.target)
        elif isinstance(n, nodes.FromImport):
            for x in n.names:
                local.add(x[1] if isinstance(x, tuple) else x)
    allowed = local | _LAYOUT_VARS | _BUILTINS_OK | set(k for k in _sc_env().globals if k.startswith("sc_"))
    frappe_ok = 0
    for n in ast.find_all(nodes.Getattr):
        if n.attr.startswith("_") or n.attr in _DENY_ATTRS:
            bad(n.attr)
        if isinstance(n.node, nodes.Name) and n.node.name == "frappe" and n.node.ctx == "load":
            if n.attr not in _FRAPPE_OK:
                bad("frappe." + n.attr)
            frappe_ok += 1
    frappe_uses = 0
    for n in ast.find_all(nodes.Name):
        if n.ctx != "load":
            continue
        if n.name not in allowed:
            bad(n.name)
        if n.name == "frappe":
            frappe_uses += 1
    if frappe_uses != frappe_ok:
        bad("frappe")  # dùng frappe trần (gán biến, truy cập [..]) → chặn
    for n in ast.find_all(nodes.Const):
        if isinstance(n.value, str) and (n.value in _DENY_ATTRS or n.value.startswith("__")):
            bad(n.value)
    for n in ast.find_all(nodes.Filter):
        if n.name == "attr":
            bad("attr")


def is_sc_print_format(pf):
    """Print Format do SC Print Template sinh ra (hoặc bản tạm khi xem trước)."""
    if not pf:
        return False
    if pf.flags.get("sc_template"):
        return True
    if getattr(pf, "standard", None) == "Yes" or not pf.name:
        return False
    return bool(frappe.db.exists(DT, {"print_format": pf.name}) or frappe.db.exists(DT, {"template_name": pf.name}))


def get_print_format_template(jenv=None, print_format=None):
    """Hook get_print_format_template (printview / PDF): mẫu tự cấu hình chạy trong sandbox riêng + kiểm lại danh sách
    chặn (phòng Print Format bị sửa trực tiếp trên desk). Print Format khác → None (Frappe xử lý như cũ)."""
    if not is_sc_print_format(print_format):
        return None
    from frappe.www.printview import get_print_format
    html = get_print_format(print_format.doc_type, print_format)
    validate_source(html, print_format.name)  # UX-R12-G4-05
    return _sc_env().from_string(html)


def validate_print_format(doc, method=None):
    """UX-R12-G4-05: Print Format sinh từ SC Print Template bị sửa trực tiếp (desk/API) → kiểm danh sách chặn."""
    if doc.get("standard") == "Yes" or not doc.get("custom_format"):
        return
    if not (frappe.db.exists(DT, {"print_format": doc.name}) or frappe.db.exists(DT, {"template_name": doc.name})):
        return
    validate_source(doc.html, doc.name)


def _ctx(doc):
    # UX-R12-G4-01: không còn "frappe": frappe (khóa này đè frappe an toàn của sandbox); "_" có sẵn trong env
    # UX-R12-G2-01: đợt kiểm kê / phiếu đếm đang đếm mù → che tồn sổ, số đếm lần trước (cùng hàm với before_print)
    from supplycore.utils.stock_count import mask_blind_for_print
    mask_blind_for_print(doc)
    return {"doc": doc, "meta": frappe.get_meta(doc.doctype), "no_letterhead": 1, "letter_head": "",
            "print_settings": frappe._dict(), "trigger_print": 0}


def render_quick(doc, cfg):
    return _sc_env().get_template("templates/sc_print/configurable.html").render(dict(_ctx(doc), sc_cfg=cfg))


def _template_lineno():
    tb = sys.exc_info()[2]
    line = None
    while tb:
        if tb.tb_frame.f_code.co_filename == "<template>":
            line = tb.tb_lineno
        tb = tb.tb_next
    return line


def render_error_vi(e):
    """UX-R13-G3-02: lỗi khi chạy mẫu (Jinja / Python) → câu tiếng Việt, không lộ tên lớp / đường dẫn Python,
    không thoát HTML (frappe.throw / Vue tự hiển thị chữ). Chỉ trích tên trường / biến dạng định danh."""
    from jinja2 import TemplateSyntaxError, UndefinedError
    from jinja2.exceptions import SecurityError
    msg = str(e) or ""
    ident = lambda pat: (re.search(pat, msg) or [None, None])[1]
    if isinstance(e, SecurityError):
        a = ident(r"attribute '(\w+)'")
        return (_("biểu thức bị chặn vì lý do an toàn (thuộc tính \"{0}\").").format(a) if a
                else _("biểu thức bị chặn vì lý do an toàn."))
    if isinstance(e, TemplateSyntaxError):
        return _("lỗi cú pháp Jinja.")
    if isinstance(e, UndefinedError):
        a = ident(r"has no attribute '(\w+)'")
        if a:
            return _("chứng từ / biến không có trường hoặc bảng \"{0}\" — kiểm tra lại tên trường.").format(a)
        a = ident(r"'(\w+)' is undefined")
        if a:
            return _("biến \"{0}\" chưa được định nghĩa trong mẫu.").format(a)
        return _("mẫu dùng trường hoặc biến không tồn tại.")
    if isinstance(e, ZeroDivisionError):
        return _("phép chia cho 0.")
    if isinstance(e, (TypeError, ValueError)):
        return _("phép tính / định dạng dùng dữ liệu sai kiểu (ví dụ cộng số với chữ, hoặc giá trị trống).")
    if isinstance(e, (KeyError, IndexError)):
        return _("truy cập phần tử không tồn tại (khóa / chỉ số ngoài phạm vi).")
    if isinstance(e, AttributeError):
        a = ident(r"has no attribute '(\w+)'")
        return (_("chứng từ / biến không có trường hoặc bảng \"{0}\" — kiểm tra lại tên trường.").format(a) if a
                else _("mẫu dùng trường hoặc biến không tồn tại."))
    return _("biểu thức trong mẫu không chạy được.")


def _compile_advanced(html):
    from jinja2 import TemplateSyntaxError
    if not (html or "").strip():
        frappe.throw(_("Mẫu nâng cao chưa có nội dung HTML."))
    validate_source(html)  # UX-R12-G4-01: chặn trước khi biên dịch / chạy
    try:
        return _sc_env().from_string(html)
    except TemplateSyntaxError as e:
        frappe.throw(_("Mẫu in có lỗi cú pháp Jinja ở dòng {0}: {1}").format(e.lineno, e.message),
                     title=_("Lỗi cú pháp mẫu in"))


def check_advanced(html, doctype, docname=None):
    """Kiểm chặn + cú pháp + chạy thử (sandbox riêng) với chứng từ mẫu. Lỗi → ValidationError tiếng Việt có số dòng."""
    tpl = _compile_advanced(html)
    doc = sample_doc(doctype, docname)
    if not doc:
        return ""
    try:
        return tpl.render(_ctx(doc))
    except frappe.ValidationError:
        raise
    except Exception as e:
        ln = getattr(e, "lineno", None) or _template_lineno()
        # UX-R13-G3-02: câu Việt, có số dòng, không "&apos;" / tên lớp Python
        frappe.throw(_("Mẫu in lỗi khi chạy thử với chứng từ {0}{1}: {2}").format(
            doc.name, _(" (dòng {0})").format(ln) if ln else "", render_error_vi(e)),
            title=_("Lỗi chạy thử mẫu in"))


def _preview_advanced(doc, html, name=None):
    """UX-R12-G4-01: xem trước mẫu nâng cao bằng đúng đường in thật (printview.get_rendered_template + hook sandbox),
    dưới phiên người xem (kiểm quyền in như /printview), không thêm quyền."""
    from frappe.www.printview import get_rendered_template
    _compile_advanced(html)
    pf = frappe.get_doc({"doctype": "Print Format", "name": name or "sc-print-preview", "doc_type": doc.doctype,
                         "module": "Supplycore", "standard": "No", "custom_format": 1, "print_format_type": "Jinja",
                         "html": html, "disabled": 0})
    pf.flags.sc_template = True
    try:
        return get_rendered_template(doc, print_format=pf, no_letterhead=1)
    except (frappe.PermissionError, TemplateBlocked):
        raise
    except frappe.ValidationError:
        raise
    except Exception as e:
        ln = getattr(e, "lineno", None) or _template_lineno()  # UX-R13-G3-02
        frappe.throw(_("Mẫu in lỗi khi xem trước với chứng từ {0}{1}: {2}").format(
            doc.name, _(" (dòng {0})").format(ln) if ln else "", render_error_vi(e)), title=_("Lỗi xem trước mẫu in"))


def render_preview(doctype, docname, data=None, template=None):
    """HTML xem trước cho màn Mẫu in. data: cấu hình chưa lưu (dict); template: tên SC Print Template đã lưu."""
    if not frappe.has_permission(doctype, "read", doc=docname):
        frappe.throw(_("Không có quyền xem chứng từ {0}").format(docname), frappe.PermissionError)
    doc = frappe.get_doc(doctype, docname)
    if data is None and template:
        data = frappe.get_doc(DT, template).as_dict()
    if not data:  # mẫu chuẩn
        return None
    if data.get("mode") == MODE_ADV:
        if not is_adv_admin():
            # người không phải Quản trị chỉ xem trước bản đã lưu (không chạy HTML tùy ý)
            if not template:
                frappe.throw(_("Chỉ Quản trị hệ thống được xem trước mẫu nâng cao chưa lưu."), frappe.PermissionError)
            data = frappe.get_doc(DT, template).as_dict()
        body = _preview_advanced(doc, data.get("html"), data.get("template_name"))
    else:
        body = render_quick(doc, cfg_from(frappe._dict(data)))
    return body


def sync_print_format(tpl):
    """Tạo / cập nhật Print Format thật cho mẫu (cơ chế in cũ dùng được ngay)."""
    pf_name = tpl.template_name
    html = tpl.html if tpl.mode == MODE_ADV else QUICK_INCLUDE % tpl.name
    size, land = _PAPER.get(tpl.paper or "A4 dọc", ("A4", False))
    vals = {
        "doc_type": tpl.doc_type, "module": "Supplycore", "standard": "No", "custom_format": 1,
        "print_format_type": "Jinja", "html": html, "disabled": 0 if cint(tpl.enabled) else 1,
        "default_print_language": "vi", "font_size": cint(tpl.font_size) or 12,
        "margin_top": cint(tpl.margin_top), "margin_bottom": cint(tpl.margin_bottom),
        "margin_left": cint(tpl.margin_left), "margin_right": cint(tpl.margin_right),
        "page_number": "Hide",
    }
    if LABEL_PAPER.get(tpl.paper or ""):  # UX-R12-G2-04: nhãn — lề do @page trong mẫu quyết định
        vals.update(margin_top=0, margin_bottom=0, margin_left=0, margin_right=0)

    def _no_preview(pf):
        # UX-R12-G2-07: Frappe 16 sinh ảnh xem trước (job nền) mỗi lần lưu Print Format; mẫu đã tắt thì job lỗi
        # "… bị tắt" → Error Log mỗi lần Tắt. Mẫu tắt không cần ảnh xem trước.
        if not cint(tpl.enabled):
            pf.enqueue_preview_generation = lambda *a, **k: None
    if frappe.db.exists("Print Format", pf_name):
        pf = frappe.get_doc("Print Format", pf_name)
        pf.update(vals)
        _no_preview(pf)
        pf.save(ignore_permissions=True)
    else:
        pf = frappe.new_doc("Print Format")
        pf.update(vals)
        pf.name = pf_name
        pf.flags.name_set = True
        _no_preview(pf)
        pf.insert(ignore_permissions=True, set_name=pf_name)
    if tpl.print_format != pf.name:
        tpl.db_set("print_format", pf.name, update_modified=False)
    return pf.name
