"""UX-W03: phiếu đổi trạng thái lô duyệt qua bộ máy F03 theo bảng "Ai duyệt" của F23 — trước đây người lập tự ghi sổ."""
import frappe

MANAGER_COND = "doc.to_status == 'Chờ hủy' or (doc.to_status == 'Khả dụng' and doc.from_status in ('Biệt trữ', 'Tạm khóa'))"


def execute():
    frappe.reload_doc("supplycore", "doctype", "sc_batch_status_change")
    rules = [
        ("Đổi trạng thái lô — Trưởng phòng VT", MANAGER_COND, "SupplyCore Manager", 10,
         "Chuyển sang Chờ hủy; trả Biệt trữ / Tạm khóa về Khả dụng: Trưởng phòng VT duyệt (F23)."),
        ("Đổi trạng thái lô — QC", f"not ({MANAGER_COND})", "QC Officer", 0,
         "Các chuyển khác (Chờ kiểm nhập → Khả dụng / Biệt trữ, Khả dụng → Biệt trữ / Tạm khóa): QC duyệt (F23)."),
    ]
    for name, cond, role, prio, desc in rules:
        if frappe.db.exists("SC Approval Rule", name):
            continue
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": name, "document_type": "SC Batch Status Change",
                        "enabled": 1, "priority": prio, "condition_python": cond, "description": desc,
                        "steps": [{"step_no": 1, "role": role, "sla_hours": 24}]}).insert(ignore_permissions=True)
    frappe.db.sql("""UPDATE `tabSC Batch Status Change` SET approval_status = 'Đã duyệt'
                     WHERE docstatus = 1 AND IFNULL(approval_status, '') IN ('', 'Nháp')""")
