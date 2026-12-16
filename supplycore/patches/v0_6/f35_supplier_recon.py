"""F35: đối chiếu công nợ NCC — quy tắc KTT ký biên bản."""

import frappe


def execute():
    for dt in ("sc_reconciliation_difference", "sc_supplier_reconciliation"):
        frappe.reload_doc("m8_accounting", "doctype", dt)
    if not frappe.db.exists("SC Approval Rule", "Đối chiếu công nợ NCC"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Đối chiếu công nợ NCC", "document_type": "SC Supplier Reconciliation",
                        "enabled": 1, "priority": 0, "description": "F35: Kế toán lập, Kế toán trưởng ký biên bản",
                        "steps": [{"step_no": 1, "role": "SupplyCore Chief Accountant", "sla_hours": 72}]}).insert(ignore_permissions=True)  # UX-V13-03
