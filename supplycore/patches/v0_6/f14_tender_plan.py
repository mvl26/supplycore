"""F14: kế hoạch lựa chọn nhà thầu, gói thầu; vai trò Tender Officer; quy tắc duyệt KHLCNT."""

import frappe


def execute():
    if not frappe.db.exists("Role", "SupplyCore Tender Officer"):
        frappe.get_doc({"doctype": "Role", "role_name": "SupplyCore Tender Officer", "desk_access": 1}).insert(ignore_permissions=True)
    for dt in ("sc_tender_lot", "sc_tender_milestone", "sc_tender_attachment", "sc_tender_plan_package", "sc_tender_plan",
               "sc_tender_package"):
        frappe.reload_doc("m1_contract", "doctype", dt)
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
    frappe.reload_doc("m2_planning", "doctype", "procurement_plan")
    if not frappe.db.exists("SC Approval Rule", "Kế hoạch LCNT"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Kế hoạch LCNT", "document_type": "SC Tender Plan",
                        "enabled": 1, "priority": 0, "description": "F14: Trưởng phòng VT kiểm tra, Giám đốc phê duyệt kế hoạch",
                        "steps": [{"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 72},
                                  {"step_no": 2, "role": "SupplyCore Executive", "sla_hours": 120}]}).insert(ignore_permissions=True)
