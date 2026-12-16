"""F05 — Hội đồng (kiểm nhập, kiểm kê, hủy): tra cứu hội đồng hiệu lực, cấp/thu vai trò thành viên."""

import frappe
from frappe import _
from frappe.utils import getdate, today

COUNCIL_ROLE = "SupplyCore Council Member"
ACTIVE = "Hiệu lực"


def _covers(council, warehouse) -> bool:
    whs = {r.warehouse for r in council.get("warehouses") or []}
    return not whs or not warehouse or warehouse in whs


def get_active_councils(council_type, warehouse=None, on_date=None):
    """BR04: hội đồng Hiệu lực tại ngày, đúng loại, phạm vi kho chứa kho của biên bản."""
    d = getdate(on_date or today())
    out = []
    for name in frappe.get_all("SC Council", filters={"docstatus": 1, "council_type": council_type,
                                                      "status": ["in", [ACTIVE, "Hết hiệu lực", "Thay thế"]],
                                                      "valid_from": ["<=", d]},
                               order_by="valid_from desc", pluck="name"):
        c = frappe.get_doc("SC Council", name)
        if c.valid_to and getdate(c.valid_to) < d:
            continue
        # Hội đồng đã bị thay thế vẫn hợp lệ cho ngày trước khi thay thế
        if c.status == "Thay thế" and c.replaced_by:
            nf = frappe.db.get_value("SC Council", c.replaced_by, "valid_from")
            if nf and getdate(nf) <= d:
                continue
        if _covers(c, warehouse):
            out.append(c)
    return out


def assert_council_valid(council, council_type, warehouse=None, on_date=None):
    if not council:
        frappe.throw(_("Chưa chọn hội đồng {0}").format(council_type))
    if council not in [c.name for c in get_active_councils(council_type, warehouse, on_date)]:
        frappe.throw(_("Hội đồng {0} không hiệu lực vào ngày {1} cho loại {2}{3}.").format(
            council, frappe.format(getdate(on_date or today()), {"fieldtype": "Date"}), council_type,
            _(" tại kho {0}").format(warehouse) if warehouse else ""), title=_("Hội đồng không hợp lệ"))


@frappe.whitelist()
def suggest(council_type, warehouse=None, on_date=None):
    """AC01: gợi ý hội đồng + danh sách ký cho biên bản."""
    cs = get_active_councils(council_type, warehouse, on_date)
    if not cs:
        return None
    c = cs[0]
    return {"name": c.name, "council_name": c.council_name, "decision_no": c.decision_no,
            "members": [{"user": m.user, "full_name": m.full_name, "position": m.position,
                         "council_role": m.council_role, "required_signature": m.required_signature}
                        for m in c.members]}


def ensure_role():
    if not frappe.db.exists("Role", COUNCIL_ROLE):
        frappe.get_doc({"doctype": "Role", "role_name": COUNCIL_ROLE, "desk_access": 1}).insert(ignore_permissions=True)


def sync_member_roles(users=None):
    """Cấp vai trò cho thành viên hội đồng hiệu lực, thu hồi khi không còn trong hội đồng nào."""
    ensure_role()
    active = set(frappe.db.sql_list("""select distinct m.user from `tabSC Council Member` m
        join `tabSC Council` c on c.name = m.parent where c.docstatus = 1 and c.status = %s""", ACTIVE))
    holders = set(frappe.get_all("Has Role", filters={"role": COUNCIL_ROLE, "parenttype": "User"}, pluck="parent"))
    scope = set(users) if users else (active | holders)
    for u in scope:
        if u in ("Administrator", "Guest") or not frappe.db.exists("User", u):
            continue
        user = frappe.get_doc("User", u)
        # Gán vai trò là việc hệ thống: người duyệt hội đồng (GĐ) không có quyền sửa User (UX-B03)
        user.flags.ignore_permissions = True
        if u in active and u not in holders:
            user.add_roles(COUNCIL_ROLE)
        elif u not in active and u in holders:
            user.remove_roles(COUNCIL_ROLE)


def daily_update_status():
    """Hết valid_to → Hết hiệu lực; chưa tới valid_from → giữ Nháp; đồng bộ vai trò."""
    for c in frappe.get_all("SC Council", filters={"docstatus": 1, "status": ["in", ["Nháp", ACTIVE]]},
                            fields=["name", "status", "valid_from", "valid_to"]):
        st = compute_status(c)
        if st != c.status:
            frappe.db.set_value("SC Council", c.name, "status", st)
    sync_member_roles()


def compute_status(c):
    d = getdate(today())
    if c.get("status") == "Thay thế":
        return "Thay thế"
    if c.valid_to and getdate(c.valid_to) < d:
        return "Hết hiệu lực"
    if getdate(c.valid_from) > d:
        return "Nháp"
    return ACTIVE
