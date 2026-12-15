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
}


class SupplyCoreSettings(Document):
    def validate(self):
        self._validate_option_purchase_pct()
        self._validate_ranges()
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
