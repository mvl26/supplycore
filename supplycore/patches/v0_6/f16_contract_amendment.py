"""F16: phụ lục hợp đồng, lịch sử giá; quy tắc duyệt phụ lục; HĐ thêm trạng thái Liquidated (Đã thanh lý)."""

import frappe


def execute():
    for dt in ("sc_contract_amendment_line", "sc_contract_rate_history", "sc_contract_amendment", "fc_item", "framework_contract"):
        frappe.reload_doc("m1_contract", "doctype", dt)
    if not frappe.db.exists("SC Approval Rule", "Phụ lục hợp đồng"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Phụ lục hợp đồng", "document_type": "SC Contract Amendment",
                        "enabled": 1, "priority": 0, "description": "F16: Trưởng phòng VT kiểm tra, Giám đốc duyệt phụ lục",
                        "steps": [{"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 48},
                                  {"step_no": 2, "role": "SupplyCore Executive", "sla_hours": 72}]}).insert(ignore_permissions=True)
