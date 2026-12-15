"""F08: bảng quy đổi ĐVT từ buy_uom/use_uom/uom_conversion_factor (BR05); bật lô theo loại hàng (BR01);
điều kiện bảo quản mặc định; stock_qty cho dòng chứng từ cũ."""

import frappe
from frappe.utils import flt

CONDITIONS = [
    {"condition_name": "Nhiệt độ phòng (15–30 °C)", "temp_min": 15, "temp_max": 30, "humidity_max": 75},
    {"condition_name": "Mát (8–15 °C)", "temp_min": 8, "temp_max": 15, "humidity_max": 70},
    {"condition_name": "Lạnh (2–8 °C)", "temp_min": 2, "temp_max": 8, "cold_chain": 1},
    {"condition_name": "Đông lạnh (≤ -10 °C)", "temp_max": -10, "cold_chain": 1},
]


def execute():
    for dt in ("sc_item_uom_conversion", "sc_storage_condition", "sc_item", "sc_warehouse", "sc_purchase_receipt_item",
               "sc_stock_entry_item", "sc_purchase_order_item", "sc_material_request_item"):
        frappe.reload_doc("supplycore", "doctype", dt)
    frappe.reload_doc("m4_wms", "doctype", "bin_location")
    for c in CONDITIONS:
        if not frappe.db.exists("SC Storage Condition", c["condition_name"]):
            frappe.get_doc({"doctype": "SC Storage Condition", **c}).insert(ignore_permissions=True)

    from supplycore.utils.item_master import conversion_text

    for it in frappe.get_all("SC Item", fields=["name", "uom", "buy_uom", "use_uom", "uom_conversion_factor", "item_type"]):
        if not it.uom or frappe.db.exists("SC Item UOM Conversion", {"parent": it.name}):
            continue
        rows = [{"uom": it.uom, "conversion_factor": 1, "is_default_purchase": 1, "is_default_issue": 1}]
        if it.buy_uom and it.buy_uom != it.uom and flt(it.uom_conversion_factor) > 0:
            rows[0]["is_default_purchase"] = 0
            rows.append({"uom": it.buy_uom, "conversion_factor": flt(it.uom_conversion_factor), "is_default_purchase": 1})
        if it.use_uom and it.use_uom not in (it.uom, it.buy_uom):
            pass  # ĐVT dùng khác cả gốc và mua nhưng không có hệ số → để rà soát danh mục báo
        for i, r in enumerate(rows, 1):
            frappe.get_doc({"doctype": "SC Item UOM Conversion", "parent": it.name, "parenttype": "SC Item",
                            "parentfield": "uom_conversions", "idx": i, **r}).db_insert()
        text = conversion_text(it.uom, [frappe._dict(r) for r in rows])
        upd = {"uom_conversion_text": text}
        if (it.item_type or "Vật tư khác") != "Vật tư khác":
            upd["has_batch_no"] = 1  # BR01
        frappe.db.set_value("SC Item", it.name, upd, update_modified=False)
    for child in ("SC Purchase Receipt Item", "SC Stock Entry Item", "SC Purchase Order Item", "SC Material Request Item"):
        frappe.db.sql(f"UPDATE `tab{child}` SET conversion_factor = 1, stock_qty = qty WHERE IFNULL(stock_qty, 0) = 0")
