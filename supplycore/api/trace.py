"""Truy xuất nguồn gốc API — supplycore.api.trace.* (M10).

Endpoint canonical theo Phase 2 API §4.3:
  GET /api/method/supplycore.api.trace.get_batch_trace?batch_no=X
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate


@frappe.whitelist()
def get_batch_trace(batch_no: str) -> dict:
    """Truy xuất full lifecycle của 1 batch.

    Returns:
        {
          batch_no, item_code, item_name, expiry_date, blocked,
          source: {supplier, purchase_receipt, received_date, qc_status},
          movements: [{type, voucher_type, voucher_no, date, qty,
                       from_warehouse, to_warehouse, party}],
          patient_dispensings: [{pd_name, patient, ward, date, qty, bhyt_amount}],
          current_qty_per_warehouse: [{warehouse, qty}],
          remaining_qty: total
        }
    """
    from supplycore.utils.guards import TRACE, require
    require(TRACE, _("truy xuất lô (nguồn NCC, đơn mua, người bệnh)"))  # UX-R2-G2-05 / D4-17: như bản m10_traceability
    if not frappe.db.exists("SC Batch", batch_no):
        frappe.throw(_("Lô {0} không tồn tại").format(batch_no))

    batch = frappe.db.get_value("SC Batch", batch_no,
        ["name", "item", "item_name", "expiry_date", "manufacturing_date",
         "supplier", "supplier_batch_no", "manufacturer", "qc_status",
         "blocked", "block_reason"], as_dict=True)

    # Source: Purchase Receipt that created this batch
    source = frappe.db.sql("""
        SELECT pr.name AS purchase_receipt, pr.posting_date AS received_date,
               pr.supplier, pr.qc_status
        FROM `tabSC Purchase Receipt Item` pri
        JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
        WHERE pri.batch_no = %s AND pr.docstatus = 1
        ORDER BY pr.posting_date ASC LIMIT 1
    """, batch_no, as_dict=True)

    # All Stock Ledger Entries — chronological
    movements = frappe.db.sql("""
        SELECT posting_date, posting_time,
               voucher_type, voucher_no,
               warehouse, qty_change,
               valuation_rate, remarks
        FROM `tabSC Stock Ledger Entry`
        WHERE batch = %s AND is_cancelled = 0
        ORDER BY posting_date ASC, posting_time ASC
    """, batch_no, as_dict=True)

    # Patient Dispensings (BN cụ thể đã dùng)
    pds = frappe.db.sql("""
        SELECT pd.name AS pd_name, pd.patient, pd.encounter_id,
               pd.ward, pd.dispensing_date,
               pdi.qty, pdi.bhyt_amount, pdi.bhyt_code
        FROM `tabSC PD Item` pdi
        JOIN `tabSC Patient Dispensing` pd ON pd.name = pdi.parent
        WHERE pdi.batch = %s AND pd.docstatus = 1
        ORDER BY pd.dispensing_date ASC
    """, batch_no, as_dict=True)

    # Current qty per warehouse
    qty_wh = frappe.db.sql("""
        SELECT warehouse, SUM(qty_change) AS qty
        FROM `tabSC Stock Ledger Entry`
        WHERE batch = %s AND is_cancelled = 0
        GROUP BY warehouse
        HAVING qty != 0
    """, batch_no, as_dict=True)
    from supplycore.utils.stock_count import blind_warehouses_for  # UX-R2-G2-04: ẩn tồn kho đang đếm mù
    _blind = set(blind_warehouses_for())
    qty_wh = [r for r in qty_wh if r.warehouse not in _blind]
    for m in movements:  # UX-R3-G2-05: che số lượng luân chuyển tại kho đang đếm mù
        if m.warehouse in _blind:
            m.qty_change = None
            m.blind_count = 1
    remaining = sum(flt(r.qty) for r in qty_wh)

    return {
        "batch_no": batch.name,
        "item_code": batch.item,
        "item_name": batch.item_name,
        "expiry_date": str(batch.expiry_date) if batch.expiry_date else None,
        "manufacturing_date": str(batch.manufacturing_date) if batch.manufacturing_date else None,
        "supplier": batch.supplier,
        "supplier_batch_no": batch.supplier_batch_no,
        "manufacturer": batch.manufacturer,
        "qc_status": batch.qc_status,
        "blocked": bool(batch.blocked),
        "block_reason": batch.block_reason,
        "source": source[0] if source else None,
        "movements": [_serialize_row(m) for m in movements],
        "patient_dispensings": [_serialize_row(p) for p in pds],
        "current_qty_per_warehouse": [_serialize_row(q) for q in qty_wh],
        "remaining_qty": flt(remaining),
        "total_movements": len(movements),
        "total_patient_uses": len(pds),
        "encounters": [_serialize_row(e) for e in __import__("supplycore.utils.his_consumption", fromlist=["x"]).encounters_for_batch(batch_no)],
    }


@frappe.whitelist()
def get_audit_trail(item: str, warehouse: str = None,
                     from_date: str = None, to_date: str = None) -> dict:
    """Audit trail giao dịch SC SLE cho điều tra thất thoát (UC-31).

    Returns full transaction history with user, voucher, qty change.
    """
    from supplycore.utils.guards import require as _guard, STOCK_REVIEW as _G
    _guard(_G, _("nhật ký truy xuất"))  # UX-D11-03
    if not frappe.db.exists("SC Item", item):
        frappe.throw(_("Vật tư {0} không tồn tại").format(item))

    sql = """
        SELECT sle.posting_date, sle.posting_time, sle.voucher_type, sle.voucher_no,
               sle.warehouse, sle.batch, sle.qty_change, sle.balance_qty,
               sle.valuation_rate, sle.remarks, sle.is_cancelled,
               sle.creation, sle.owner, sle.modified_by
        FROM `tabSC Stock Ledger Entry` sle
        WHERE sle.item = %(item)s
    """
    params = {"item": item}
    if warehouse:
        sql += " AND sle.warehouse = %(warehouse)s"
        params["warehouse"] = warehouse
    if from_date:
        sql += " AND sle.posting_date >= %(from_date)s"
        params["from_date"] = from_date
    if to_date:
        sql += " AND sle.posting_date <= %(to_date)s"
        params["to_date"] = to_date
    sql += " ORDER BY sle.posting_date ASC, sle.posting_time ASC, sle.creation ASC, sle.name ASC"  # UX-R7-G3-05

    rows = frappe.db.sql(sql, params, as_dict=True)
    _running_balance(item, rows, from_date)
    from supplycore.utils.stock_count import blind_warehouses_for
    _bl = set(blind_warehouses_for())
    if _bl:  # UX-R3-G2-05: nhật ký giao dịch của kho đang đếm mù cũng lộ tồn sổ (balance_qty) — loại khỏi kết quả
        rows = [r for r in rows if r.warehouse not in _bl]
    total_in = sum(flt(r.qty_change) for r in rows if flt(r.qty_change) > 0)
    total_out = abs(sum(flt(r.qty_change) for r in rows if flt(r.qty_change) < 0))
    net = total_in - total_out
    cancelled = sum(1 for r in rows
                     if frappe.db.get_value("SC Stock Ledger Entry",
                                              {"voucher_no": r.voucher_no, "is_cancelled": 1}))

    return {
        "item": item,
        "warehouse": warehouse,
        "period": {"from": from_date, "to": to_date},
        "total_transactions": len(rows),
        "total_in": flt(total_in),
        "total_out": flt(total_out),
        "net_movement": flt(net),
        "cancelled_count": cancelled,
        "rows": [_serialize_row(r) for r in rows],
    }


def _running_balance(item, rows, from_date=None):
    """UX-R7-G3-05: số dư lũy kế hiển thị tính lại theo (ngày, giờ, lúc tạo, tên) cho từng (kho, lô) — không dựa vào
    balance_qty đã lưu (dòng cũ cùng giây có thể lưu sai thứ tự; không chạy tính lại sổ trên dữ liệu thật)."""
    if not rows:
        return
    run = {}
    if from_date:
        for w, b, q in frappe.db.sql("""SELECT warehouse, COALESCE(batch, ''), SUM(qty_change) FROM `tabSC Stock Ledger Entry`
                WHERE item = %s AND is_cancelled = 0 AND posting_date < %s GROUP BY warehouse, COALESCE(batch, '')""",
                                     (item, from_date)):
            run[(w, b)] = flt(q)
    for r in rows:
        k = (r.warehouse, r.batch or "")
        if not cint(r.get("is_cancelled")):
            run[k] = run.get(k, 0.0) + flt(r.qty_change)
        r.balance_qty = run.get(k, 0.0)


def _serialize_row(row):
    """Convert dict row có Date/Datetime → string."""
    out = {}
    for k, v in row.items():
        if hasattr(v, "isoformat"):
            out[k] = v.isoformat()
        else:
            out[k] = flt(v) if isinstance(v, (int, float)) else v
    return out
