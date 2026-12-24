"""UX-R11-G1-02: mã cỡ (F39) tạo tự động từng chép nguyên mức tồn của mã gốc → cảnh báo dưới tồn an toàn cho từng cỡ.
Đặt về 0 các mức tồn của mã cỡ CHỈ khi trùng y mã gốc (mức riêng người dùng đã nhập khác mã gốc thì giữ). Idempotent."""

import frappe
from frappe.utils import flt

LEVELS = ("safety_stock", "reorder_level", "max_stock")
ROW_LEVELS = ("safety_stock", "reorder_level", "max_stock")


def execute():
    from supplycore.utils.stock_levels import size_base_map
    reset = []
    for code, base in size_base_map().items():
        a = frappe.db.get_value("SC Item", code, LEVELS, as_dict=True)
        b = frappe.db.get_value("SC Item", base, LEVELS, as_dict=True)
        if not a or not b:
            continue
        if any(flt(a[f]) for f in LEVELS) and all(abs(flt(a[f]) - flt(b[f])) < 1e-9 for f in LEVELS):
            frappe.db.set_value("SC Item", code, {f: 0 for f in LEVELS}, update_modified=False)
            reset.append(code)
        base_rows = {(r.warehouse, tuple(flt(r[f]) for f in ROW_LEVELS))
                     for r in frappe.get_all("SC Item Reorder", filters={"parent": base, "parenttype": "SC Item"},
                                             fields=["warehouse", *ROW_LEVELS])}
        for r in frappe.get_all("SC Item Reorder", filters={"parent": code, "parenttype": "SC Item"},
                                fields=["name", "warehouse", *ROW_LEVELS]):
            if (r.warehouse, tuple(flt(r[f]) for f in ROW_LEVELS)) in base_rows:
                frappe.db.delete("SC Item Reorder", r.name)
                if code not in reset:
                    reset.append(code)
    return reset
