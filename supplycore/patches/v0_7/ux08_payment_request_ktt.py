"""UX-V03: đề nghị thanh toán duyệt Kế toán trưởng (KTT) → Giám đốc theo F03-BR03; trước đây bậc 1 là Kế toán."""
import frappe


def execute():
    if not frappe.db.exists("Role", "SupplyCore Chief Accountant"):
        frappe.get_doc({"doctype": "Role", "role_name": "SupplyCore Chief Accountant", "desk_access": 1}).insert(ignore_permissions=True)
    for name in frappe.get_all("SC Approval Rule", filters={"document_type": "SC Payment Request"}, pluck="name"):
        for s in frappe.get_all("SC Approval Step", filters={"parent": name, "step_no": 1, "role": "SupplyCore Accountant"},
                                pluck="name"):
            frappe.db.set_value("SC Approval Step", s, "role", "SupplyCore Chief Accountant", update_modified=False)
    frappe.clear_cache()
