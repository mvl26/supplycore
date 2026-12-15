"""SC Disposal Request."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCDisposalRequest(Document):
    def validate(self):
        from supplycore.utils.disposal import validate
        validate(self)

    def before_submit(self):
        from supplycore.utils.disposal import before_submit
        before_submit(self)

    def on_submit(self):
        from supplycore.utils.disposal import on_submit
        on_submit(self)

    def on_cancel(self):
        from supplycore.utils.disposal import on_cancel
        on_cancel(self)

    def after_approval_set(self):
        from supplycore.utils.disposal import sync_status
        sync_status(self, persist=True)

    @frappe.whitelist()
    def confirm_chemical_safety(self):
        from supplycore.utils.disposal import confirm_chemical_safety
        return confirm_chemical_safety(self)
