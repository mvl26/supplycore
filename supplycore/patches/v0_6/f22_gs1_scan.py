"""F22: quét GS1 — nhật ký quét, seri, loại mã GTIN, NCC của mã."""

import frappe


def execute():
    frappe.reload_doc("supplycore", "doctype", "sc_scan_log")
    for dt in ("sc_item_barcode", "sc_item", "sc_batch", "sc_purchase_receipt_item", "supplycore_settings"):
        frappe.reload_doc("supplycore", "doctype", dt)
    # loại mã cũ → tên mới
    frappe.db.sql("""UPDATE `tabSC Item Barcode` SET barcode_type = CASE
        WHEN barcode_type = 'EAN13' THEN 'GTIN-13' WHEN barcode_type = 'Other' THEN 'Khác' ELSE barcode_type END
        WHERE barcode_type IN ('EAN13', 'Other')""")
