"""F21: biên bản kiểm nhập theo hội đồng — cấu hình mặc định."""

import frappe


def execute():
    for dt in ("sc_inspection_record_receipt", "sc_inspection_record_member", "sc_inspection_record_item",
               "sc_receiving_inspection_record", "supplycore_settings", "sc_purchase_receipt"):
        frappe.reload_doc("supplycore", "doctype", dt)
    if frappe.db.get_single_value("SupplyCore Settings", "min_inspection_members") in (None, 0):
        frappe.db.set_single_value("SupplyCore Settings", {"council_inspection": 1, "min_inspection_members": 3})
