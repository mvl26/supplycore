"""SC Forecast Consolidation."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCForecastConsolidation(Document):
    def validate(self):
        from supplycore.utils.dept_forecast import validate_consolidation
        validate_consolidation(self)

    def before_approval_start(self):
        from supplycore.utils.dept_forecast import check_consolidation_lines
        check_consolidation_lines(self)  # UX-R10-G1-03

    def before_submit(self):
        from supplycore.utils.dept_forecast import check_consolidation_lines
        check_consolidation_lines(self)  # UX-R10-G1-03

    def on_submit(self):
        from supplycore.utils.dept_forecast import on_submit_consolidation
        on_submit_consolidation(self)

    def on_cancel(self):
        self.db_set("status", "Đã hủy")

    def on_trash(self):
        # UX-V73-03: xóa đợt nháp → gỡ liên kết các phiếu dự trù khoa (phiếu khoa giữ nguyên, gắn được vào đợt khác)
        frappe.db.sql("""UPDATE `tabSC Department Forecast` SET consolidation = NULL
            WHERE consolidation = %s AND docstatus = 0""", self.name)

    @frappe.whitelist()
    def open_round(self):
        from supplycore.utils.dept_forecast import open_round
        return open_round(self)

    @frappe.whitelist()
    def consolidate(self):
        from supplycore.utils.dept_forecast import consolidate
        return consolidate(self)

    @frappe.whitelist()
    def make_procurement_plan(self, warehouse=None):
        from supplycore.utils.dept_forecast import make_procurement_plan
        return make_procurement_plan(self, warehouse)
