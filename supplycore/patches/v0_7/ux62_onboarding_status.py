"""UX-V62-06: hồ sơ thẩm định nháp — cột trạng thái theo bước duyệt (Chờ duyệt / Từ chối)."""

import frappe


def execute():
    frappe.db.sql("""update `tabSC Supplier Onboarding` set status=approval_status
                     where docstatus=0 and approval_status in ('Chờ duyệt', 'Từ chối') and status != approval_status""")
