"""SC Cabinet Par Level."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCCabinetParLevel(Document):
    def validate(self):
        from supplycore.utils.ward_cabinet import validate_par
        validate_par(self)

    def on_submit(self):
        from supplycore.utils.ward_cabinet import activate_par
        activate_par(self)

    def on_cancel(self):
        from supplycore.utils.ward_cabinet import cancel_par
        cancel_par(self)
