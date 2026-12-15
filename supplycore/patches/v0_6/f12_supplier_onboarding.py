"""F12: trạng thái NCC — NCC hiện có coi là Đã duyệt (Ngừng nếu đã disable / blacklist), đánh giá lại sau 12 tháng."""

import frappe
from frappe.utils import add_months, nowdate


def execute():
    for dt in ("sc_supplier_status_log", "sc_supplier_onboarding_check", "sc_supplier_onboarding", "sc_supplier",
               "supplycore_settings"):
        frappe.reload_doc("supplycore", "doctype", dt)
    frappe.db.sql("""UPDATE `tabSC Supplier` SET sc_supplier_status = IF(disabled = 1 OR blacklist_flag = 1, 'Ngừng', 'Đã duyệt'),
        sc_approved_on = IFNULL(sc_approved_on, DATE(creation)), sc_review_due = IFNULL(sc_review_due, %s)
        WHERE IFNULL(sc_supplier_status, '') IN ('', 'Đề nghị')""", add_months(nowdate(), 12))
    if not frappe.db.exists("SC Approval Rule", "Duyệt NCC"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Duyệt NCC", "document_type": "SC Supplier Onboarding",
                        "enabled": 1, "priority": 0, "description": "F12: Trưởng phòng VT thẩm định, Giám đốc phê duyệt NCC mới",
                        "steps": [{"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 48},
                                  {"step_no": 2, "role": "SupplyCore Executive", "sla_hours": 72}]}).insert(ignore_permissions=True)
