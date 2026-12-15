"""F29: tủ trực, cơ số, bù tủ — quy tắc duyệt cơ số."""

import frappe


def execute():
    for dt in ("sc_cabinet_par_item", "sc_cabinet_par_level", "sc_cabinet_replenishment_item", "sc_cabinet_replenishment"):
        frappe.reload_doc("m6_transfer", "doctype", dt)
    frappe.reload_doc("supplycore", "doctype", "sc_warehouse")
    if not frappe.db.exists("SC Approval Rule", "Cơ số tủ trực"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Cơ số tủ trực", "document_type": "SC Cabinet Par Level",
                        "enabled": 1, "priority": 0, "description": "F29: Trưởng khoa duyệt, phòng VT / khoa Dược duyệt cơ số",
                        "steps": [{"step_no": 1, "role": "SupplyCore Ward Staff", "sla_hours": 48},
                                  {"step_no": 2, "role": "SupplyCore Manager", "sla_hours": 72}]}).insert(ignore_permissions=True)
