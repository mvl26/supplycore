"""SC E-Invoice Inbox."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCEInvoiceInbox(Document):
    def validate(self):
        from supplycore.utils.einvoice import validate_inbox
        validate_inbox(self)

    def after_insert(self):
        from supplycore.utils.einvoice import after_insert
        after_insert(self)

    def on_trash(self):
        frappe.throw(_("F33-BR01: không xóa hóa đơn điện tử đã nhận (lưu tối thiểu 10 năm)"))

    @frappe.whitelist()
    def rematch(self):
        from supplycore.utils.einvoice import match
        match(self, learn=True)
        self.save()
        return self.status

    @frappe.whitelist()
    def apply_decision(self, decision, note=None):
        from supplycore.utils.einvoice import apply_decision
        return apply_decision(self, decision, note)
