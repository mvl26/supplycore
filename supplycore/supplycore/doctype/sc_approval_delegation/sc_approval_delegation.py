"""SC Approval Delegation — ủy quyền duyệt trong khoảng ngày (F03-E3)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

ADMIN_ROLES = {"System Manager", "SupplyCore Manager"}


class SCApprovalDelegation(Document):
    def validate(self):
        user = frappe.session.user
        if self.delegator != user and user != "Administrator" and not (set(frappe.get_roles(user)) & ADMIN_ROLES):
            frappe.throw(_("Chỉ được ủy quyền của chính mình"), frappe.PermissionError)
        if self.delegate == self.delegator:
            frappe.throw(_("Không ủy quyền cho chính mình"))
        if getdate(self.to_date) < getdate(self.from_date):
            frappe.throw(_("'Đến ngày' phải sau 'Từ ngày'"))
        if self.role and self.role not in frappe.get_roles(self.delegator):
            frappe.throw(_("{0} không có vai trò {1}").format(self.delegator, self.role))
