"""F13: mẫu đánh giá NCC mặc định (5 tiêu chí) và quy tắc duyệt."""

import frappe


def execute():
    for dt in ("sc_scorecard_criterion", "sc_supplier_scorecard_template", "sc_scorecard_line", "sc_scorecard_exclusion",
               "sc_supplier_scorecard", "sc_supplier", "supplycore_settings"):
        frappe.reload_doc("supplycore", "doctype", dt)
    from supplycore.utils.scorecard import DEFAULT_CRITERIA
    if not frappe.db.exists("SC Supplier Scorecard Template", "Mẫu chuẩn 5 tiêu chí"):
        frappe.get_doc({"doctype": "SC Supplier Scorecard Template", "template_name": "Mẫu chuẩn 5 tiêu chí", "is_default": 1,
                        "criteria": [{"criterion": c, "source": s, "metric_key": k, "weight": w, "scoring_rule": r}
                                     for c, s, k, w, r in DEFAULT_CRITERIA]}).insert(ignore_permissions=True)
    if not frappe.db.get_single_value("SupplyCore Settings", "scorecard_period_months"):
        frappe.db.set_single_value("SupplyCore Settings", "scorecard_period_months", "6")
    if not frappe.db.exists("SC Approval Rule", "Đánh giá NCC"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Đánh giá NCC", "document_type": "SC Supplier Scorecard", "enabled": 1,
                        "priority": 0, "description": "F13: Trưởng phòng Vật tư duyệt kết quả đánh giá",
                        "steps": [{"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 72}]}).insert(ignore_permissions=True)
