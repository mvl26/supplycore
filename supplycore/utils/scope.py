"""F02 — Phạm vi người dùng theo kho, khoa, nhóm hàng.

Nguồn sự thật cho việc LỌC là User Permission chuẩn của Frappe (SC Warehouse, SC Department),
sinh từ SC User Scope. Module này:
- đồng bộ SC User Scope → User Permission (BR02: kho thuộc khoa tự vào phạm vi);
- trả danh sách kho/khoa được phép cho các API viết SQL thô (BR03);
- điều kiện OR cho chứng từ hai phía (BR04): thấy nếu kho xuất HOẶC kho nhận/khoa thuộc phạm vi;
- chặn người lập tự duyệt (BR01);
- E1: thủ kho chưa được phân kho → danh sách trống.
"""

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime, today

SCOPE_DT = "SC User Scope"
WAREHOUSE_DT = "SC Warehouse"
DEPARTMENT_DT = "SC Department"

# Vai trò không bị giới hạn phạm vi
UNRESTRICTED_ROLES = {"System Manager", "Administrator"}
# BR05: KS và GĐ mặc định mọi kho, mọi khoa
ALL_SCOPE_DEFAULT_ROLES = {"SupplyCore Auditor", "SupplyCore Executive"}
# Vai trò bắt buộc có kho (ĐK) — thiếu thì E1
STOREKEEPER_ROLES = {"SupplyCore Storekeeper", "Warehouse Officer"}
# Vai trò bắt buộc có khoa (ĐK)
WARD_ROLES = {"SupplyCore Ward Staff", "Department Requester"}

# BR04: chứng từ nhiều phía — field kho / khoa tham gia điều kiện OR
MULTI_SIDE_DOCTYPES = {
    "SC Stock Entry": {"warehouse": ["from_warehouse", "to_warehouse"], "department": []},
    "SC Transfer Request": {"warehouse": ["from_warehouse", "to_warehouse"], "department": ["requested_for_department"]},
    "SC Dispensing Request": {"warehouse": ["from_warehouse"], "department": ["department"]},
    "SC Material Request": {"warehouse": ["warehouse"], "department": ["department"]},
    "SC Department Forecast": {"warehouse": [], "department": ["department"]},  # F18-BR03
    "SC Cabinet Replenishment": {"warehouse": ["cabinet", "supplying_store"], "department": ["department"]},  # F29
    # UX-P01: phiếu xác nhận nhận hàng — bên giao và bên nhận đều thấy
    "SC Transfer Receipt": {"warehouse": ["from_warehouse", "to_warehouse"], "department": []},
}
# Trường kho/khoa của các chứng từ trên đặt ignore_user_permissions = 1 (kể cả kho Đang chuyển): User Permission
# của Frappe AND từng trường, nên chỉ một trường ngoài phạm vi (vd sc_in_transit_wh) là chặn cả phiếu — UX-P01.


# ---------------------------------------------------------------------------
# Đọc phạm vi
# ---------------------------------------------------------------------------
def _roles(user):
    return set(frappe.get_roles(user))


def is_unrestricted(user=None) -> bool:
    user = user or frappe.session.user
    return user == "Administrator" or bool(_roles(user) & UNRESTRICTED_ROLES)


def scope_is_active(scope) -> bool:
    d = getdate(today())
    if scope.get("valid_from") and getdate(scope.valid_from) > d:
        return False
    if scope.get("valid_to") and getdate(scope.valid_to) < d:
        return False
    return True


def _get_scope(user):
    if not frappe.db.exists(SCOPE_DT, user):
        return None
    return frappe.get_cached_doc(SCOPE_DT, user)


def _permitted(user, doctype):
    """Danh sách giá trị User Permission (áp mọi doctype) của user cho doctype; None nếu không giới hạn."""
    from frappe.permissions import get_user_permissions

    perms = get_user_permissions(user).get(doctype) or []
    vals = [p.get("doc") for p in perms if not p.get("applicable_for")]
    return vals or None


