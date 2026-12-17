"""UX-V36-01 / V47-01: không cho hủy chứng từ kho khi phần hàng nó đã nhập vào một kho / lô đã bị dùng đi (chuyển,
xuất, cấp phát…) — đảo sổ sẽ làm tồn âm. Kiểm theo đúng (vật tư, kho, lô)."""

import frappe
from frappe import _
from frappe.utils import flt


def _n(v):
    v = flt(v)
    return f"{v:,.3f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")


def assert_reversible(voucher_type, voucher_no, label=None):
    short = []
    for s in frappe.db.sql("""SELECT item, warehouse, batch, SUM(qty_change) q FROM `tabSC Stock Ledger Entry`
            WHERE voucher_type = %s AND voucher_no = %s AND is_cancelled = 0
            GROUP BY item, warehouse, batch HAVING q > 0""", (voucher_type, voucher_no), as_dict=True):
        bal = flt(frappe.db.sql("""SELECT COALESCE(SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry`
            WHERE item = %s AND warehouse = %s AND COALESCE(batch, '') = COALESCE(%s, '') AND is_cancelled = 0""",
                                (s.item, s.warehouse, s.batch))[0][0])
        if bal + 1e-9 < flt(s.q):
            short.append(_("{0} lô {1} tại {2}: chứng từ nhập {3}, nay chỉ còn {4}").format(
                s.item, s.batch or "—", s.warehouse, _n(s.q), _n(bal)))
    if short:
        frappe.throw(_("{0} {1}: hàng đã được chuyển / xuất / cấp phát tiếp nên không đảo được — {2}. "
                       "Hủy các chứng từ phát sinh sau trước (theo thứ tự ngược), hoặc lập phiếu điều chỉnh.").format(
                           label or voucher_type, voucher_no, "; ".join(short)), title=_("Không hủy được"))
