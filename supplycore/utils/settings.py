"""Đọc SupplyCore Settings (F01) — một chỗ duy nhất cho code nghiệp vụ.

Giá trị cache theo site, xóa khi lưu Settings. Trường thiếu (chưa migrate) dùng mặc định của đặc tả.
"""

import frappe
from frappe.utils import cint

CACHE_KEY = "supplycore:settings"

DEFAULTS = {
    "hospital_type": "Công lập khác",
    "apply_procurement_law": 1,
    "has_bhyt": 1,
    "enable_chemical_module": 1,
    "enable_special_control": 0,
    "receiving_mode": "Nhập kho Chờ kiểm nhập",
    "inspection_deadline_days": 7,
    "min_remaining_shelf_life_months": 6,
    "ward_cabinet_deduct_mode": "Khi bù cơ số",
    "quota_enforcement": "Cần duyệt thêm",
    "accounting_mode": "Giữ công nợ và xuất bút toán",
    "chart_of_accounts_template": "TT 24/2024/TT-BTC",
    "count_cycle_main_months": 1,
    "count_cycle_cabinet_months": 3,
    "env_log_times_per_day": 2,
    "supplier_doc_warning_days": 60,
    "import_license_warning_days": 90,
    "option_purchase_max_pct": 30,
    "backdate_limit_days": 3,
    "transfer_receive_overdue_days": 2,
    "fefo_strict_mode": 1,
    "expiry_alert_days_critical": 30,
    "expiry_alert_days_warning": 90,
}

# Trường KHÔNG được trả cho SPA (endpoint, danh sách email, ...) — F01: "không trả về endpoint, khóa"
PRIVATE_FIELDS = {"his_endpoint", "bhyt_endpoint", "sms_gateway_endpoint", "email_alert_recipients", "change_reason"}


def get_settings() -> dict:
    """Dict các giá trị Settings (đã điền mặc định)."""
    cached = frappe.cache.get_value(CACHE_KEY)
    if cached:
        return cached
    data = dict(DEFAULTS)
    try:
        doc = frappe.get_cached_doc("SupplyCore Settings")
        for df in doc.meta.fields:
            if df.fieldtype in ("Section Break", "Column Break", "Tab Break", "Table"):
                continue
            v = doc.get(df.fieldname)
            if v is not None and v != "":
                data[df.fieldname] = v
            elif df.fieldtype == "Check":
                data[df.fieldname] = cint(v)
        data["signers"] = [
            {"chuc_danh": r.chuc_danh, "ho_ten": r.ho_ten, "user": r.user} for r in (doc.get("signers") or [])
        ]
    except Exception:
        pass
    frappe.cache.set_value(CACHE_KEY, data)
    return data


def get(field, default=None):
    return get_settings().get(field, default)


def has_bhyt() -> bool:
    return bool(cint(get("has_bhyt", 1)))


def apply_procurement_law() -> bool:
    return bool(cint(get("apply_procurement_law", 1)))


def fefo_strict() -> bool:
    return bool(cint(get("fefo_strict_mode", 1)))


def min_shelf_life_months() -> int:
    return cint(get("min_remaining_shelf_life_months", 6))


def min_shelf_life_days() -> int:
    """Hạn dùng còn lại tối thiểu khi nhập, quy ra ngày (1 tháng = 30 ngày) cho các phép so sánh date_diff."""
    return min_shelf_life_months() * 30


def bhyt_api(fn):
    """Decorator cho API BHYT (F01-BR05): has_bhyt = 0 thì gọi qua /api/method bị từ chối.

    Chỉ chặn khi chính hàm này là endpoint được gọi; gọi nội bộ từ code khác vẫn chạy.
    """
    import functools

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        cmd = (getattr(frappe.local, "form_dict", None) or {}).get("cmd")
        if cmd == f"{fn.__module__}.{fn.__name__}" and not has_bhyt():
            frappe.throw(frappe._("Bệnh viện không khám chữa bệnh BHYT — chức năng BHYT đang tắt (Cấu hình hệ thống)."),
                         frappe.PermissionError)
        return fn(*args, **kwargs)

    return wrapper
