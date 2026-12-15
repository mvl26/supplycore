"""F05: vai trò Thành viên hội đồng + quy tắc duyệt hội đồng (GĐ duyệt)."""

import frappe


def execute():
    for dt in ("sc_council_member", "sc_council"):
        frappe.reload_doc("supplycore", "doctype", dt)
    from supplycore.utils.council import ensure_role

    ensure_role()
    if not frappe.db.exists("SC Approval Rule", "Hội đồng"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Hội đồng", "document_type": "SC Council",
                        "priority": 10, "enabled": 1, "description": "F05: GĐ duyệt quyết định thành lập hội đồng",
                        "steps": [{"step_no": 1, "role": "SupplyCore Executive", "require_comment_on_reject": 1,
                                   "sla_hours": 48}]}).insert(ignore_permissions=True)
