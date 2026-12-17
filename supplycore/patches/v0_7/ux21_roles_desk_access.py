"""UX-V21-05: vai trò An toàn hóa chất được tạo không có quyền vào hệ thống (desk_access = 0) nên tài khoản chỉ có
vai trò này bị Frappe xếp thành Website User — không đăng nhập SPA được, không hiện ở màn hình Người dùng & Quyền."""
import frappe


def execute():
    for role in ("SupplyCore Chemical Safety",):
        if frappe.db.exists("Role", role):
            frappe.db.set_value("Role", role, "desk_access", 1)
    users = frappe.db.sql_list("""SELECT DISTINCT u.name FROM `tabUser` u JOIN `tabHas Role` r ON r.parent = u.name
        WHERE r.parenttype = 'User' AND r.role = 'SupplyCore Chemical Safety' AND u.user_type = 'Website User'""")
    for u in users:
        frappe.db.set_value("User", u, "user_type", "System User", update_modified=False)
    frappe.clear_cache()
