"""UX-V31-C4 (BUG-D10-07, BA chốt 22/12/2026): Thủ kho (và các vai ngoài tài chính / mua hàng) không xem tài khoản ngân hàng NCC.
Trường ngân hàng của SC Supplier lên permlevel 1 (doctype JSON); site đã có Custom DocPerm cho SC Supplier nên thêm dòng
permlevel 1 cho đúng các vai được xem / sửa. Không xóa, không đặt lại quyền nào khác (không Restore permissions)."""

import frappe

ROLES = (("System Manager", 1), ("SupplyCore Manager", 1), ("SupplyCore Accountant", 1), ("SupplyCore Chief Accountant", 1),
         ("SupplyCore Purchaser", 1), ("SupplyCore Executive", 0), ("SupplyCore Auditor", 0))


def execute():
    frappe.reload_doc("supplycore", "doctype", "sc_supplier")
    if not frappe.db.exists("Custom DocPerm", {"parent": "SC Supplier"}):
        return  # dùng quyền chuẩn trong JSON (đã có permlevel 1)
    for role, write in ROLES:
        if not frappe.db.exists("Role", role):
            continue
        if frappe.db.exists("Custom DocPerm", {"parent": "SC Supplier", "role": role, "permlevel": 1}):
            continue
        frappe.get_doc({"doctype": "Custom DocPerm", "parent": "SC Supplier", "parenttype": "DocType", "parentfield": "permissions",
                        "role": role, "permlevel": 1, "read": 1, "write": write}).insert(ignore_permissions=True)
    frappe.clear_cache(doctype="SC Supplier")
