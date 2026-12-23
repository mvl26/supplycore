"""UX-V31-Q13 (BUG-D7-02, BA 22/12/2026): gán lô cho tồn cũ "không lô" của vật tư quản lý theo lô.

Từ bản này vật tư quản lý lô không xuất "không lô" được (SC Stock Ledger Entry._guard_loose_issue). Tồn nhập trước khi
bật quản lý lô (dòng sổ kho không lô) phải được Trưởng phòng VT chuyển sang lô thật bằng một phiếu điều chỉnh tồn:
  dòng 1: phần không lô  — ghi giảm SL chuyển (lý do "Nhầm lô")
  dòng 2: lô chỉ định    — ghi tăng cùng SL, cùng đơn giá (bút toán hai dòng triệt tiêu, không đổi giá trị kho)
Hàm chỉ LẬP PHIẾU NHÁP; người khác (Trưởng phòng / Kế toán) xem và ghi sổ theo luồng phiếu điều chỉnh tồn (Q5: không tự duyệt).
Không chạy tự động trên dữ liệu.
"""

import frappe
from frappe import _
from frappe.utils import flt, nowtime, today

ALLOWED = {"SupplyCore Manager", "System Manager"}


def loose_qty(item, warehouse):
    return flt(frappe.db.sql("""SELECT COALESCE(SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry`
        WHERE item = %s AND warehouse = %s AND is_cancelled = 0 AND IFNULL(batch, '') = ''""", (item, warehouse))[0][0])


@frappe.whitelist()
def loose_stock_list(warehouse=None):
    """Danh sách vật tư quản lý lô còn tồn "không lô" (> 0) theo kho — để Trưởng phòng chọn gán lô."""
    _check_role()
    cond, params = "", []
    if warehouse:
        cond, params = " AND sle.warehouse = %s", [warehouse]
    from supplycore.utils.guards import stock_visible_rows  # UX-R10-G2-02: phạm vi kho / đếm mù
    return stock_visible_rows(frappe.db.sql(f"""SELECT sle.item, i.item_name, sle.warehouse, SUM(sle.qty_change) qty
        FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Item` i ON i.name = sle.item AND i.has_batch_no = 1
        WHERE sle.is_cancelled = 0 AND IFNULL(sle.batch, '') = ''{cond}
        GROUP BY sle.item, sle.warehouse HAVING SUM(sle.qty_change) > 0.0001 ORDER BY sle.warehouse, sle.item""",
                         params, as_dict=True))


def _check_role():
    if frappe.session.user != "Administrator" and not (ALLOWED & set(frappe.get_roles())):
        frappe.throw(_("Chỉ Trưởng phòng VT / quản trị hệ thống gán lô cho tồn cũ không lô."), frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def make_assign_batch_adjustment(item, warehouse, batch, qty=None, remarks=None):
    """Lập phiếu điều chỉnh tồn NHÁP chuyển SL "không lô" → lô chỉ định. qty bỏ trống = toàn bộ phần không lô."""
    _check_role()
    if not frappe.get_cached_value("SC Item", item, "has_batch_no"):
        frappe.throw(_("{0} không quản lý theo lô — không cần gán lô.").format(item))
    b = frappe.db.get_value("SC Batch", batch, ["item"], as_dict=True)
    if not b:
        frappe.throw(_("Không tìm thấy lô {0}").format(batch))
    if b.item and b.item != item:
        frappe.throw(_("Lô {0} thuộc vật tư {1}, không phải {2}").format(batch, b.item, item))
    loose = loose_qty(item, warehouse)
    if loose <= 1e-9:
        frappe.throw(_("{0} tại {1} không còn tồn không lô.").format(item, warehouse))
    q = flt(qty) if qty not in (None, "") else loose
    if q <= 0 or q > loose + 1e-9:
        frappe.throw(_("SL gán lô phải lớn hơn 0 và không quá tồn không lô {0:g}").format(loose))
    from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import _source_valuation
    rate = flt(_source_valuation(item, warehouse, None))
    from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
    lot_qty = flt(SCStockLedgerEntry.get_qty(item, warehouse, batch))
    uom = frappe.get_cached_value("SC Item", item, "uom")
    note = remarks or _("Gán lô {0} cho tồn cũ không lô (UX-V31-Q13)").format(batch)
    sr = frappe.new_doc("SC Stock Reconciliation")
    sr.posting_date, sr.posting_time, sr.warehouse = today(), nowtime(), warehouse
    sr.remarks = note
    sr.append("items", {"item": item, "uom": uom, "system_qty": loose, "actual_qty": loose - q, "valuation_rate": rate,
                        "reason": "Nhầm lô", "remarks": note})
    sr.append("items", {"item": item, "uom": uom, "batch": batch, "system_qty": lot_qty, "actual_qty": lot_qty + q,
                        "valuation_rate": rate, "reason": "Nhầm lô", "remarks": note})
    sr.flags.ignore_permissions = True
    sr.insert()
    return {"stock_reconciliation": sr.name, "qty": q}
