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
        self._check_delegate()

    def _check_delegate(self):
        """HDND-A-03: người nhận ủy quyền phải duyệt được trong phạm vi ủy quyền — cùng vai, hoặc ít nhất xem được
        loại chứng từ mà quy tắc duyệt giao cho vai được ủy quyền (người không có quyền xem thì duyệt sẽ lỗi quyền)."""
        if not self.delegate or not self.delegator:
            return
        from supplycore.utils.approval import role_label, REGISTRY
        if not frappe.db.get_value("User", self.delegate, "enabled"):
            frappe.throw(_("Tài khoản {0} đã bị vô hiệu hóa — không nhận ủy quyền được").format(get_fullname(self.delegate)),
                         title=_("Người nhận ủy quyền không hợp lệ"))
        steps = frappe.db.sql("""SELECT DISTINCT r.document_type, s.role FROM `tabSC Approval Rule` r
            JOIN `tabSC Approval Step` s ON s.parent = r.name AND s.parenttype = 'SC Approval Rule'
            WHERE r.enabled = 1""", as_dict=True)
        approver_roles = {x.role for x in steps}
        scope = {self.role} if self.role else (set(frappe.get_roles(self.delegator)) & approver_roles)
        if not scope:
            return
        mine = set(frappe.get_roles(self.delegate))
        if scope <= mine:
            return  # cùng vai
        doctypes = sorted({x.document_type for x in steps if x.role in scope})
        if not doctypes:
            return
        label = lambda dt: (REGISTRY.get(dt) or {}).get("label") or _(dt)
        cannot = [dt for dt in doctypes if not frappe.has_permission(dt, "read", user=self.delegate)]
        if len(cannot) == len(doctypes):
            frappe.throw(_("{0} không có vai trò duyệt phù hợp ({1}) và không được xem loại chứng từ nào cần duyệt "
                           "theo vai này ({2}). Chọn người có vai trò duyệt tương ứng (vd Trưởng phòng VT, Phó Giám đốc).").format(
                get_fullname(self.delegate), ", ".join(role_label(r) for r in sorted(scope)),
                ", ".join(label(dt) for dt in doctypes[:8]) + ("…" if len(doctypes) > 8 else "")),
                title=_("Người nhận ủy quyền không có vai trò duyệt"))
        if cannot:
            frappe.msgprint(_("{0} không được xem: {1} — các chứng từ này người nhận ủy quyền không duyệt thay được.").format(
                get_fullname(self.delegate), ", ".join(label(dt) for dt in cannot)), indicator="orange", alert=True)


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
