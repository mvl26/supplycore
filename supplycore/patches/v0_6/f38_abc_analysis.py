"""F38: phân tích ABC, ABC-VEN — doctype, trường SC Item, ngưỡng mặc định."""

import frappe


def execute():
    for dt in ("sc_abc_analysis_line", "sc_abc_unused_item", "sc_abc_analysis"):
        frappe.reload_doc("m2_planning", "doctype", dt)
    frappe.reload_doc("supplycore", "doctype", "sc_item")
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
    if not frappe.db.get_single_value("SupplyCore Settings", "abc_threshold_a"):
        frappe.db.set_single_value("SupplyCore Settings", "abc_threshold_a", 80)
    if not frappe.db.get_single_value("SupplyCore Settings", "abc_threshold_b"):
        frappe.db.set_single_value("SupplyCore Settings", "abc_threshold_b", 95)