def scope_missing(user=None) -> bool:
    """E1: thủ kho chưa được phân kho (không có SC User Scope hiệu lực, hoặc không có kho nào)."""
    user = user or frappe.session.user
    if is_unrestricted(user):
        return False
    roles = _roles(user)
    if not roles & STOREKEEPER_ROLES:
        return False
    scope = _get_scope(user)
    if not scope or not scope_is_active(scope):
        return True
    if scope.all_warehouses:
        return False
    return not _permitted(user, WAREHOUSE_DT)


def allowed_warehouses(user=None):
    """None = không giới hạn; [] = không được kho nào (E1, phạm vi hết hạn); list = các kho được phép."""
    user = user or frappe.session.user
    if is_unrestricted(user):
        return None
    if scope_missing(user):
        return []
    scope = _get_scope(user)
    if scope and not scope_is_active(scope):
        return []
    return _permitted(user, WAREHOUSE_DT)


def allowed_departments(user=None):
    user = user or frappe.session.user
    if is_unrestricted(user):
        return None
    scope = _get_scope(user)
    if scope and not scope_is_active(scope):
        return []
    return _permitted(user, DEPARTMENT_DT)


def allowed_item_groups(user=None):
    """Nhóm hàng được DUYỆT (F03). None = mọi nhóm. Không dùng để lọc danh sách."""
    user = user or frappe.session.user
    if is_unrestricted(user):
        return None
    scope = _get_scope(user)
    if not scope or not scope_is_active(scope):
        return None
    groups = [r.item_group for r in scope.approval_item_groups or []]
    return groups or None


def warehouse_condition(column: str, user=None) -> str:
    """Điều kiện SQL ' AND <column> IN (...)' cho API SQL thô (BR03). '' nếu không giới hạn."""
    whs = allowed_warehouses(user)
    if whs is None:
        return ""
    if not whs:
        return " AND 1=0"
    return f" AND {column} IN ({', '.join(frappe.db.escape(w) for w in whs)})"


def user_scope_summary(user=None) -> dict:
    """Cho SPA (access.menu): phạm vi hiện tại + cờ E1."""
    user = user or frappe.session.user
    whs = allowed_warehouses(user)
    depts = allowed_departments(user)
    return {
        "warehouses": whs,          # None = mọi kho
        "departments": depts,       # None = mọi khoa
        "missing_warehouse": int(scope_missing(user)),
    }


def has_warehouse_link(doctype: str) -> bool:
    meta = frappe.get_meta(doctype)
    return any(df.options == WAREHOUSE_DT for df in meta.get_link_fields()) or doctype == WAREHOUSE_DT


# ---------------------------------------------------------------------------
# BR04: chứng từ nhiều phía (permission hooks)
# ---------------------------------------------------------------------------
def _multi_side_clauses(doctype, user, table_prefix=True):
    cfg = MULTI_SIDE_DOCTYPES[doctype]
    whs = allowed_warehouses(user)
    depts = allowed_departments(user)
    col = (lambda f: f"`tab{doctype}`.`{f}`") if table_prefix else (lambda f: f)
    clauses, restricted = [], False
    for dim_vals, fields in ((whs, cfg["warehouse"]), (depts, cfg["department"])):
        if dim_vals is None or not fields:
            continue
        restricted = True
        if dim_vals:
            vals = ", ".join(frappe.db.escape(v) for v in dim_vals)
            clauses += [f"{col(f)} IN ({vals})" for f in fields]
    return restricted, clauses


def multi_side_query(user=None, doctype=None):
    """permission_query_conditions: (kho xuất ∈ phạm vi) OR (kho nhận ∈ phạm vi) OR (khoa ∈ phạm vi)."""
    user = user or frappe.session.user
    if not doctype or doctype not in MULTI_SIDE_DOCTYPES or is_unrestricted(user):
        return ""
    restricted, clauses = _multi_side_clauses(doctype, user)
    if not restricted:
        return ""
    if not clauses:
        return "1=0"
    return "(" + " OR ".join(clauses) + ")"


