"""SC Stock Count Campaign."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCStockCountCampaign(Document):
    def _mask_book(self):
        """UX-D4-12: đợt đếm mù đang đếm — người không phải quản lý không thấy SL sổ sách trong book_lines."""
        if not self.get("blind_count") or self.get("status") not in ("Đang đếm", "Đếm lại"):
            return False
        # UX-R5-G2-05: cùng quy tắc với Tồn kho / Sổ kho — chỉ che với người đếm; KTT, GĐ, kế toán, kiểm soát nội bộ vẫn thấy
        from supplycore.utils.stock_count import sees_book_during_blind
        return not sees_book_during_blind()

    def as_dict(self, *args, **kwargs):
        d = super().as_dict(*args, **kwargs)
        if self._mask_book():
            for b in d.get("book_lines") or []:
                b["book_qty"] = None
        return d

    def before_print(self, settings=None):
        # UX-R12-G2-01: mọi Print Format (PF-08, mẫu tự cấu hình nhanh / nâng cao) đều che tồn sổ như as_dict
        from supplycore.utils.stock_count import mask_blind_for_print
        mask_blind_for_print(self)

    def validate(self):
        if not self.is_new() and self._mask_book():
            # bản gửi lên từ giao diện mang book_qty đã che — giữ số sổ sách đã chốt
            saved = dict(frappe.db.sql("""SELECT name, book_qty FROM `tabSC Count Book Line`
                WHERE parent = %s AND parenttype = 'SC Stock Count Campaign'""", self.name))
            for b in self.book_lines:
                if b.name in saved:
                    b.book_qty = saved[b.name]
        from supplycore.utils.stock_count import validate_campaign
        validate_campaign(self)

    def before_submit(self):
        from supplycore.utils.stock_count import before_submit_campaign
        before_submit_campaign(self)

    def on_submit(self):
        from supplycore.utils.stock_count import on_submit_campaign
        on_submit_campaign(self)

    def before_approval_start(self):
        if self.status != "Chờ duyệt xử lý":
            frappe.throw(_("Chỉ trình duyệt xử lý chênh lệch sau khi hội đồng ký biên bản (đang: {0})").format(self.status))

    def on_cancel(self):
        frappe.throw(_("Đợt kiểm kê đã hoàn tất — điều chỉnh bằng phiếu điều chỉnh tồn mới"))

    @frappe.whitelist()
    def start(self):
        from supplycore.utils.stock_count import start
        return start(self)

    @frappe.whitelist()
    def close_counting(self):
        from supplycore.utils.stock_count import close_counting
        return close_counting(self)

    @frappe.whitelist()
    def sign_minutes(self, reason=None):
        from supplycore.utils.stock_count import sign_minutes
        return sign_minutes(self, reason=reason)

    @frappe.whitelist()
    def cancel_campaign(self, reason=None):
        from supplycore.utils.stock_count import cancel_campaign
        return cancel_campaign(self, reason)
