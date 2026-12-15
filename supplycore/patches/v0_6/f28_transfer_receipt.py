"""F28: xác nhận nhận hàng khi chuyển kho — phiếu chuyển cũ coi là một bước (đã nhận)."""

import frappe


def execute():
    frappe.reload_doc("m6_transfer", "doctype", "sc_transfer_receipt_item")
    frappe.reload_doc("m6_transfer", "doctype", "sc_transfer_receipt")
    frappe.reload_doc("m6_transfer", "doctype", "sc_transfer_request")
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
    frappe.db.sql("""UPDATE `tabSC Transfer Request` SET sc_transfer_mode = 'Một bước'
        WHERE IFNULL(sc_transfer_mode, '') = '' AND docstatus > 0""")
    frappe.db.sql("""UPDATE `tabSC Transfer Request` SET sc_receive_status = 'Đã nhận đủ'
        WHERE status = 'Received' AND IFNULL(sc_receive_status, '') = ''""")
