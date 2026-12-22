"""SupplyCore Settings — công tắc cấu hình theo loại bệnh viện (F01)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

# F01-BR02: đổi các trường này bắt buộc nhập lý do
REASON_REQUIRED_FIELDS = (
    "apply_procurement_law",
    "has_bhyt",
    "accounting_mode",
    "chart_of_accounts_template",
)

OPTION_PURCHASE_MAX_PCT_LIMIT = 30  # Luật Đấu thầu 2023, Điều 39 khoản 8

# Phạm vi hợp lệ cho các trường số (min, max)
INT_RANGES = {
    "inspection_deadline_days": (1, 30),
    "min_remaining_shelf_life_months": (0, 60),
    "count_cycle_main_months": (1, 24),
    "count_cycle_cabinet_months": (1, 24),
    "env_log_times_per_day": (1, 24),
    "supplier_doc_warning_days": (0, 365),
    "import_license_warning_days": (0, 365),
    "backdate_limit_days": (0, 31),
    "transfer_receive_overdue_days": (0, 30),
    # UX-D5-07: các ngưỡng còn thiếu kiểm khoảng
    "min_inspection_members": (3, 15),
    "audit_log_retention_days": (365, 36500),
    "expiry_alert_days_critical": (1, 365),
    "expiry_alert_days_warning": (1, 730),
}


class SupplyCoreSettings(Document):
    def validate(self):
        self._validate_option_purchase_pct()
        self._validate_ranges()
        self._validate_cross()
        self._validate_change_reason()
        self._validate_chart_of_accounts()

    def on_update(self):
        # F01-BR02: lý do đã nằm trong Version của lần lưu này → xóa trắng, không tạo Version mới
        if self.change_reason:
            frappe.db.set_single_value("SupplyCore Settings", "change_reason", "", update_modified=False)
        clear_settings_cache()

    # F01-BR04
    def _validate_option_purchase_pct(self):
        pct = flt(self.option_purchase_max_pct)
        if pct < 0 or pct > OPTION_PURCHASE_MAX_PCT_LIMIT:
            frappe.throw(
                _("Trần mua thêm phải từ 0 đến {0}% (Luật Đấu thầu 2023, Điều 39 khoản 8). Giá trị nhập: {1}%.")
                .format(OPTION_PURCHASE_MAX_PCT_LIMIT, pct),
                title=_("Vượt trần mua thêm"),
            )

    def _validate_ranges(self):
        for field, (lo, hi) in INT_RANGES.items():
            v = cint(self.get(field))
            if v < lo or v > hi:
                label = self.meta.get_label(field)
                frappe.throw(_("{0} phải từ {1} đến {2}.").format(label, lo, hi))

    def _validate_cross(self):
        """UX-D5-07: kiểm chéo giữa các ngưỡng."""
        lab = self.meta.get_label
        for f in ("po_approval_threshold", "fc_executive_threshold", "quotation_compare_threshold", "large_variance_threshold"):
            if self.meta.has_field(f) and flt(self.get(f)) < 0:
                frappe.throw(_("{0} không được âm.").format(lab(f)))
        if self.meta.has_field("default_safety_stock_pct") and not 0 <= flt(self.default_safety_stock_pct) <= 100:
            frappe.throw(_("{0} phải từ 0 đến 100.").format(lab("default_safety_stock_pct")))
        if cint(self.get("expiry_alert_days_critical")) >= cint(self.get("expiry_alert_days_warning")):
            frappe.throw(_("{0} phải nhỏ hơn {1}.").format(lab("expiry_alert_days_critical"), lab("expiry_alert_days_warning")))
        a, b = flt(self.get("abc_threshold_a")), flt(self.get("abc_threshold_b"))
        if self.meta.has_field("abc_threshold_a") and not (0 < a < b <= 100):
            frappe.throw(_("Ngưỡng ABC phải thỏa 0 < {0} < {1} ≤ 100.").format(lab("abc_threshold_a"), lab("abc_threshold_b")))

    # F01-BR02
    def _validate_change_reason(self):
        before = self.get_doc_before_save()
        if not before:
            return
        changed = [f for f in REASON_REQUIRED_FIELDS if str(before.get(f) or "") != str(self.get(f) or "")]
        if changed and not (self.change_reason or "").strip():
            labels = ", ".join(self.meta.get_label(f) for f in changed)
            frappe.throw(_("Đổi {0} bắt buộc nhập Lý do thay đổi.").format(labels), title=_("Thiếu lý do"))

    def _validate_chart_of_accounts(self):
        before = self.get_doc_before_save()
        if not before or before.chart_of_accounts_template == self.chart_of_accounts_template:
            return
        if frappe.db.exists("SC GL Entry", {}):
            frappe.throw(
                _("Không đổi được Hệ thống tài khoản vì đã có bút toán (SC GL Entry)."),
                title=_("Đã phát sinh bút toán"),
            )


def clear_settings_cache():
    from supplycore.utils.settings import CACHE_KEY

    frappe.cache.delete_value(CACHE_KEY)
