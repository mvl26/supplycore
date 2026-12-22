"""SC Payment Request."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCPaymentRequest(Document):
    def validate(self):
        from supplycore.utils.payment_request import validate_request
        validate_request(self)

    def before_approval_start(self):
        from supplycore.utils.payment_request import recheck_open_requests, require_bank
        require_bank(self)  # UX-RT-G3 D9-05
        recheck_open_requests(self)  # UX-R3-G4-03

    def before_approval_step(self, step=None):
        from supplycore.utils.payment_request import recheck_open_requests
        recheck_open_requests(self)  # UX-R3-G4-03: đề nghị trùng không được duyệt

    def before_submit(self):
        from supplycore.utils.payment_request import recheck_open_requests, require_bank
        require_bank(self)
        recheck_open_requests(self)  # UX-R3-G4-03

    def after_approval_set(self):
        from supplycore.utils.payment_request import sync_status
        sync_status(self, persist=True)

    def on_submit(self):
        from supplycore.utils.payment_request import sync_status
        sync_status(self, persist=True)

    def on_cancel(self):
        from supplycore.utils.payment_request import on_cancel
        on_cancel(self)

    @frappe.whitelist()
    def make_payment_entry(self):
        from supplycore.utils.payment_request import make_payment_entry
        names = make_payment_entry(self)
        return {"payment_entry": names[-1], "payment_entries": names}

    @frappe.whitelist()
    def refresh_docs(self):
        from supplycore.utils.payment_request import fill_docs
        fill_docs(self)
        self.save()
