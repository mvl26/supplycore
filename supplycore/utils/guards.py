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
    frappe.throw(_("Vai trò của bạn không được xem {0}").format(what or _("dữ liệu này")), frappe.PermissionError)


_OP_EXTRA = {"Warehouse Officer", "QC Officer", "Pharmacy Officer", "Purchase Officer", "Department Requester", "System Manager"}


def technical_only(user=None):
    """UX-R3-G2-09: tài khoản kỹ thuật chỉ có vai SupplyCore Integration (tích hợp HIS) — không xem dữ liệu nghiệp vụ."""
    user = user or frappe.session.user
    if user == "Administrator":
        return False
    roles = {r for r in frappe.get_roles(user) if r.startswith("SupplyCore") or r in _OP_EXTRA}
    return roles == {"SupplyCore Integration"}
