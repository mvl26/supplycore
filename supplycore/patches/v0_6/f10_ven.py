"""F10: phân loại VEN — mặc định Chưa phân loại, ngày dự trữ theo mức, quy tắc Hội đồng duyệt."""

import frappe


def execute():
    for dt in ("sc_ven_review_line", "sc_ven_review"):
        frappe.reload_doc("m2_planning", "doctype", dt)
    frappe.reload_doc("supplycore", "doctype", "sc_item")
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
    frappe.db.sql("UPDATE `tabSC Item` SET sc_ven_class = 'Chưa phân loại' WHERE IFNULL(sc_ven_class, '') = ''")
    for k, v in (("ven_days_v", 30), ("ven_days_e", 15), ("ven_days_n", 7)):
        if not frappe.db.get_single_value("SupplyCore Settings", k):
            frappe.db.set_single_value("SupplyCore Settings", k, v)
    if not frappe.db.get_single_value("SupplyCore Settings", "ven_v_keywords"):
        frappe.db.set_single_value("SupplyCore Settings", "ven_v_keywords", "hồi sức\nmáu\nlọc máu\ncấp cứu\ngây mê\nthở")
    if not frappe.db.exists("SC Approval Rule", "Rà soát VEN"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Rà soát VEN", "document_type": "SC VEN Review", "enabled": 1,
                        "priority": 0, "description": "F10: Hội đồng thuốc và điều trị / Hội đồng VTYT thẩm định → Trưởng phòng VT ban hành",
                        "steps": [{"step_no": 1, "role": "SupplyCore Council Member", "sla_hours": 120},
                                  {"step_no": 2, "role": "SupplyCore Manager", "sla_hours": 48}]}).insert(ignore_permissions=True)
