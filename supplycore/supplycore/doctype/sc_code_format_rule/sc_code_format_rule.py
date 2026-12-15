"""SC Code Format Rule."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCCodeFormatRule(Document):
    def validate(self):
        import re
        try:
            re.compile(self.regex)
        except re.error as e:
            frappe.throw(_("Biểu thức chính quy không hợp lệ: {0}").format(e))
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            frappe.throw(_("Hiệu lực đến phải sau hiệu lực từ"))

    def on_update(self):
        frappe.cache.delete_value("supplycore:code_rules")
