"""SC Consumption Norm."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCConsumptionNorm(Document):
    def validate(self):
        from supplycore.utils.consumption_norm import validate_norm
        validate_norm(self)

    def on_submit(self):
        from supplycore.utils.consumption_norm import on_submit
        on_submit(self)

    def on_cancel(self):
        from supplycore.utils.consumption_norm import on_cancel
        on_cancel(self)

    def after_approval_set(self):
        if self.docstatus == 0:
            self.db_set("status", "Chờ duyệt" if self.approval_status == "Chờ duyệt" else "Nháp", update_modified=False)

    @frappe.whitelist()
    def copy_from(self, norm):
        from supplycore.utils.consumption_norm import copy_from
        copy_from(self, norm)
        self.save()

    @frappe.whitelist()
    def suggest_from_actual(self):
        from supplycore.utils.consumption_norm import suggest_from_actual
        n = suggest_from_actual(self)
        self.save()
        return n
