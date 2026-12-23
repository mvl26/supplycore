"""UX-D11-03: chặn vai không liên quan gọi trực tiếp API đọc dữ liệu tài chính / NCC / truy xuất."""

import frappe
from frappe import _

FINANCE = {"SupplyCore Accountant", "SupplyCore Chief Accountant", "SupplyCore Executive", "SupplyCore Manager",
           "SupplyCore Auditor", "System Manager"}
PROCUREMENT = FINANCE | {"SupplyCore Purchaser", "SupplyCore Tender Officer"}
STOCK_REVIEW = PROCUREMENT | {"SupplyCore Storekeeper", "Warehouse Officer", "SupplyCore Item Master"}
# UX-D4-17: truy xuất lô (NCC, PR, PO, hợp đồng, bệnh nhân) — không cho khoa phòng / BHYT
TRACE = STOCK_REVIEW | {"QC Officer", "Pharmacy Officer", "Purchase Officer"}
PAYMENT = {"SupplyCore Accountant", "SupplyCore Chief Accountant", "SupplyCore Executive", "SupplyCore Manager", "System Manager"}


def require(roles, what=None):
    if frappe.session.user == "Administrator" or set(frappe.get_roles()) & set(roles):
        return
    # UX-R6-G2-08: "what" có thể là hành động (xác nhận xếp kệ, đối soát…) — không ghép cứng chữ "xem"
    w = (what or _("xem dữ liệu này")).strip()
    if not w.startswith(("xem ", "lập ", "sửa ", "xác nhận", "xếp ", "đối soát", "nhập ", "lấy ", "duyệt", "ghi ", "gán ", "in ",
                         "tải ", "hủy ", "chạy ", "gửi ", "xuất ", "tạo ", "khóa ", "mở ")):
        w = _("xem {0}").format(w)
    frappe.throw(_("Vai trò của bạn không được {0}").format(w), frappe.PermissionError)


_OP_EXTRA = {"Warehouse Officer", "QC Officer", "Pharmacy Officer", "Purchase Officer", "Department Requester", "System Manager"}


def technical_only(user=None):
    """UX-R3-G2-09: tài khoản kỹ thuật chỉ có vai SupplyCore Integration (tích hợp HIS) — không xem dữ liệu nghiệp vụ."""
    user = user or frappe.session.user
    if user == "Administrator":
        return False
    roles = {r for r in frappe.get_roles(user) if r.startswith("SupplyCore") or r in _OP_EXTRA}
    return roles == {"SupplyCore Integration"}


def need_create(doctype, what=None):
    """UX-R4-G4-02: hàm whitelisted tạo chứng từ với ignore_permissions phải tự kiểm quyền tạo của người gọi."""
    if frappe.session.user == "Administrator" or frappe.has_permission(doctype, "create"):
        return
    frappe.throw(_("Vai trò của bạn không được lập {0}").format(what or _(doctype)), frappe.PermissionError)


def need_write(doc, what=None):
    """UX-R4-G4 (Auditor): hàm whitelisted ghi qua db_set phải tự kiểm quyền ghi — câu báo tiếng Việt (UX-R4-G4-12b)."""
    if frappe.session.user == "Administrator" or frappe.has_permission(doc.doctype, "write", doc=doc):
        return
    frappe.throw(_("Vai trò của bạn chỉ được xem {0} — không thực hiện được thao tác này").format(what or _(doc.doctype)),
                 frappe.PermissionError)


def called_directly(method):
    """True khi request HTTP hiện tại gọi thẳng hàm `method` (run_doc_method / api v2) — không phải gọi nội bộ khi ghi sổ PO / RO."""
    req = getattr(frappe.local, "request", None)
    if not req:
        return False
    fd = frappe.local.form_dict or {}
    return fd.get("method") == method or (getattr(req, "path", "") or "").rstrip("/").endswith("/" + method)


def protect_system_fields(doc, fields, what=None):
    """UX-V31-D17-01/02: trường do hệ thống ghi (token link NCC, nguồn/ngày NCC xác nhận) — người dùng không tự đặt được
    qua form/REST/API. Chỉ hàm nghiệp vụ đặt doc.flags.sc_system_write = True mới được ghi.
    Chứng từ mới / bản sửa đổi (amend, copy): xóa lặng lẽ các trường này."""
    if doc.flags.get("sc_system_write"):
        return
    if doc.is_new():
        for f in fields:
            if doc.get(f) not in (None, ""):
                doc.set(f, None)
        return
    before = doc.get_doc_before_save()
    if not before:
        return
    _n = lambda v: None if v in (None, "") else str(v)
    changed = [doc.meta.get_label(f) or f for f in fields if _n(doc.get(f)) != _n(before.get(f))]
    if changed:
        frappe.throw(_("Không sửa trực tiếp {0} — các trường này do hệ thống ghi khi gửi link / NCC xác nhận qua link.")
                     .format(", ".join(changed)), frappe.PermissionError)
