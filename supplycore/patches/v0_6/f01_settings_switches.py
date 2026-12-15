"""F01: điền mặc định công tắc cấu hình mới và gộp trường trùng (F01-BR03).

- enforce_fefo            → fefo_strict_mode
- expiry_alert_days       → expiry_alert_days_warning
- fefo_min_shelf_life_days (ngày, chỉ cảnh báo mềm ở phiếu nhận) bị bỏ; ngưỡng hạn dùng tối thiểu dùng chung là
  min_remaining_shelf_life_months = 6 tháng — đúng mức SC Batch đang chặn (180 ngày hard-code) và mặc định đặc tả
- default_company (Link Company — không có ERPNext) bị bỏ
Giá trị cũ nằm trong tabSingles nên đọc bằng SQL (meta không còn các trường này).
"""

import frappe

LEGACY_FIELDS = ("enforce_fefo", "expiry_alert_days", "fefo_min_shelf_life_days", "default_company")
DT = "SupplyCore Settings"


def _raw(field):
    r = frappe.db.sql("select value from `tabSingles` where doctype=%s and field=%s", (DT, field))
    return r[0][0] if r and r[0][0] not in (None, "") else None


def _set_if_empty(field, value):
    if _raw(field) is None and value is not None:
        frappe.db.set_single_value(DT, field, value, update_modified=False)


def _acronym(name):
    words = [w for w in (name or "").replace("-", " ").split() if w]
    return "".join(w[0] for w in words).upper()[:20] or "BV"


def execute():
    frappe.reload_doc("supplycore", "doctype", "sc_signer")
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
    from supplycore.utils.settings import DEFAULTS

    # F01-BR03: gộp trường trùng — giá trị mới ưu tiên, trống thì lấy giá trị cũ
    _set_if_empty("fefo_strict_mode", _raw("enforce_fefo"))
    _set_if_empty("expiry_alert_days_warning", _raw("expiry_alert_days"))

    for field, value in DEFAULTS.items():
        _set_if_empty(field, value)

    _set_if_empty("hospital_short_name", _acronym(_raw("site_name")))

    frappe.db.sql(
        "delete from `tabSingles` where doctype=%s and field in %s", (DT, LEGACY_FIELDS)
    )
    frappe.clear_cache(doctype=DT)
    frappe.cache.delete_value("supplycore:settings")
