"""UX-V29-01: hóa đơn còn nợ nhưng vẫn mang "Paid" / "Partly Paid" sai sau khi hủy phiếu chi — tính lại trạng thái."""
import frappe


def execute():
    from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import update_outstanding

    for n in frappe.get_all("SC Purchase Invoice", filters={"docstatus": 1, "status": ["in", ["Paid", "Partly Paid"]]},
                            pluck="name"):
        update_outstanding(n)
