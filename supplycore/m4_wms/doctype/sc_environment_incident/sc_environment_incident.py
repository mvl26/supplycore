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

    def on_trash(self):
        """UX-V59-01: xóa sự cố nháp (vd lần đo nhập nhầm) — gỡ cảnh báo chưa xử lý của sự cố và liên kết từ lần đo."""
        for a in frappe.get_all("SC Alert", filters={"reference_doctype": self.doctype, "reference_name": self.name},
                                fields=["name", "resolved"]):
            if a.resolved:
                frappe.throw(_("Cảnh báo {0} của sự cố đã được xử lý — không xóa sự cố được.").format(a.name),
                             title=_("Không xóa được"))
            frappe.delete_doc("SC Alert", a.name, ignore_permissions=True, force=True)
        frappe.db.sql("""UPDATE `tabSC Environment Reading` SET incident = NULL WHERE incident = %s""", self.name)

    @frappe.whitelist()
    def refresh_affected(self):
        from supplycore.utils.env_monitor import fill_affected
        fill_affected(self)
        self.save()
        return len(self.affected_items)
