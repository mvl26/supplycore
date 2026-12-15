"""SC Award Decision."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCAwardDecision(Document):
    def validate(self):
        from supplycore.utils.award import validate
        validate(self)

    def before_submit(self):
        from supplycore.utils.award import before_submit
        before_submit(self)

    def on_submit(self):
        from supplycore.utils.award import on_submit
        on_submit(self)

    def before_cancel(self):
        from supplycore.utils.award import before_cancel
        before_cancel(self)

    def on_cancel(self):
        from supplycore.utils.award import on_cancel
        on_cancel(self)

    @frappe.whitelist()
    def make_contracts(self):
        from supplycore.utils.award import make_contracts
        return make_contracts(self)

    @frappe.whitelist()
    def make_item_requests(self):
        from supplycore.utils.award import make_item_requests
        return make_item_requests(self)

    @frappe.whitelist()
    def retender(self):
        from supplycore.utils.award import retender
        return retender(self)
