"""SC Tender Package."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCTenderPackage(Document):
    def validate(self):
        from supplycore.utils.tender import validate_package
        validate_package(self)

    def on_update(self):
        from supplycore.utils.tender import sync_plan
        sync_plan(self.tender_plan)

    def on_trash(self):
        if self.status != "Dự kiến":
            frappe.throw(_("Chỉ xóa gói ở trạng thái Dự kiến"))
        from supplycore.utils.tender import package_on_trash
        package_on_trash(self)

    def after_delete(self):
        from supplycore.utils.tender import sync_plan
        sync_plan(self.tender_plan)

    @frappe.whitelist()
    def advance(self, status, egp_ref=None):
        from supplycore.utils.tender import advance
        return advance(self, status, egp_ref)

    @frappe.whitelist()
    def cancel_tender(self, reason, lots=None):
        from supplycore.utils.tender import cancel_tender
        return cancel_tender(self, reason, lots)

    @frappe.whitelist()
    def suggest_prices(self):
        from supplycore.utils.tender import suggest_prices
        return suggest_prices(self)
