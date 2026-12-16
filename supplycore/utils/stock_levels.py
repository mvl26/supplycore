"""UX-B06: một định nghĩa "dưới tồn an toàn" cho Tổng quan, quét cảnh báo và tự đóng cảnh báo.

Tồn để so với tồn an toàn = tồn KHẢ DỤNG: chỉ kho dùng được (sc_is_usable = 1) — hàng ở kho Chờ kiểm nhập,
Biệt trữ, Chờ hủy, Đang chuyển chưa dùng được nên không bù cho tồn an toàn.
Vật tư có dòng tồn an toàn theo kho (SC Item Reorder) → so từng kho; ngược lại so tổng toàn viện.
"""
import frappe
from frappe.utils import flt, now

USABLE = "IFNULL(w.sc_is_usable, 1) = 1"


def usable_qty(item, warehouse=None):
    cond, args = "", [item]
    if warehouse:
        cond, args = " AND sle.warehouse = %s", [item, warehouse]
    return flt(frappe.db.sql(f"""SELECT COALESCE(SUM(sle.qty_change), 0) FROM `tabSC Stock Ledger Entry` sle
        LEFT JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        WHERE sle.item = %s AND sle.is_cancelled = 0 AND {USABLE}{cond}""", args)[0][0])


def below_safety_rows(warehouses=None, item=None, limit=None):
    """[{item, item_name, warehouse (None = toàn viện), qty, safety_stock}] đang dưới tồn an toàn."""
    lim = f" LIMIT {int(limit)}" if limit else ""
    p = {"whs": tuple(warehouses) if warehouses else ("",), "item": item}
    wh_r = " AND r.warehouse IN %(whs)s" if warehouses else ""
    wh_s = " AND sle.warehouse IN %(whs)s" if warehouses else ""
    it_r = " AND r.parent = %(item)s" if item else ""
    it_i = " AND i.name = %(item)s" if item else ""
    rows_wh = frappe.db.sql(f"""
        SELECT r.parent AS item, i.item_name, r.warehouse, r.safety_stock,
               (SELECT COALESCE(SUM(sle.qty_change), 0) FROM `tabSC Stock Ledger Entry` sle
                 WHERE sle.item = r.parent AND sle.warehouse = r.warehouse AND sle.is_cancelled = 0) AS qty
        FROM `tabSC Item Reorder` r JOIN `tabSC Item` i ON i.name = r.parent
        WHERE i.disabled = 0 AND i.is_stock_item = 1 AND r.parenttype = 'SC Item'
          AND COALESCE(r.safety_stock, 0) > 0{wh_r}{it_r}
        HAVING qty < r.safety_stock{lim}""", p, as_dict=True)
    rows_item = frappe.db.sql(f"""
        SELECT i.name AS item, i.item_name, NULL AS warehouse, i.safety_stock,
               (SELECT COALESCE(SUM(sle.qty_change), 0) FROM `tabSC Stock Ledger Entry` sle
                  LEFT JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
                 WHERE sle.item = i.name AND sle.is_cancelled = 0 AND {USABLE}{wh_s}) AS qty
        FROM `tabSC Item` i
        WHERE i.disabled = 0 AND i.is_stock_item = 1 AND i.safety_stock > 0{it_i}
          AND NOT EXISTS (SELECT 1 FROM `tabSC Item Reorder` r WHERE r.parent = i.name AND r.parenttype = 'SC Item'
                          AND COALESCE(r.safety_stock, 0) > 0)
        HAVING qty < i.safety_stock{lim}""", p, as_dict=True)
    return rows_wh + rows_item


def count_below_safety(warehouses=None):
    return len({r.item for r in below_safety_rows(warehouses)})


def fmt_qty(v):
    v = flt(v)
    return f"{v:,.0f}".replace(",", ".") if v == int(v) else f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def resolve_low_stock(item):
    """Đóng cảnh báo tồn thấp của vật tư khi tồn khả dụng đã đủ; cập nhật số trong cảnh báo còn mở."""
    open_ = frappe.get_all("SC Alert", filters={"alert_type": "low_stock", "reference_doctype": "SC Item",
                                                "reference_name": item, "resolved": 0}, pluck="name")
    if not open_:
        return 0
    rows = below_safety_rows(item=item)
    if rows:
        r = rows[0]
        msg = f"{r.item_name}{' tại ' + r.warehouse if r.warehouse else ''}: tồn khả dụng {fmt_qty(r.qty)} < tồn an toàn {fmt_qty(r.safety_stock)}"
        for a in open_:
            frappe.db.set_value("SC Alert", a, "message", msg, update_modified=False)
        return 0
    for a in open_:
        frappe.db.set_value("SC Alert", a, {"resolved": 1, "resolution_action": "Acknowledged", "resolved_by": "Administrator",
                                            "resolved_at": now(), "remarks": "Tự đóng: tồn khả dụng đã đạt tồn an toàn"})
    return len(open_)


def on_sle(doc, method=None):
    """Có phát sinh nhập/xuất → kiểm tra lại cảnh báo tồn thấp của vật tư (không chờ lịch chạy hằng ngày)."""
    if flt(doc.qty_change) > 0 or doc.is_cancelled:
        try:
            resolve_low_stock(doc.item)
        except Exception:
            frappe.log_error(title="UX-B06 resolve_low_stock")
