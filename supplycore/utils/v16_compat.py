"""Tương thích Frappe v16.

v16: frappe.get_list / reportview đi qua frappe.database.query.Engine. Với truy vấn bảng con có parent_doctype,
Engine chỉ áp permission_query_conditions của doctype CHA (permission_doctype) và bỏ qua hook của chính bảng con.
v15 (frappe.model.db_query) áp hook của bảng con → app dựa vào đó (vd "SC ICS Item" — UX-R6-G2-05 đếm mù).
Bản vá dưới đây cộng thêm hook của bảng con vào điều kiện quyền khi Engine truy vấn bảng con qua bảng cha.
Không làm gì trên v15 (Engine chưa có permission_doctype / get_permission_query_conditions)."""

import frappe

_FLAG = "_supplycore_child_pqc"
# UX-R9-G2-02: bảng con có hook quyền phải áp cả khi bị nối vào truy vấn của bảng cha
CHILD_GUARDED = ("SC ICS Item",)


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
        # UX-R9-G2-02: truy vấn bảng CHA có lấy trường bảng con (reportview fields [`tabSC ICS Item`.actual_qty])
        # → Engine nối bảng con mà không áp hook của bảng con. Cộng hook của bảng con có trong câu truy vấn.
        elif (doctype or perm_dt) == perm_dt and table is getattr(self, "permission_table", None):
            hooks = frappe.get_hooks("permission_query_conditions", {})
            try:
                # get_sql: "tabSC ICS Item" / "`tabSC ICS Item`" (tên có khoảng trắng), có thể kèm bí danh
                queried = [t.replace("`", "").replace('"', "").strip() for t in self.get_queried_tables() if t]
            except Exception:
                queried = set()
            for child_dt in CHILD_GUARDED:
                tn = f"tab{child_dt}"
                if child_dt != self.doctype and any(q == tn or q.startswith(tn + " ") for q in queried):
                    for method in hooks.get(child_dt, []):
                        if c := frappe.call(frappe.get_attr(method), self.user, doctype=child_dt):
                            conditions.append(RawCriterion(f"({c})") if isinstance(c, str) else c)
        return conditions

    setattr(get_permission_query_conditions, _FLAG, True)
    Engine.get_permission_query_conditions = get_permission_query_conditions


def is_v16_or_later():
    try:
        return int(str(frappe.__version__).split(".")[0]) >= 16
    except Exception:
        return False


def count_fields(alias="n", field="*"):
    """UX-R7-G4-01: fields đếm cho frappe.get_list/get_all chạy cả v15 lẫn v16.
    v16 từ chối chuỗi hàm SQL ("count(*) as n") trong fields — phải dùng dict {"COUNT": "*", "as": "n"}."""
    if is_v16_or_later():
        return [{"COUNT": field, "as": alias}]
    return [f"count({field}) as {alias}"]


def count_list(doctype, filters=None, or_filters=None, user=None):
    """UX-R7-G4-01: đếm theo quyền (permission_query_conditions + user permission) như get_list,
    không đụng frappe.form_dict (frappe.client.get_count đọc toàn bộ form_dict → lỗi khi request có tham số khác)."""
    rows = frappe.get_list(doctype, filters=filters or {}, or_filters=or_filters, fields=count_fields("n"),
                           order_by="", user=user, as_list=True)  # một dòng tổng — không cần limit
    return int(rows[0][0] or 0) if rows else 0
