"""Nhãn tiếng Việt dùng trong câu báo."""


def wh_label(name):
    """UX-RT-G3-06: "Kho Kho Trung chuyển" → tên kho đã bắt đầu bằng "Kho" thì không thêm chữ "Kho"."""
    n = (name or "").strip()
    return n if n.lower().startswith("kho") else f"Kho {n}"
