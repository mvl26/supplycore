"""SC Forecast Consolidation."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCForecastConsolidation(Document):
    def validate(self):
        from supplycore.utils.dept_forecast import validate_consolidation
        validate_consolidation(self)

    def on_submit(self):
        from supplycore.utils.dept_forecast import on_submit_consolidation
        on_submit_consolidation(self)

    def on_cancel(self):
        self.db_set("status", "Đã hủy")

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
