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
