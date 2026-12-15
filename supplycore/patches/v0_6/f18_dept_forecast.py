"""F18: dự trù của khoa, tổng hợp dự trù; quy tắc duyệt tổng hợp (Trưởng phòng VT → Giám đốc)."""

import frappe


def execute():
    for dt in ("sc_department_forecast_item", "sc_department_forecast", "sc_forecast_consolidation_dept",
               "sc_forecast_consolidation_line", "sc_forecast_consolidation", "procurement_plan"):
        frappe.reload_doc("m2_planning", "doctype", dt)
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
    if not frappe.db.exists("SC Approval Rule", "Tổng hợp dự trù"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Tổng hợp dự trù", "document_type": "SC Forecast Consolidation",
                        "enabled": 1, "priority": 0, "description": "F18: Trưởng phòng VT trình, Giám đốc phê duyệt tổng hợp dự trù",
                        "steps": [{"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 72},
                                  {"step_no": 2, "role": "SupplyCore Executive", "sla_hours": 120, "force_condition": "doc.over_budget"}]}
                       ).insert(ignore_permissions=True)
