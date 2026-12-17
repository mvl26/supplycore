"""UX-V33-02: yêu cầu chuyển kho sinh từ phiếu bù tủ trực (đã duyệt theo cơ số) ghi đúng trạng thái duyệt."""
import frappe


def execute():
    frappe.db.sql("""UPDATE `tabSC Transfer Request` SET approval_status = 'Đã duyệt', requires_manager_approval = 0
        WHERE docstatus = 1 AND transfer_type = 'Replenishment' AND IFNULL(approval_status, '') IN ('', 'Nháp')""")
