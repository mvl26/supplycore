"""UX-R02: yêu cầu chuyển kho duyệt qua bộ máy F03 — trước đây tự duyệt khi người lập submit."""
import frappe


def execute():
    frappe.reload_doc("m6_transfer", "doctype", "sc_transfer_request")
    if not frappe.db.exists("SC Approval Rule", "Yêu cầu chuyển kho"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Yêu cầu chuyển kho", "document_type": "SC Transfer Request",
                        "enabled": 1, "priority": 0, "condition_python": "cint(doc.requires_manager_approval)",
                        "description": "Chuyển tới/từ kho khoa: Trưởng phòng VT / Trưởng khoa Dược duyệt. Chuyển giữa kho chính không cần duyệt.",
                        "steps": [{"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 24}]}).insert(ignore_permissions=True)
    # Chứng từ cũ: đã ghi sổ coi như đã duyệt (theo cơ chế cũ)
    frappe.db.sql("""UPDATE `tabSC Transfer Request` SET approval_status = 'Đã duyệt'
                     WHERE docstatus = 1 AND IFNULL(approval_status, '') IN ('', 'Nháp')""")
