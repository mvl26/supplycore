"""UX-V66-07: tên người đề nghị trên phiếu đề nghị thay đổi đã lập."""

import frappe


def execute():
    frappe.reload_doc("supplycore", "doctype", "sc_change_request")
    frappe.db.sql("""update `tabSC Change Request` c join `tabUser` u on u.name = c.requested_by
                     set c.requested_by_name = u.full_name where ifnull(c.requested_by_name, '') = ''""")
