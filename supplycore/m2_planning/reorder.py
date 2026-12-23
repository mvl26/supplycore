"""UC-05: single source of truth for reorder thresholds.

Precedence per field: child row (SC Item Reorder) matching warehouse
with field > 0 → item-level field > 0 → 0.

Consumers: M11 _scan_low_stock, Procurement Plan auto_load_reorder_items.
"""

import frappe
from frappe.utils import flt

FIELDS = ("safety_stock", "reorder_level", "max_stock",
          "standard_order_qty", "lead_time_days")


def get_reorder_thresholds(item: str, warehouse: str = None) -> dict:
    """Return dict with FIELDS keys for given (item, warehouse).

    If warehouse=None → returns item-level only.
    Per-field fallback: row override field=0 → fallback item-level.
    lead_time_days never overrides per-warehouse (UC-05 decision 2).
    """
    item_doc = frappe.db.get_value(
        "SC Item", item,
        ["safety_stock", "reorder_level", "max_stock",
         "standard_order_qty", "lead_time_days"],
        as_dict=True,
    ) or {}
    result = {k: flt(item_doc.get(k) or 0) for k in FIELDS}

    if warehouse:
        row = frappe.db.get_value(
            "SC Item Reorder",
            {"parent": item, "parenttype": "SC Item", "warehouse": warehouse},
            ["safety_stock", "reorder_level", "max_stock", "standard_order_qty"],
            as_dict=True,
        )
        if row:
            for k in ("safety_stock", "reorder_level",
                      "max_stock", "standard_order_qty"):
                v = flt(row.get(k) or 0)
                if v > 0:
                    result[k] = v
    return result


def on_order_qty(item: str, warehouse: str) -> float:
    """UX-V31-D22-02 (Q17 — BA chưa chốt, tạm theo đề xuất QA): hàng đang về của (vật tư, kho), theo ĐVT kho:
    đơn mua đã duyệt chưa nhận hết (trừ phần đã đóng) + đề nghị mua đang mở chưa lên đơn mua
    (đã trình / đã duyệt, hoặc nháp tự sinh từ ngưỡng)."""
    if not item or not warehouse:
        return 0.0
    po = frappe.db.sql("""
        SELECT COALESCE(SUM(GREATEST(COALESCE(i.qty, 0) - COALESCE(i.received_qty, 0) - COALESCE(i.sc_closed_qty, 0), 0)
                            * COALESCE(NULLIF(i.conversion_factor, 0), 1)), 0)
        FROM `tabSC Purchase Order Item` i JOIN `tabSC Purchase Order` po ON po.name = i.parent
        WHERE po.docstatus = 1 AND po.status NOT IN ('Received', 'Closed', 'Cancelled')
          AND i.item = %(i)s AND COALESCE(NULLIF(i.warehouse, ''), po.to_warehouse) = %(w)s
    """, {"i": item, "w": warehouse})[0][0]
    mr = frappe.db.sql("""
        SELECT COALESCE(SUM(COALESCE(NULLIF(i.stock_qty, 0), i.qty)), 0)
        FROM `tabSC Material Request Item` i JOIN `tabSC Material Request` mr ON mr.name = i.parent
        WHERE i.item = %(i)s AND COALESCE(NULLIF(i.warehouse, ''), mr.warehouse) = %(w)s
          AND ((mr.docstatus = 1 AND mr.status IN ('Pending', 'Approved'))
               OR (mr.docstatus = 0 AND mr.auto_generated = 1))
          AND NOT EXISTS (SELECT 1 FROM `tabSC Purchase Order` p WHERE p.material_request = mr.name AND p.docstatus < 2)
          AND NOT EXISTS (SELECT 1 FROM `tabSC PO Request Link` l JOIN `tabSC Purchase Order` p2 ON p2.name = l.parent
                          WHERE l.material_request = mr.name AND p2.docstatus < 2)
    """, {"i": item, "w": warehouse})[0][0]
    return flt(po) + flt(mr)
