"""UX-D11-03: chặn vai không liên quan gọi trực tiếp API đọc dữ liệu tài chính / NCC / truy xuất."""

import frappe
from frappe import _

FINANCE = {"SupplyCore Accountant", "SupplyCore Chief Accountant", "SupplyCore Executive", "SupplyCore Manager",
           "SupplyCore Auditor", "System Manager"}
PROCUREMENT = FINANCE | {"SupplyCore Purchaser", "SupplyCore Tender Officer"}
STOCK_REVIEW = PROCUREMENT | {"SupplyCore Storekeeper", "Warehouse Officer", "SupplyCore Item Master"}
PAYMENT = {"SupplyCore Accountant", "SupplyCore Chief Accountant", "SupplyCore Executive", "SupplyCore Manager", "System Manager"}


def require(roles, what=None):
    if frappe.session.user == "Administrator" or set(frappe.get_roles()) & set(roles):
        return
    frappe.throw(_("Vai trò của bạn không được xem {0}").format(what or _("dữ liệu này")), frappe.PermissionError)