# Frappe v16: hook has_permission phải trả True để cho phép — None bị coi là TỪ CHỐI (v15 coi None là "không ý kiến").
# Trả True chạy đúng trên cả v15 lẫn v16 (mỗi doctype chỉ có một hook của app).
def multi_side_has_permission(doc, ptype=None, user=None, debug=False):
    """has_permission: False nếu chứng từ không chạm kho/khoa nào trong phạm vi."""
    user = user or frappe.session.user
    if doc.doctype not in MULTI_SIDE_DOCTYPES or is_unrestricted(user):
        return True
    cfg = MULTI_SIDE_DOCTYPES[doc.doctype]
    whs, depts = allowed_warehouses(user), allowed_departments(user)
    restricted = False
    for dim_vals, fields in ((whs, cfg["warehouse"]), (depts, cfg["department"])):
        if dim_vals is None or not fields:
            continue
        restricted = True
        if any(doc.get(f) and doc.get(f) in dim_vals for f in fields):
            return True
    if not restricted or doc.is_new():
        return True
    return False


def assert_warehouse_scope(warehouse, action: str, user=None):
    """BR04: chỉ thao tác bước thuộc kho của mình (xuất: kho xuất; xác nhận nhận: kho nhận)."""
    user = user or frappe.session.user
    whs = allowed_warehouses(user)
    if whs is None or not warehouse:
        return
    if warehouse not in whs:
        frappe.throw(
            _("Anh/chị không phụ trách {0} nên không được {1}.").format(warehouse, action),
            frappe.PermissionError, title=_("Ngoài phạm vi kho"),
        )


# ---------------------------------------------------------------------------
# BR01: người lập không tự duyệt
# ---------------------------------------------------------------------------
def self_approval_allowed(doctype: str) -> bool:
    try:
        rows = frappe.get_cached_doc("SupplyCore Settings").get("self_approval_doctypes") or []
    except Exception:
        return False
    return any(r.document_type == doctype for r in rows)


def assert_not_self_approval(doc, user=None):
    """Từ chối khi người duyệt là người lập chứng từ (F02-BR01).

    Ngoại lệ duy nhất: doctype được QT cho phép trong Cấu hình hệ thống (BA không miễn Administrator).
    """
    user = user or frappe.session.user
    if user != doc.owner:
        return
    if self_approval_allowed(doc.doctype):
        return
    frappe.throw(_("Người lập không được tự duyệt chứng từ của mình ({0} {1}).").format(_dt_label(doc.doctype), doc.name),  # UX-R2-G3-07
                 frappe.PermissionError, title=_("Người lập không được tự duyệt"))


# ---------------------------------------------------------------------------
# Đồng bộ SC User Scope → User Permission
# ---------------------------------------------------------------------------
def desired_permissions(scope) -> dict:
    """{doctype: set(values)} User Permission cần có cho scope (rỗng nếu scope hết hiệu lực)."""
    out = {WAREHOUSE_DT: set(), DEPARTMENT_DT: set()}
    if not scope_is_active(scope):
        return out
    depts = set() if scope.all_departments else {r.department for r in scope.departments or [] if r.department}
    out[DEPARTMENT_DT] = depts
    if not scope.all_warehouses:
        whs = {r.warehouse for r in scope.warehouses or [] if r.warehouse}
        if depts:  # BR02: kho thuộc khoa tự vào phạm vi
            whs |= set(frappe.get_all(WAREHOUSE_DT, filters={"department": ["in", list(depts)]}, pluck="name"))
        out[WAREHOUSE_DT] = whs
    return out


def sync_user_permissions(scope) -> dict:
    """Tạo/xóa User Permission (apply_to_all_doctypes=1) cho SC Warehouse, SC Department theo scope."""
    want = desired_permissions(scope)
    added = removed = 0
    for dt, values in want.items():
        existing = frappe.get_all("User Permission", filters={"user": scope.user, "allow": dt},
                                  fields=["name", "for_value", "apply_to_all_doctypes"])
        have = {}
        for up in existing:
            if up.for_value in values and up.apply_to_all_doctypes and up.for_value not in have:
                have[up.for_value] = up.name
            else:
                frappe.delete_doc("User Permission", up.name, ignore_permissions=True, force=True)
                removed += 1
        for v in sorted(values - set(have)):
            frappe.get_doc({
                "doctype": "User Permission", "user": scope.user, "allow": dt, "for_value": v,
                "apply_to_all_doctypes": 1,
            }).insert(ignore_permissions=True)
            added += 1
    frappe.clear_cache(user=scope.user)
    return {"added": added, "removed": removed,
            "warehouses": len(want[WAREHOUSE_DT]), "departments": len(want[DEPARTMENT_DT])}


