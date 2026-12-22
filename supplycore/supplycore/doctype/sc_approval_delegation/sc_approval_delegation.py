"""SC Approval Delegation — ủy quyền duyệt trong khoảng ngày (F03-E3)."""

import frappe
from frappe.utils import formatdate, get_fullname
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

ADMIN_ROLES = {"System Manager"}  # UX-D16-01: Trưởng phòng VT không ủy quyền thay người khác


class SCApprovalDelegation(Document):
    def validate(self):
        user = frappe.session.user
        if self.delegator != user and user != "Administrator" and not (set(frappe.get_roles(user)) & ADMIN_ROLES):
            frappe.throw(_("Chỉ được ủy quyền của chính mình"), frappe.PermissionError)
        if self.delegate == self.delegator:
            frappe.throw(_("Không ủy quyền cho chính mình"))
        if getdate(self.to_date) < getdate(self.from_date):
            frappe.throw(_("'Đến ngày' phải sau 'Từ ngày'"))
        if (getdate(self.to_date) - getdate(self.from_date)).days > 90:  # UX-D16-01
            frappe.throw(_("Ủy quyền tối đa 90 ngày — lập ủy quyền mới khi cần gia hạn"))
        if self.role and self.role not in frappe.get_roles(self.delegator):
            from supplycore.utils.approval import role_label  # UX-R4-G4-10: họ tên + tên vai tiếng Việt
            frappe.throw(_("{0} không có vai trò {1}").format(
                frappe.db.get_value("User", self.delegator, "full_name") or self.delegator, role_label(self.role)))


    def after_insert(self):
        # UX-D16-01: quản trị lập thay → báo người ủy quyền biết
        if self.delegator != frappe.session.user:
            try:
                frappe.get_doc({"doctype": "Notification Log", "for_user": self.delegator, "type": "Alert",
                                "document_type": self.doctype, "document_name": self.name,
                                "subject": _("{0} đã lập ủy quyền duyệt thay bạn cho {1} ({2} – {3})").format(
                                    # UX-R3-G4-12: họ tên + ngày theo định dạng hệ thống (dd/mm/yyyy)
                                    get_fullname(frappe.session.user), get_fullname(self.delegate),
                                    formatdate(self.from_date), formatdate(self.to_date))}).insert(ignore_permissions=True)
            except Exception:
                frappe.log_error(title="delegation notify")
