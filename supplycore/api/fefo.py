"""FEFO API — supplycore.api.fefo.* (M5).

Endpoint canonical theo Phase 2 API doc §4.1:
    POST /api/method/supplycore.api.fefo.get_suggested_batches
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate, today, date_diff


@frappe.whitelist()
def get_suggested_batches(item_code: str, warehouse: str, qty: float = 0, uom: str = None) -> dict:
    """Trả batch theo FEFO — gần hết hạn trước, kèm cumulative suggested_qty.

    Bỏ qua: batch hết hạn, batch sc_blocked=1, batch không có expiry_date (xếp cuối).

    Returns:
        {
          "batches": [
            {"batch_no", "expiry_date", "manufacturing_date",
             "available_qty", "suggested_qty", "days_to_expiry"},
            ...
          ],
          "total_available": float,
          "fully_satisfied": bool,
          "shortfall": float
        }
    """
    if not item_code or not warehouse:
        frappe.throw(_("item_code và warehouse bắt buộc"))

    qty = flt(qty)

    # SC v0.2: Stock Ledger duy nhất là SC Stock Ledger Entry với field `batch` + `qty_change`.
    rows = frappe.db.sql("""
        SELECT b.name AS batch_no,
               b.expiry_date,
               b.manufacturing_date,
               COALESCE(sle.qty, 0) AS available_qty
        FROM `tabSC Batch` b
        LEFT JOIN (
            SELECT batch, SUM(qty_change) AS qty
            FROM `tabSC Stock Ledger Entry`
            WHERE warehouse = %(warehouse)s
              AND is_cancelled = 0
              AND batch IS NOT NULL
            GROUP BY batch
        ) sle ON sle.batch = b.name
        WHERE b.item = %(item)s
          AND b.disabled = 0
          AND COALESCE(b.blocked, 0) = 0
          AND (b.expiry_date IS NULL OR b.expiry_date >= CURDATE())
          AND IFNULL(b.qc_status, '') IN ('', 'Accepted', 'Conditional')  -- UX-R9-G2-01 = batch_status.USABLE_QC
        HAVING available_qty > 0
        ORDER BY COALESCE(b.expiry_date, '9999-12-31') ASC, b.creation ASC
    """, {"warehouse": warehouse, "item": item_code}, as_dict=True)
    # UX-V69-03 / V71: chỉ lô dùng được tại kho này (biệt trữ / tạm khóa / thu hồi / chờ hủy không gợi ý xuất)
    from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import batch_usable
    rows = [b for b in rows if batch_usable(b.batch_no, warehouse)]

    today_d = getdate(today())
    suggested = []
    remaining = qty
    for r in rows:
        days_left = date_diff(r.expiry_date, today_d) if r.expiry_date else None
        take = min(remaining, flt(r.available_qty)) if qty > 0 else 0
        suggested.append({
            "batch_no":           r.batch_no,
            "expiry_date":        str(r.expiry_date) if r.expiry_date else None,
            "manufacturing_date": str(r.manufacturing_date) if r.manufacturing_date else None,
            "available_qty":      flt(r.available_qty),
            "suggested_qty":      flt(take),
            "days_to_expiry":     days_left,
            "severity":           _severity(days_left),
        })
        remaining -= take
        if qty > 0 and remaining <= 0 and len(suggested) >= 1:
            # Vẫn trả thêm 1-2 batch nữa cho user xem alternate
            if len(suggested) >= 5:
                break

    total_available = sum(b["available_qty"] for b in suggested)
    from supplycore.utils.stock_count import blind_warehouses_for
    if warehouse and warehouse in blind_warehouses_for():  # UX-R2-G2-04 / D4-12: kho đang đếm mù → ẩn SL tồn sổ
        for b in suggested:
            b["available_qty"] = None
        total_available = None
    return {
        "batches":          suggested,
        "total_available":  total_available,
        "fully_satisfied":  qty == 0 or remaining <= 0,
        "shortfall":        max(0, remaining) if qty > 0 else 0,
    }


@frappe.whitelist()
def auto_pick_fefo(item_code: str, warehouse: str, qty: float) -> dict:
    """UC-16 2a + ngoại lệ: auto-pick batches theo FEFO + split qty nếu cần.

    Returns:
      {
        "picked": [{batch_no, qty, expiry_date, ...}, ...],
        "single_batch": bool — chỉ 1 batch + đủ qty,
        "fully_satisfied": bool,
        "shortfall": float,
        "total_picked": float
      }
    """
    qty = flt(qty)
    suggested = get_suggested_batches(item_code, warehouse, qty)
    picked = [b for b in suggested["batches"] if flt(b["suggested_qty"]) > 0]
    return {
        "picked":           picked,
        "single_batch":     len(picked) == 1 and not suggested["shortfall"],
        "fully_satisfied":  suggested["fully_satisfied"],
        "shortfall":        suggested["shortfall"],
        "total_picked":     sum(flt(b["suggested_qty"]) for b in picked),
    }


@frappe.whitelist()
def get_expiring_dashboard(warehouse: str = None, limit: int = 10) -> dict:
    """UC-17 step 4: dashboard widget — counts by severity + top batches."""
    cond = "AND warehouse = %(wh)s" if warehouse else ""
    params = {"wh": warehouse} if warehouse else {}
    counts = frappe.db.sql(f"""
        SELECT severity, COUNT(*) AS cnt
        FROM `tabBatch Expiry Alert`
        WHERE resolved = 0 {cond}
        GROUP BY severity
    """, params, as_dict=True)
    by_sev = {r["severity"]: r["cnt"] for r in counts}

    params2 = dict(params); params2["lim"] = int(limit)
    batches = frappe.db.sql(f"""
        SELECT name, batch_no, item_code, item_name, expiry_date,
               days_to_expiry, severity, warehouse, current_qty
        FROM `tabBatch Expiry Alert`
        WHERE resolved = 0 {cond}
        ORDER BY days_to_expiry ASC LIMIT %(lim)s
    """, params2, as_dict=True)
    from supplycore.utils.guards import stock_visible_rows
    batches = stock_visible_rows(batches)  # UX-R9-G2-03: tích hợp → 403; bỏ kho ngoài phạm vi / đang đếm mù

    return {
        "critical":  by_sev.get("Critical", 0),
        "warning":   by_sev.get("Warning", 0),
        "info":      by_sev.get("Info", 0),
        "total":     sum(by_sev.values()),
        "batches":   batches,
    }


@frappe.whitelist()
def check_batch_status(batch_no: str) -> dict:
    """Trả thông tin nhanh về 1 batch — phục vụ UI validate trước khi submit."""
    b = frappe.db.get_value("SC Batch", batch_no,
                             ["name", "item", "expiry_date", "blocked", "block_reason"],
                             as_dict=True)
    if not b:
        return {"exists": False}
    today_d = getdate(today())
    days_left = date_diff(b.expiry_date, today_d) if b.expiry_date else None
    return {
        "exists":           True,
        "batch_no":         b.name,
        "item_code":        b.item,
        "expiry_date":      str(b.expiry_date) if b.expiry_date else None,
        "days_to_expiry":   days_left,
        "is_expired":       days_left is not None and days_left < 0,
        "is_blocked":       bool(b.blocked),
        "block_reason":     b.block_reason,
        "severity":         _severity(days_left),
    }


def _severity(days_left):
    if days_left is None:
        return "NoExpiry"
    if days_left < 0:
        return "Expired"
    if days_left < 30:
        return "Critical"
    if days_left < 90:
        return "Warning"
    return "OK"
