"""SC Monitoring Point."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCMonitoringPoint(Document):
    def validate(self):
        from supplycore.utils.env_monitor import validate_point
        validate_point(self)
