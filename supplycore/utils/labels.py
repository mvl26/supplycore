"""Nhãn tiếng Việt dùng trong câu báo."""


def wh_label(name):
    """UX-RT-G3-06: "Kho Kho Trung chuyển" → tên kho đã bắt đầu bằng "Kho" thì không thêm chữ "Kho"."""
    n = (name or "").strip()
    return n if n.lower().startswith("kho") else f"Kho {n}"


def qty_label(v):
    """UX-R3-G2-13: số lượng kiểu Việt — bỏ ",0" thừa, ngăn nghìn bằng ".", thập phân bằng "," (100.0 → 100; 1234.5 → 1.234,5)."""
    from frappe.utils import flt
    v = flt(v)
    txt = f"{v:,.3f}".rstrip("0").rstrip(".")
    return txt.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def people_label(users):
    """UX-R9-G2-08 (R8-G2-07): danh sách người nhận dễ phân biệt — "Họ tên (email)" khi họ tên trùng nhau trong danh sách
    hoặc họ tên chỉ là email; còn lại chỉ họ tên."""
    from frappe.utils import get_fullname
    users = [u for u in (users or []) if u]
    names = {u: (get_fullname(u) or u) for u in users}
    counts = {}
    for n in names.values():
        counts[n] = counts.get(n, 0) + 1
    out = []
    for u in users:
        n = names[u]
        out.append(n if counts[n] == 1 and n != u else ("{0} ({1})".format(n, u) if n != u else u))
    return ", ".join(out)


def doctype_label(dt):
    """UX-R13-G4-06: nhãn tiếng Việt của loại chứng từ (SC Purchase Order → Đơn mua hàng) — không phụ thuộc ngôn ngữ của
    phiên (yêu cầu HTTP có thể mang Accept-Language en)."""
    from frappe import _
    if not dt:
        return dt
    t = _(dt)
    if t != dt:
        return t
    try:
        from frappe.translate import get_all_translations
        return get_all_translations("vi").get(dt) or dt
    except Exception:
        return dt
