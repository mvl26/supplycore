"""SC Environment Incident."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCEnvironmentIncident(Document):
    def validate(self):
        from supplycore.utils.env_monitor import validate_incident
        validate_incident(self)

    def before_submit(self):
        from supplycore.utils.env_monitor import before_submit_incident
        before_submit_incident(self)

    def on_submit(self):
        from supplycore.utils.env_monitor import on_submit_incident
        on_submit_incident(self)

    def on_cancel(self):
        self.db_set("status", "Đã hủy")

    @frappe.whitelist()
    def refresh_affected(self):
        from supplycore.utils.env_monitor import fill_affected
        fill_affected(self)
        self.save()
        return len(self.affected_items)
