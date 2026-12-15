"""SC Item Request."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCItemRequest(Document):
    def validate(self):
        from supplycore.utils.item_request import validate
        validate(self)

    def before_submit(self):
        from supplycore.utils.item_request import before_submit
        before_submit(self)

    def on_submit(self):
        from supplycore.utils.item_request import on_submit
        on_submit(self)

    def on_cancel(self):
        frappe.throw(_("Không hủy phiếu đề nghị đã quyết định; lập phiếu mới"))

    @frappe.whitelist()
    def send(self):
        from supplycore.utils.item_request import send
        return send(self)

    @frappe.whitelist()
    def standardize(self, use_existing=None, note=None):
        from supplycore.utils.item_request import standardize
        return standardize(self, use_existing, note)

    @frappe.whitelist()
    def decide(self, decision=None, note=None):
        from supplycore.utils.item_request import decide
        return decide(self, decision, note)

    @frappe.whitelist()
    def ratify(self):
        from supplycore.utils.item_request import ratify
        return ratify(self)
