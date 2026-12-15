"""SC Storage Condition."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCStorageCondition(Document):
    def validate(self):
        if self.temp_min is not None and self.temp_max is not None and self.temp_max < self.temp_min:
            frappe.throw(_("Nhiệt độ tối đa phải ≥ tối thiểu"))

    def on_update(self):
        from supplycore.utils.item_master import sync_bins_from_condition
        sync_bins_from_condition(self.name)
