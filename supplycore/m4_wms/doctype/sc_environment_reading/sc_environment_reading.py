"""SC Environment Reading."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCEnvironmentReading(Document):
    def validate(self):
        from supplycore.utils.env_monitor import validate_reading
        validate_reading(self)

    def after_insert(self):
        from supplycore.utils.env_monitor import after_reading
        after_reading(self)

    def on_trash(self):
        from supplycore.utils.env_monitor import guard_delete
        guard_delete(self)
