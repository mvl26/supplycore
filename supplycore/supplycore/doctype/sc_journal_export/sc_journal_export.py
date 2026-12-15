"""SC Journal Export."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCJournalExport(Document):
    def validate(self):
        from supplycore.utils.journal_export import validate_export
        validate_export(self)

    def before_submit(self):
        from supplycore.utils.journal_export import before_submit
        before_submit(self)

    def on_submit(self):
        from supplycore.utils.journal_export import on_submit
        on_submit(self)

    def on_cancel(self):
        from supplycore.utils.journal_export import on_cancel
        on_cancel(self)

    @frappe.whitelist()
    def precheck(self):
        from supplycore.utils.journal_export import precheck
        res = precheck(self)
        if self.docstatus == 0 and not self.is_new():
            self.db_set({"check_result": self.check_result, "entry_count": res["entries"], "total_debit": res["debit"],
                         "total_credit": res["credit"]})
        return res
