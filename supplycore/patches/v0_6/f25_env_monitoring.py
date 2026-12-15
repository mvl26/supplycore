"""F25: theo dõi nhiệt độ, độ ẩm kho."""

import frappe


def execute():
    for dt in ("sc_monitoring_point", "sc_environment_incident_item", "sc_environment_incident", "sc_environment_reading"):
        frappe.reload_doc("m4_wms", "doctype", dt)
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