def daily_sync_scopes():
    """E2: scope có ngày hiệu lực → đồng bộ lại mỗi ngày (hết hạn thì xóa User Permission đã sinh)."""
    names = frappe.get_all(SCOPE_DT, filters=[["valid_from", "is", "set"]], pluck="name")
    names += frappe.get_all(SCOPE_DT, filters=[["valid_to", "is", "set"]], pluck="name")
    for name in set(names):
        scope = frappe.get_doc(SCOPE_DT, name)
        res = sync_user_permissions(scope)
        frappe.db.set_value(SCOPE_DT, name, {"synced_at": now_datetime(),
                                             "synced_summary": _summary_text(res)}, update_modified=False)
    # Không commit ở đây: job nền của Frappe tự commit khi chạy xong.


def on_warehouse_update(doc, method=None):
    """BR02: đổi khoa của kho → đồng bộ lại scope của user có khoa cũ/mới."""
    before = doc.get_doc_before_save()
    old = before.department if before else None
    if old == doc.department:
        return
    depts = [d for d in (old, doc.department) if d]
    users = frappe.get_all("SC User Scope Department", filters={"department": ["in", depts], "parenttype": SCOPE_DT},
                           pluck="parent")
    for name in set(users):
        sync_user_permissions(frappe.get_doc(SCOPE_DT, name))


def _summary_text(res):
    return _("{0} kho, {1} khoa; thêm {2}, bỏ {3} quyền xem").format(
        res["warehouses"] or _("mọi"), res["departments"] or _("mọi"), res["added"], res["removed"])


# ---------------------------------------------------------------------------
# SC User Scope: mỗi người xem được phạm vi của mình
# ---------------------------------------------------------------------------
def scope_query(user=None, doctype=None):
    user = user or frappe.session.user
    if is_unrestricted(user) or "SupplyCore Manager" in _roles(user):
        return ""
    return f"`tab{SCOPE_DT}`.`user` = {frappe.db.escape(user)}"


def scope_has_permission(doc, ptype=None, user=None, debug=False):
    user = user or frappe.session.user
    if is_unrestricted(user) or "SupplyCore Manager" in _roles(user):
        return True
    if ptype in (None, "read", "print", "email", "report", "export") and doc.get("user") == user:
        return True
    return False


# UX-D6-01: phạm vi hết hạn → User Permission bị gỡ, Frappe sẽ cho xem mọi thứ. Chứng từ có kho (không thuộc nhóm
# nhiều phía) thì chặn hẳn tới khi phạm vi được gia hạn.
EXPIRED_SCOPE_DOCTYPES = ("SC Purchase Order", "SC Purchase Receipt", "SC Stock Ledger Entry", "SC Stock Reconciliation",
                          "Bin Location", "SC Disposal Request", "SC Inventory Count Sheet", "SC Batch Status Change",
                          "SC Consumption Record", "Procurement Plan", "SC Investigation Report",
                          # UX-RT-G3-05: hết hạn thì User Permission bị gỡ → các loại này lộ NHIỀU hơn lúc còn hạn
                          "SC Patient Dispensing", "SC Warehouse", "SC Environment Reading", "SC Monitoring Point",
                          "SC Environment Incident", "SC Chemical Incident", "SC Cabinet Par Level", "SC Batch")


def _scope_expired(user):
    if is_unrestricted(user):
        return False
    scope = _get_scope(user)
    return bool(scope) and not scope_is_active(scope)


def expired_scope_query(user=None, doctype=None):
    return "1=0" if _scope_expired(user or frappe.session.user) else ""


def expired_scope_has_permission(doc, ptype=None, user=None, debug=False):
    return False if _scope_expired(user or frappe.session.user) and not doc.is_new() else True


