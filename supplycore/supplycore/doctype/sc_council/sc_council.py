"""SC Council — Hội đồng kiểm nhập / kiểm kê / hủy (F05)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, today

from supplycore.utils import council as cu

# TT 22/2011/TT-BYT Điều 15 khoản 1 — thành phần hội đồng kiểm nhập (khớp theo từ khóa chức danh)
REQUIRED_RECEIVING_POSITIONS = {
    "Trưởng khoa Dược": ("khoa dược",),
    "Trưởng phòng TCKT": ("tckt", "tài chính", "kế toán"),
    "Thủ kho": ("thủ kho",),
    "Thống kê": ("thống kê",),
    "Cán bộ cung ứng": ("cung ứng", "mua sắm"),
}


class SCCouncil(Document):
    def validate(self):
        if getdate(self.decision_date) > getdate(today()):
            frappe.throw(_("Ngày quyết định không được sau hôm nay"))
        if self.valid_to and getdate(self.valid_to) < getdate(self.valid_from):
            frappe.throw(_("'Hiệu lực đến' phải sau 'Hiệu lực từ'"))
        if self.council_type != "Kiểm kê":
            self.is_year_end = 0
        self._validate_members()
        if self.docstatus == 0:
            self.status = "Nháp"

    def _validate_members(self):
        rows = self.members or []
        if len(rows) < 3:
            frappe.throw(_("Hội đồng cần ít nhất 3 thành viên"))
        users = [r.user for r in rows]
        if len(set(users)) != len(users):
            frappe.throw(_("Một người chỉ xuất hiện một lần trong hội đồng"))
        chairs = [r for r in rows if r.council_role == "Chủ tịch"]
        if len(chairs) != 1:  # F05-BR01
            frappe.throw(_("Hội đồng phải có đúng một Chủ tịch (hiện có {0})").format(len(chairs)))
        if not any(r.council_role == "Thư ký" for r in rows):
            frappe.throw(_("Hội đồng phải có ít nhất một Thư ký"))
        if self.council_type == "Kiểm kê" and self.is_year_end:  # F05-BR03 (TT 22/2011 Điều 16 khoản 2)
            if "SupplyCore Executive" not in frappe.get_roles(chairs[0].user):
                frappe.throw(_("Hội đồng kiểm kê cuối năm: Chủ tịch phải là Giám đốc (vai trò GĐ). {0} không có vai trò này.")
                             .format(chairs[0].full_name or chairs[0].user), title=_("TT 22/2011 Điều 16"))
        if self.council_type == "Kiểm nhập":  # F05-BR02: chỉ cảnh báo
            pos = " | ".join((r.position or "").lower() for r in rows)
            missing = [k for k, keys in REQUIRED_RECEIVING_POSITIONS.items() if not any(x in pos for x in keys)]
            if missing:
                frappe.msgprint(_("Hội đồng kiểm nhập thiếu chức danh theo TT 22/2011 Điều 15: {0}").format(
                    ", ".join(missing)), indicator="orange", alert=True)

    @frappe.whitelist()
    def make_replacement(self):
        return cu.make_replacement(self.name)

    def on_submit(self):
        self.db_set("status", cu.compute_status(self))
        self._replace_previous()
        cu.sync_member_roles([r.user for r in self.members] + self._replaced_users)

    def on_cancel(self):
        self.db_set("status", "Hết hiệu lực")
        cu.sync_member_roles([r.user for r in self.members])

    def _replace_previous(self):
        """Hội đồng cùng loại, cùng phạm vi kho đang hiệu lực → Thay thế."""
        self._replaced_users = []
        mine = sorted(r.warehouse for r in self.warehouses or [])
        for name in frappe.get_all("SC Council", filters={"docstatus": 1, "council_type": self.council_type,
                                                          "status": ["in", ["Nháp", cu.ACTIVE]],
                                                          "name": ["!=", self.name]}, pluck="name"):
            old = frappe.get_doc("SC Council", name)
            if sorted(r.warehouse for r in old.warehouses or []) != mine:
                continue
            if getdate(old.valid_from) > getdate(self.valid_from):
                continue
            old.db_set({"status": "Thay thế", "replaced_by": self.name})
            self._replaced_users += [m.user for m in old.members]
