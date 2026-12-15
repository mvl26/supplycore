"""SC Period Closing."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCPeriodClosing(Document):
    def validate(self):
        from supplycore.utils.period_lock import validate_closing
        validate_closing(self)

    def on_submit(self):
        from supplycore.utils.period_lock import lock
        lock(self)

    def on_cancel(self):
        self.db_set("status", "Mở")

    @frappe.whitelist()
    def reopen(self, reason=None):
        from supplycore.utils.period_lock import reopen
        return reopen(self, reason)

    @frappe.whitelist()
    def relock(self):
        from supplycore.utils.period_lock import lock
        return lock(self)
