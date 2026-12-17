"""SC Receiving Inspection Record."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCReceivingInspectionRecord(Document):
    def validate(self):
        from supplycore.utils.inspection_record import validate
        validate(self)

    def before_submit(self):
        from supplycore.utils.inspection_record import before_submit
        before_submit(self)

    def on_submit(self):
        from supplycore.utils.inspection_record import on_submit
        on_submit(self)

    def on_cancel(self):
        from supplycore.utils.inspection_record import on_cancel
        on_cancel(self)

    @frappe.whitelist()
    def send_for_confirmation(self):
        from supplycore.utils.inspection_record import send_for_confirmation
        return send_for_confirmation(self.name)

    @frappe.whitelist()
    def confirm(self, opinion=None, dissent=0):
        from supplycore.utils.inspection_record import confirm
        return confirm(self.name, opinion, dissent)

    def on_trash(self):
        from supplycore.utils.inspection_record import on_trash
        on_trash(self)

    @frappe.whitelist()
    def withdraw(self):
        from supplycore.utils.inspection_record import withdraw
        return withdraw(self.name)

    @frappe.whitelist()
    def switch_to_current_council(self):
        from supplycore.utils.inspection_record import switch_to_current_council
        return switch_to_current_council(self.name)

    @frappe.whitelist()
    def approve_conditional(self, row=None):
        from supplycore.utils.inspection_record import approve_conditional, COND
        rows = [row] if row else [i.name for i in self.items if i.result == COND and not i.conditional_approved_by]
        for r in rows:
            approve_conditional(self.name, r)
        return len(rows)
