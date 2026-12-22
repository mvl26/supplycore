"""UX-RT-G4-01: MariaDB chạy REPEATABLE-READ — đọc thường sau khi chờ khóa vẫn thấy ảnh chụp cũ (snapshot lấy từ lần
đọc đầu của request). Các kiểm tra chống trùng / chống âm phải đọc bằng *locking read* (… FOR UPDATE), loại đọc luôn
thấy bản ghi mới nhất đã commit."""

import frappe


def locked_values(doctype, name, fields):
    """Khóa dòng `name` và trả về giá trị mới nhất của các trường (dict)."""
    cols = ", ".join(f"`{f}`" for f in fields)
    rows = frappe.db.sql(f"SELECT {cols} FROM `tab{doctype}` WHERE name = %s FOR UPDATE", (name,), as_dict=True)
    return rows[0] if rows else frappe._dict()


def locked_first(sql, params=()):
    """Chạy SELECT … (không có FOR UPDATE) dưới dạng locking read; trả giá trị cột đầu của dòng đầu hoặc None."""
    rows = frappe.db.sql(sql.rstrip().rstrip(";") + " FOR UPDATE", params)
    return rows[0][0] if rows else None
