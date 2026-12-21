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

    def on_trash(self):
        # UX-V79: người lập (khoa) chỉ xóa phiếu của mình khi còn Nháp; Trưởng phòng VT xóa được cả phiếu đã gửi (V73-03)
        if self.status != "Nháp" and not ({"SupplyCore Manager", "System Manager"} & set(frappe.get_roles())) \
                and frappe.session.user != "Administrator":
            frappe.throw(_("Phiếu đã gửi phòng Vật tư — khoa không xóa được. Nhờ Trưởng phòng VT xử lý."))
        # UX-V73-03: Trưởng phòng xóa phiếu khoa nháp (kể cả đã gửi phòng VT) → bỏ khỏi đợt tổng hợp còn nháp
        if self.consolidation:
            if frappe.db.get_value("SC Forecast Consolidation", self.consolidation, "docstatus") == 1:
                frappe.throw(_("Đợt tổng hợp {0} đã duyệt — không xóa phiếu khoa").format(self.consolidation))
            frappe.db.delete("SC Forecast Consolidation Dept", {"parent": self.consolidation, "forecast": self.name})
            self.db_set("consolidation", None, update_modified=False)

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
