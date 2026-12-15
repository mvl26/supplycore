"""SC Quotation Comparison."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCQuotationComparison(Document):
    def validate(self):
        from supplycore.utils.po_source import validate_comparison
        validate_comparison(self)
