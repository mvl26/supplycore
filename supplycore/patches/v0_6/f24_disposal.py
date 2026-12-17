"""F24: đề nghị hủy — vai trò ATHC, quy tắc duyệt "Hủy vật tư" (Trưởng phòng VT thẩm định; GĐ khi > 10 triệu)."""

import frappe


def execute():
    if not frappe.db.exists("Role", "SupplyCore Chemical Safety"):
        frappe.get_doc({"doctype": "Role", "role_name": "SupplyCore Chemical Safety", "desk_access": 1}).insert(ignore_permissions=True)
    for dt in ("sc_disposal_request_item", "sc_disposal_request", "sc_item", "supplycore_settings"):
        frappe.reload_doc("supplycore", "doctype", dt)
    if not frappe.db.exists("SC Approval Rule", "Hủy vật tư"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Hủy vật tư", "document_type": "SC Disposal Request",
                        "enabled": 1, "priority": 0, "description": "F24: thẩm định và phê duyệt hủy vật tư, hóa chất",
                        "steps": [{"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 48},
                                  {"step_no": 2, "role": "SupplyCore Executive", "amount_from": 10000001, "sla_hours": 72}]}
                       ).insert(ignore_permissions=True)
