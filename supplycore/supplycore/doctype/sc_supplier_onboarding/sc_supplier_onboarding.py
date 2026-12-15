"""SC Supplier Onboarding."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCSupplierOnboarding(Document):
    def validate(self):
        from supplycore.utils.supplier_onboarding import validate
        validate(self)

    def before_submit(self):
        from supplycore.utils.supplier_onboarding import before_submit
        before_submit(self)

    def on_submit(self):
        from supplycore.utils.supplier_onboarding import on_submit
        on_submit(self)

    def on_cancel(self):
        from supplycore.utils.supplier_onboarding import on_cancel
        on_cancel(self)

    def on_approval_rejected(self, comment=None):
        from supplycore.utils.supplier_onboarding import on_approval_rejected
        on_approval_rejected(self, comment)
