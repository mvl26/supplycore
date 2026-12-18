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

    def on_trash(self):
        """UX-V56-03: xóa sự cố lập nhầm — gỡ luôn cảnh báo chưa xử lý do sự cố này sinh ra (đã xử lý thì chặn)."""
        for a in frappe.get_all("SC Alert", filters={"reference_doctype": self.doctype, "reference_name": self.name},
                                fields=["name", "resolved"]):
            if a.resolved:
                frappe.throw(_("Cảnh báo {0} của sự cố đã được xử lý — không xóa sự cố được.").format(a.name),
                             title=_("Không xóa được"))
            frappe.delete_doc("SC Alert", a.name, ignore_permissions=True, force=True)
