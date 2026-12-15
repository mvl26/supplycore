"""SC Supplier Scorecard."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCSupplierScorecard(Document):
    def validate(self):
        from supplycore.utils.scorecard import validate_scorecard
        validate_scorecard(self)

    def before_approval_start(self):
        from supplycore.utils.scorecard import before_approval_start
        before_approval_start(self)

    def on_submit(self):
        from supplycore.utils.scorecard import on_submit
        on_submit(self)

    def on_cancel(self):
        self.db_set("status", "Đã hủy")

    def after_approval_set(self):
        if self.docstatus == 0:
            self.db_set("status", "Chờ duyệt" if self.approval_status == "Chờ duyệt" else "Nháp", update_modified=False)

    @frappe.whitelist()
    def recompute(self):
        self.flags.recompute = True
        self.save()
