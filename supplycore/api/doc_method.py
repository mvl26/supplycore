"""UX-V34-07: Frappe chỉ đòi quyền ĐỌC khi chạy nút hành động (run_doc_method) của chứng từ.
Vai chỉ đọc (Kiểm toán) không được chạy hành động làm thay đổi dữ liệu — chỉ các hàm xem / in / đối chiếu."""

import frappe
from frappe import _

READ_ONLY_ROLES = {"SupplyCore Auditor"}
_BASE_ROLES = {"All", "Guest", "Desk User", "SupplyCore User", "Employee"}
_VIEW_PREFIXES = ("get_", "preview", "print", "verify_", "compare_", "detect_", "run_audit", "check_", "load_")


def _read_only_user(user):
    roles = set(frappe.get_roles(user)) - _BASE_ROLES
    return bool(roles) and roles <= READ_ONLY_ROLES


@frappe.whitelist(allow_guest=True)
def run_doc_method(method, docs=None, dt=None, dn=None, arg=None, args=None):
    from frappe.handler import run_doc_method as _run
    user = frappe.session.user
    if user not in ("Guest", "Administrator") and dt and str(dt).startswith("SC ") \
            and not str(method).startswith(_VIEW_PREFIXES) and _read_only_user(user):
        frappe.throw(_("Tài khoản chỉ có quyền xem — không thực hiện được thao tác này."), frappe.PermissionError,
                     title=_("Chỉ xem"))
    return _run(method, docs=docs, dt=dt, dn=dn, arg=arg, args=args)


@frappe.whitelist(allow_guest=True)
def upload_file():
    """UX-V41-07: PDF hỏng làm Frappe ném PdfReadError (HTTP 500, ghi Error Log) — đổi thành lỗi kiểm tra (417)."""
    from frappe.handler import upload_file as _upload
    try:
        return _upload()
    except Exception as e:
        if type(e).__name__ in ("PdfReadError", "PdfStreamError", "EmptyFileError"):
            frappe.throw(_("Tệp PDF bị hỏng hoặc không đọc được — xuất lại tệp PDF (hoặc chụp lại) rồi tải lên. (Mã: SC-E121)"),
                         title=_("Tệp không hợp lệ"))
        raise
