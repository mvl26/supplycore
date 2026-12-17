"""UX-V20-02: Yêu cầu cấp phát duyệt qua bộ máy F03 — trước đây người lập bấm Ghi sổ là thành "Đã duyệt"."""
import frappe


def execute():
    frappe.reload_doc("m7_dispensing", "doctype", "sc_dispensing_request")
    if not frappe.db.exists("SC Approval Rule", "Yêu cầu cấp phát"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Yêu cầu cấp phát", "document_type": "SC Dispensing Request",
                        "enabled": 1, "priority": 0,
                        "description": "Khoa lập yêu cầu cấp phát; Trưởng phòng VT / Trưởng khoa Dược duyệt rồi hệ thống tự ghi sổ. "
                                       "Người lập không tự duyệt.",
                        "steps": [{"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 24,
                                   "require_comment_on_reject": 1}]}).insert(ignore_permissions=True)
    # Phiếu cũ đã ghi sổ: coi như đã duyệt theo cơ chế cũ
    frappe.db.sql("""UPDATE `tabSC Dispensing Request` SET approval_status = 'Đã duyệt'
                     WHERE docstatus = 1 AND IFNULL(approval_status, '') IN ('', 'Nháp')""")
    frappe.db.sql("""UPDATE `tabSC Dispensing Request` SET approval_status = 'Nháp'
                     WHERE docstatus = 0 AND IFNULL(approval_status, '') = ''""")
