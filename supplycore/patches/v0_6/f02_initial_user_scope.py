"""F02: gán phạm vi ban đầu cho user hiện có.

Giữ nguyên quyền đang có: mọi user SupplyCore được tạo SC User Scope "mọi kho, mọi khoa"
(không sinh User Permission). Quản trị thu hẹp dần trên màn hình Người dùng & Quyền → tab Phạm vi.
User tạo mới sau patch chưa có phạm vi → thủ kho thấy E1 "Chưa được phân kho".
"""

import frappe


def execute():
    for dt in ("sc_user_scope_warehouse", "sc_user_scope_department", "sc_user_scope_item_group",
               "sc_user_scope", "sc_self_approval_doctype"):
        frappe.reload_doc("supplycore", "doctype", dt)
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")

    from supplycore.api.users import ROLE_GUIDE

    users = frappe.db.sql(
        """
        select distinct u.name from `tabUser` u
        join `tabHas Role` hr on hr.parent = u.name and hr.parenttype = 'User'
        where u.user_type = 'System User' and u.name not in ('Administrator', 'Guest')
          and hr.role in %(roles)s
        """,
        {"roles": tuple(ROLE_GUIDE.keys())},
        pluck=True,
    )
    for user in users:
        if frappe.db.exists("SC User Scope", user):
            continue
        frappe.get_doc({
            "doctype": "SC User Scope", "user": user,
            "all_warehouses": 1, "all_departments": 1,
        }).insert(ignore_permissions=True)
