"""SC Chemical Incident."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCChemicalIncident(Document):
    def validate(self):
        from supplycore.utils.chemical import validate_incident
        validate_incident(self)

    def after_insert(self):
        from supplycore.utils.chemical import alert_incident
        alert_incident(self)
