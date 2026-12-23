"""UX-R7-G3-06: Desk hiện "$" cho tiền VND — bật tiền tệ VND (ký hiệu ₫ bên phải, số #.###,##, không lẻ) và đặt
tiền tệ mặc định của hệ thống = VND. Idempotent: chỉ ghi khi khác giá trị mong muốn.

Site không có ERPNext (không có Company / Global Defaults) → tiền tệ mặc định nằm ở System Settings.currency và
DefaultValue "currency" (__default). Nếu có Company / Global Defaults (cài ERPNext) thì đặt default_currency = VND khi
còn trống.
"""
import frappe

CURRENCY = {"enabled": 1, "symbol": "₫", "symbol_on_right": 1, "number_format": "#.###,##",
            "fraction": "Hào", "fraction_units": 10, "smallest_currency_fraction_value": 1}


def apply():
    changed = []
    if not frappe.db.exists("Currency", "VND"):
        frappe.get_doc({"doctype": "Currency", "currency_name": "VND", **CURRENCY}).insert(ignore_permissions=True)
        changed.append("Currency VND (tạo mới)")
    else:
        cur = frappe.db.get_value("Currency", "VND", list(CURRENCY), as_dict=True)
        diff = {k: v for k, v in CURRENCY.items() if str(cur.get(k) if cur.get(k) is not None else "") != str(v)
                and not (isinstance(v, int) and frappe.utils.flt(cur.get(k)) == v)}
        if diff:
            frappe.db.set_value("Currency", "VND", diff, update_modified=False)
            changed.append("Currency VND: " + ", ".join(diff))
    if frappe.db.get_single_value("System Settings", "currency") != "VND":
        frappe.db.set_single_value("System Settings", "currency", "VND")
        changed.append("System Settings.currency = VND")
    if frappe.db.get_default("currency") != "VND":
        frappe.db.set_default("currency", "VND")
        changed.append("DefaultValue currency = VND")
    if frappe.db.table_exists("Company") and frappe.get_meta("Company").has_field("default_currency"):
        for c in frappe.get_all("Company", filters={"default_currency": ["in", ["", None]]}, pluck="name"):
            frappe.db.set_value("Company", c, "default_currency", "VND", update_modified=False)
            changed.append(f"Company {c}.default_currency = VND")
    if frappe.db.exists("DocType", "Global Defaults") and \
            frappe.get_meta("Global Defaults").has_field("default_currency") and \
            not frappe.db.get_single_value("Global Defaults", "default_currency"):
        frappe.db.set_single_value("Global Defaults", "default_currency", "VND")
        changed.append("Global Defaults.default_currency = VND")
    if changed:
        frappe.clear_cache()
    return changed


def execute():
    apply()
