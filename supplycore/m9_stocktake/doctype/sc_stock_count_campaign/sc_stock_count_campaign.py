"""SC Stock Count Campaign."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCStockCountCampaign(Document):
    def validate(self):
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
