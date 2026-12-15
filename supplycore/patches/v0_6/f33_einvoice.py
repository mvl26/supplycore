"""F33: hóa đơn điện tử XML — doctype mới, trường trên hóa đơn mua, cấu hình."""

import frappe


def execute():
    for dt in ("sc_e_invoice_line", "sc_e_invoice_receipt", "sc_supplier_item_alias", "sc_e_invoice_inbox", "sc_purchase_invoice"):
        frappe.reload_doc("m8_accounting", "doctype", dt)
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
    if not frappe.db.get_single_value("SupplyCore Settings", "einvoice_price_tolerance"):
        frappe.db.set_single_value("SupplyCore Settings", "einvoice_price_tolerance", 1)
