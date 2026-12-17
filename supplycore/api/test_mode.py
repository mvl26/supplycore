"""Môi trường thử: Administrator thao tác thay một tài khoản (yêu cầu kiểm thử 17/12/2026).

- Chỉ bật khi site_config có "sc_test_impersonation": 1 (bản chạy thật không có khóa này → không có đường bật).
- Dùng chức năng Impersonate có sẵn của Frappe (chỉ Administrator), ghi Activity Log khi bắt đầu và khi kết thúc.
- Mọi quy tắc tách vai vẫn áp như thật vì phiên làm việc là của tài khoản được thay.
- Lịch sử duyệt ghi "Administrator thao tác thay cho <tài khoản>" (supplycore.utils.approval._log).
"""

import frappe
from frappe import _
from frappe.utils import cint

ADMIN = "Administrator"


def enabled() -> bool:
    return bool(cint(frappe.conf.get("sc_test_impersonation")))


def impersonator() -> str | None:
    """Người đang thao tác thay (Administrator) nếu phiên hiện tại là phiên thao tác thay."""
    try:
        return (frappe.session.data or {}).get("impersonated_by")
    except Exception:
        return None


def _log(subject, user):
    frappe.get_doc({"doctype": "Activity Log", "user": user, "status": "Success", "operation": "Impersonate",
                    "subject": subject}).insert(ignore_permissions=True, ignore_links=True)


@frappe.whitelist()
def status():
    by = impersonator()
    out = {"enabled": enabled(), "impersonated_by": by, "user": frappe.session.user, "candidates": []}
    if enabled() and (frappe.session.user == ADMIN and not by or by == ADMIN):  # UX-V29-03: đổi thẳng khi đang thao tác thay
        rows = frappe.db.sql("""SELECT u.name, u.full_name FROM `tabUser` u
            WHERE u.enabled = 1 AND u.user_type = 'System User' AND u.name NOT IN ('Administrator', 'Guest')
              AND EXISTS (SELECT 1 FROM `tabHas Role` r WHERE r.parent = u.name AND r.parenttype = 'User'
                          AND (r.role LIKE 'SupplyCore%%' OR r.role IN ('QC Officer', 'Warehouse Officer', 'Pharmacy Officer',
                                                                       'BHYT Officer', 'Department Requester')))
            ORDER BY u.name""", as_dict=True)
        out["candidates"] = [{"user": r.name, "full_name": r.full_name, "roles": [
            x for x in frappe.get_roles(r.name) if x not in ("All", "Guest", "Desk User")]} for r in rows]
    return out


@frappe.whitelist(methods=["POST"])
def start(user, reason=None):
    if not enabled():
        frappe.throw(_("Chức năng thao tác thay chỉ có trên môi trường thử"), frappe.PermissionError)
    by = impersonator()
    if not (frappe.session.user == ADMIN and not by) and by != ADMIN:
        frappe.throw(_("Chỉ Administrator bắt đầu thao tác thay"), frappe.PermissionError)
    if user in (ADMIN, "Guest") or not frappe.db.get_value("User", user, "enabled"):
        frappe.throw(_("Tài khoản {0} không dùng được").format(user))
    from frappe.core.doctype.user.user import impersonate

    if by == ADMIN:  # UX-V29-03: đang thay tài khoản khác → trở lại Administrator rồi thay ngay tài khoản mới
        _log(_("Administrator kết thúc thao tác thay cho {0}").format(frappe.session.user), frappe.session.user)
        frappe.local.login_manager.login_as(ADMIN)

    impersonate(user, (reason or "").strip() or _("Kiểm thử luồng nghiệp vụ"))
    return {"user": user}


@frappe.whitelist(methods=["POST"])
def stop():
    by = impersonator()
    if by != ADMIN:
        frappe.throw(_("Phiên hiện tại không phải phiên thao tác thay"))
    who = frappe.session.user
    _log(_("Administrator kết thúc thao tác thay cho {0}").format(who), who)
    frappe.local.login_manager.login_as(ADMIN)
    return {"user": ADMIN}
