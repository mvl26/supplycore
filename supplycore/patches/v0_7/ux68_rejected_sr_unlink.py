"""UX-V68-09: phiếu điều chỉnh tồn đã bị từ chối — phiếu kiểm kê bỏ liên kết để lập lại / xóa được."""

import frappe


def execute():
    frappe.db.sql("""update `tabSC Inventory Count Sheet` c join `tabSC Stock Reconciliation` r on r.name = c.stock_reconciliation
                     set c.stock_reconciliation = null where r.status = 'Rejected' and r.docstatus = 0""")
