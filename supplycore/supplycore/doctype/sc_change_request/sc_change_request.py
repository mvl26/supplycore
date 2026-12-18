import frappe
from frappe import _
from frappe.model.document import Document

DECIDERS = {"SupplyCore Manager", "System Manager"}


class SCChangeRequest(Document):
    def validate(self):
        # UX-V66-01: chỉ Trưởng phòng VT / quản trị ghi quyết định; người đề nghị chỉ xem
        if self.is_new() or frappe.session.user == "Administrator" or DECIDERS & set(frappe.get_roles()):
            return
        before = self.get_doc_before_save()
        if before and any((before.get(f) or "") != (self.get(f) or "") for f in ("status", "decision_note")):
            frappe.throw(_("Chỉ Trưởng phòng VT hoặc quản trị ghi quyết định cho phiếu đề nghị thay đổi"), frappe.PermissionError)

    def on_trash(self):
        if frappe.session.user != "Administrator" and not (DECIDERS & set(frappe.get_roles())):
            frappe.throw(_("Chỉ Trưởng phòng VT hoặc quản trị xóa phiếu đề nghị thay đổi"), frappe.PermissionError)
