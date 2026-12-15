"""SC Department Forecast."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCDepartmentForecast(Document):
    def validate(self):
        from supplycore.utils.dept_forecast import validate_forecast
        validate_forecast(self)

    def before_submit(self):
        if self.status != "Đã duyệt":
            frappe.throw(_("Phiếu dự trù được duyệt qua bảng tổng hợp (hoặc duyệt bổ sung)"))

    def on_cancel(self):
        self.db_set("status", "Đã hủy")

    @frappe.whitelist()
    def head_approve(self):
        from supplycore.utils.dept_forecast import head_approve
        return head_approve(self)

    @frappe.whitelist()
    def mark_adjusted(self):
        from supplycore.utils.dept_forecast import mark_adjusted
        return mark_adjusted(self)

    @frappe.whitelist()
    def autofill(self):
        from supplycore.utils.dept_forecast import autofill
        return autofill(self)

    @frappe.whitelist()
    def refresh_reference(self):
        from supplycore.utils.dept_forecast import refresh_reference
        return refresh_reference(self)

    @frappe.whitelist()
    def approve_supplement(self):
        from supplycore.utils.dept_forecast import approve_supplement
        return approve_supplement(self)
