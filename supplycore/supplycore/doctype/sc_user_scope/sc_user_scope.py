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
