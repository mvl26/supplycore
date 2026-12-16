"""UX-B04: kho đã từng nhận hàng NCC nhưng không phải kho chính (Department…) → tạo 4 kho con F23."""
import frappe


def execute():
    from supplycore.utils import batch_status as bs

    whs = set(frappe.db.sql_list("""SELECT DISTINCT pri.warehouse
        FROM `tabSC Purchase Receipt Item` pri JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
        WHERE IFNULL(pr.is_return, 0) = 0"""))
    whs |= set(frappe.db.sql_list("SELECT DISTINCT to_warehouse FROM `tabSC Purchase Receipt` WHERE IFNULL(is_return, 0) = 0"))
    for wh in filter(None, whs):
        if frappe.db.exists("SC Warehouse", wh) and bs.is_usable(wh):
            bs.create_temp_children(frappe.get_doc("SC Warehouse", wh), force=True)
    frappe.clear_cache(doctype="SC Warehouse")
