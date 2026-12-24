"""HDND-D-15 (UX-R11-G4-HDND-D-15): chọn người nhận việc (ToDo) tự giao theo vai.

Nguyên tắc chung (như ktt_recipients của ghi sổ lùi ngày, UX-R11-G3): trong những người cùng vai nhận việc, nếu có người được
CẤU HÌNH phạm vi (SC User Scope còn hiệu lực) thì chỉ giao cho họ — tài khoản mang vai nhưng chưa được cấu hình (vd tài khoản
dùng chung, tài khoản chưa phân công) không nhận việc; không ai được cấu hình thì giao như cũ.
"""

import frappe


def configured_only(users):
    """users → những người có phạm vi còn hiệu lực; không ai có thì trả nguyên danh sách (giữ thứ tự, bỏ trùng / rỗng)."""
    from supplycore.utils.backdate_post import ktt_recipients
    return ktt_recipients(list(dict.fromkeys(u for u in (users or []) if u)))


def role_holders(roles):
    """Người dùng đang hoạt động có một trong các vai (không gồm Administrator / Guest)."""
    roles = [roles] if isinstance(roles, str) else list(roles or [])
    if not roles:
        return []
    users = frappe.get_all("Has Role", filters={"role": ["in", roles], "parenttype": "User"}, pluck="parent", distinct=True,
                           order_by="parent asc")
    return [u for u in dict.fromkeys(users) if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")]


def role_recipients(roles, exclude=None, limit=None):
    """Người nhận việc theo vai: người giữ vai đang hoạt động, bỏ exclude → chỉ người được cấu hình phạm vi (nếu có) → cắt limit."""
    exclude = {exclude} if isinstance(exclude, str) else set(exclude or [])
    users = configured_only([u for u in role_holders(roles) if u not in exclude])
    return users[:limit] if limit else users
