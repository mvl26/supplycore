"""SC Cabinet Replenishment."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCCabinetReplenishment(Document):
    def validate(self):
        from supplycore.utils.ward_cabinet import validate_replenishment
        validate_replenishment(self)

    def on_submit(self):
        from supplycore.utils.ward_cabinet import submit_replenishment
        submit_replenishment(self)

    def on_cancel(self):
        from supplycore.utils.ward_cabinet import cancel_replenishment
        cancel_replenishment(self)

    @frappe.whitelist()
    def refresh_lines(self):
        from supplycore.utils.ward_cabinet import fill_lines
        fill_lines(self)
        self.save()
