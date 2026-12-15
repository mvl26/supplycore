"""SC Account Mapping."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCAccountMapping(Document):
    def validate(self):
        from supplycore.utils.journal_export import validate_mapping
        validate_mapping(self)

    @frappe.whitelist()
    def confirm(self):
        from supplycore.utils.journal_export import confirm_mappings
        return confirm_mappings([self.name])
