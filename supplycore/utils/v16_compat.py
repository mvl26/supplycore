"""Tương thích Frappe v16.

v16: frappe.get_list / reportview đi qua frappe.database.query.Engine. Với truy vấn bảng con có parent_doctype,
Engine chỉ áp permission_query_conditions của doctype CHA (permission_doctype) và bỏ qua hook của chính bảng con.
v15 (frappe.model.db_query) áp hook của bảng con → app dựa vào đó (vd "SC ICS Item" — UX-R6-G2-05 đếm mù).
Bản vá dưới đây cộng thêm hook của bảng con vào điều kiện quyền khi Engine truy vấn bảng con qua bảng cha.
Không làm gì trên v15 (Engine chưa có permission_doctype / get_permission_query_conditions)."""

import frappe

_FLAG = "_supplycore_child_pqc"


def install(*args, **kwargs):
    try:
        from frappe.database.query import Engine, RawCriterion
    except ImportError:
        return
    orig = getattr(Engine, "get_permission_query_conditions", None)
    if orig is None or getattr(orig, _FLAG, False):
        return

    def get_permission_query_conditions(self, doctype=None, table=None):
        conditions = orig(self, doctype, table)
        perm_dt = getattr(self, "permission_doctype", None)
        if (perm_dt and perm_dt != self.doctype and (doctype or perm_dt) == perm_dt
                and table is getattr(self, "permission_table", None)):
            for method in frappe.get_hooks("permission_query_conditions", {}).get(self.doctype, []):
                if c := frappe.call(frappe.get_attr(method), self.user, doctype=self.doctype):
                    conditions.append(RawCriterion(f"({c})") if isinstance(c, str) else c)
        return conditions

    setattr(get_permission_query_conditions, _FLAG, True)
    Engine.get_permission_query_conditions = get_permission_query_conditions