def block_expired_scope_create(doc, method=None):
    """UX-RT-G3-04 (D6-01): người có phạm vi đã hết hạn không lập chứng từ mới qua giao diện / API (vd Phiếu nhập)."""
    if not doc.is_new() or doc.flags.ignore_permissions or not getattr(frappe.local, "request", None):
        return
    user = frappe.session.user
    if not _scope_expired(user):
        return
    scope = _get_scope(user)
    frappe.throw(_("Phạm vi kho / khoa của anh/chị đã hết hiệu lực{0} — không lập được {1}. Liên hệ Trưởng phòng VT gia hạn phạm vi.").format(
        (_(" (đến {0})").format(getdate(scope.valid_to).strftime("%d/%m/%Y")) if scope and scope.get("valid_to") else ""),
        _dt_label(doc.doctype)), frappe.PermissionError, title=_("Phạm vi hết hạn"))  # UX-R2-G3-07


def validate_multi_side_scope(doc, method=None):
    """UX-D6-05: lập / sửa chứng từ nhiều phía qua giao diện / API phải chạm ít nhất một kho hoặc khoa trong phạm vi
    (Frappe bỏ qua User Permission với chứng từ mới vì các trường kho đặt ignore_user_permissions)."""
    if doc.doctype not in MULTI_SIDE_DOCTYPES or doc.docstatus != 0 or doc.flags.ignore_permissions:
        return
    if not getattr(frappe.local, "request", None):
        return  # luồng hệ thống (job, script, test) tự sinh chứng từ
    user = frappe.session.user
    if is_unrestricted(user):
        return
    cfg = MULTI_SIDE_DOCTYPES[doc.doctype]
    fields = cfg["warehouse"] + cfg["department"]
    if not doc.is_new():
        before = doc.get_doc_before_save()
        if before and all((before.get(f) or "") == (doc.get(f) or "") for f in fields):
            return
    whs, depts = allowed_warehouses(user), allowed_departments(user)
    restricted, touched = False, []
    for dim_vals, flds in ((whs, cfg["warehouse"]), (depts, cfg["department"])):
        if dim_vals is None or not flds:
            continue
        restricted = True
        if any(doc.get(f) and doc.get(f) in dim_vals for f in flds):
            return
        touched += [doc.get(f) for f in flds if doc.get(f)]
    if restricted and touched:
        frappe.throw(_("Anh/chị không phụ trách kho / khoa {0} — không lập được chứng từ này.").format(", ".join(touched)),
                     frappe.PermissionError, title=_("Ngoài phạm vi"))


# UX-D6-10: đơn mua — đầu đơn không có kho thì xét kho các dòng; phạm vi hết hạn → không thấy gì
def _po_wh_clause(whs):
    vals = ", ".join(frappe.db.escape(w) for w in whs)
    return (f"(`tabSC Purchase Order`.`to_warehouse` IN ({vals}) OR EXISTS (SELECT 1 FROM `tabSC Purchase Order Item` poi "
            f"WHERE poi.parent = `tabSC Purchase Order`.`name` AND poi.warehouse IN ({vals})))")


def po_query(user=None, doctype=None):
    user = user or frappe.session.user
    if _scope_expired(user):
        return "1=0"
    if is_unrestricted(user):
        return ""
    whs = allowed_warehouses(user)
    if whs is None:
        return ""
    own = f"`tabSC Purchase Order`.`owner` = {frappe.db.escape(user)}"
    return f"({_po_wh_clause(whs)} OR {own})" if whs else f"({own})"


def po_has_permission(doc, ptype=None, user=None, debug=False):
    user = user or frappe.session.user
    if doc.is_new():
        return True
    if _scope_expired(user):
        return False
    if is_unrestricted(user):
        return True
    whs = allowed_warehouses(user)
    if whs is None:
        return True
    if doc.get("owner") == user or doc.get("to_warehouse") in whs or any(r.get("warehouse") in whs for r in doc.get("items") or []):
        return True
    return False


def _dt_label(doctype):
    """UX-R2-G3-07: tên loại chứng từ tiếng Việt cho câu báo."""
    from supplycore.api.frontend import _dt_vi
    v = _dt_vi(doctype)
    return v if v != doctype else _(doctype)
