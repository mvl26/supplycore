"""SC User Scope — phạm vi kho, khoa, nhóm hàng của một người dùng (F02)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime

from supplycore.utils import scope as sc_scope


class SCUserScope(Document):
    def before_insert(self):
        # BR05: KS và GĐ mặc định mọi kho, mọi khoa
        if set(frappe.get_roles(self.user)) & sc_scope.ALL_SCOPE_DEFAULT_ROLES:
            if not self.warehouses:
                self.all_warehouses = 1
            if not self.departments:
                self.all_departments = 1

    def validate(self):
        self._guard_editor()  # UX-R3-G2-03 / D5-06
        if self.valid_from and self.valid_to and getdate(self.valid_to) < getdate(self.valid_from):
            frappe.throw(_("Hiệu lực đến phải sau Hiệu lực từ."))
        roles = set(frappe.get_roles(self.user))
        if self.all_warehouses:
            self.warehouses = []
        if self.all_departments:
            self.departments = []
        # ĐK: thủ kho phải có kho (hoặc mọi kho)
        if roles & sc_scope.STOREKEEPER_ROLES and not self.all_warehouses and not self.warehouses:
            frappe.throw(_("Người dùng có vai trò thủ kho: chọn ít nhất một kho hoặc bật Mọi kho."),
                         title=_("Thiếu kho"))
        # ĐK: khoa lâm sàng phải có khoa (hoặc mọi khoa)
        if roles & sc_scope.WARD_ROLES and not self.all_departments and not self.departments:
            frappe.throw(_("Người dùng thuộc khoa lâm sàng: chọn ít nhất một khoa hoặc bật Mọi khoa."),
                         title=_("Thiếu khoa"))
        self._dedupe("warehouses", "warehouse")
        self._dedupe("departments", "department")
        self._dedupe("approval_item_groups", "item_group")

    def _guard_editor(self):
        """UX-R3-G2-03 / D5-06: mọi đường lưu (form, /api/resource, frappe.client.*) áp cùng quy tắc như users.save_scope —
        chỉ quản trị / Trưởng phòng VT; không tự sửa phạm vi của mình; chỉ Quản trị hệ thống sửa phạm vi của
        quản trị / Trưởng phòng VT / Giám đốc / Kế toán trưởng. Script và cài đặt (không có request) không áp."""
        me = frappe.session.user
        if me == "Administrator" or not getattr(frappe.local, "request", None) or self.flags.get("ignore_permissions"):
            return
        mine = set(frappe.get_roles(me))
        if not ({"System Manager", "SupplyCore Manager"} & mine):
            frappe.throw(_("Chỉ Quản trị hệ thống hoặc Trưởng phòng VT được sửa phạm vi dữ liệu"), frappe.PermissionError)
        if self.user == me:
            frappe.throw(_("Không tự gán phạm vi cho chính mình"), frappe.PermissionError)
        if "System Manager" not in mine and (
                self.user == "Administrator"
                or {"System Manager", "SupplyCore Manager", "SupplyCore Executive", "SupplyCore Chief Accountant"}
                & set(frappe.get_roles(self.user))):
            frappe.throw(_("Chỉ Quản trị hệ thống sửa phạm vi dữ liệu của tài khoản quản trị / Trưởng phòng VT / Giám đốc / "
                           "Kế toán trưởng"), frappe.PermissionError)

    def on_update(self):
        res = sc_scope.sync_user_permissions(self)
        self.db_set({"synced_at": now_datetime(), "synced_summary": sc_scope._summary_text(res)},
                    update_modified=False)

    def on_trash(self):
        # Xóa phạm vi → xóa User Permission đã sinh
        for dt in (sc_scope.WAREHOUSE_DT, sc_scope.DEPARTMENT_DT):
            for name in frappe.get_all("User Permission", filters={"user": self.user, "allow": dt}, pluck="name"):
                frappe.delete_doc("User Permission", name, ignore_permissions=True, force=True)
        frappe.clear_cache(user=self.user)

    def _dedupe(self, table, field):
        seen, rows = set(), []
        for r in self.get(table) or []:
            v = r.get(field)
            if v and v not in seen:
                seen.add(v)
                rows.append(r)
        self.set(table, rows)
