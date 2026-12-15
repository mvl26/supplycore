"""F09: phiếu đề nghị mã vật tư, vai trò SupplyCore Item Master."""

import frappe


def execute():
    if not frappe.db.exists("Role", "SupplyCore Item Master"):
        frappe.get_doc({"doctype": "Role", "role_name": "SupplyCore Item Master", "desk_access": 1}).insert(ignore_permissions=True)
    frappe.reload_doc("supplycore", "doctype", "sc_item")
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
    frappe.reload_doc("supplycore", "doctype", "sc_item_request_match")
    frappe.reload_doc("supplycore", "doctype", "sc_item_request")
