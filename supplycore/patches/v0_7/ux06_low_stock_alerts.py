"""UX-B06: cảnh báo tồn thấp đang mở — đóng nếu tồn khả dụng đã đủ, cập nhật số và tiêu đề tiếng Việt."""
import re

import frappe


def execute():
    from supplycore.utils.stock_levels import resolve_low_stock

    for a in frappe.get_all("SC Alert", filters={"alert_type": "low_stock", "resolved": 0},
                            fields=["name", "title", "reference_doctype", "reference_name"]):
        t = re.sub(r"^Item (\S+) dưới safety stock(?: @ (.+))?$",
                   lambda m: f"Vật tư {m.group(1)} dưới tồn an toàn" + (f" tại {m.group(2)}" if m.group(2) else ""),
                   a.title or "")
        if t != a.title:
            frappe.db.set_value("SC Alert", a.name, "title", t, update_modified=False)
        if a.reference_doctype == "SC Item" and a.reference_name:
            resolve_low_stock(a.reference_name)
