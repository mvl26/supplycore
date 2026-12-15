"""F30: danh mục dịch vụ, định mức tiêu hao — quy tắc duyệt Phòng VT → KT → Hội đồng."""

import frappe


def execute():
    for dt in ("sc_medical_service", "sc_consumption_norm_item", "sc_consumption_norm", "sc_forecast_service_case",
               "sc_department_forecast"):
        frappe.reload_doc("m2_planning", "doctype", dt)
    if not frappe.db.exists("SC Approval Rule", "Định mức tiêu hao"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Định mức tiêu hao", "document_type": "SC Consumption Norm",
                        "enabled": 1, "priority": 0, "description": "F30: Phòng Vật tư, Kế toán thẩm định → Hội đồng duyệt",
                        "steps": [{"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 72},
                                  {"step_no": 2, "role": "SupplyCore Accountant", "sla_hours": 72},
                                  {"step_no": 3, "role": "SupplyCore Council Member", "sla_hours": 120}]}).insert(ignore_permissions=True)
