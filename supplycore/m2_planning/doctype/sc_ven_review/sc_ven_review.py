"""SC VEN Review."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCVENReview(Document):
    def validate(self):
        from supplycore.utils.ven import validate_review
        validate_review(self)

    def on_submit(self):
        from supplycore.utils.ven import apply_review
        apply_review(self)

    def on_cancel(self):
        self.db_set("status", "Đã hủy")

    def after_approval_set(self):
        if self.docstatus == 0:
            self.db_set("status", "Chờ duyệt" if self.approval_status == "Chờ duyệt" else "Nháp", update_modified=False)

    @frappe.whitelist()
    def load_items(self):
        from supplycore.utils.ven import load_items
        n = load_items(self)
        self.save()
        return n
