"""SC Supplier Doc Type."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCSupplierDocType(Document):
    def validate(self):
        if self.warn_days is not None and self.warn_days < 0:
            frappe.throw(_("Số ngày cảnh báo không được âm"))
