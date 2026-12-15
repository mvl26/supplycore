"""SC ABC Analysis."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCABCAnalysis(Document):
    def validate(self):
        from supplycore.utils.abc_analysis import validate_analysis
        validate_analysis(self)

    def on_submit(self):
        from supplycore.utils.abc_analysis import on_submit
        on_submit(self)

    def on_cancel(self):
        from supplycore.utils.abc_analysis import on_cancel
        on_cancel(self)

    @frappe.whitelist()
    def recompute(self):
        from supplycore.utils.abc_analysis import compute
        compute(self)
        self.save()
        return {"item_count": self.item_count, "total_value": self.total_value}
