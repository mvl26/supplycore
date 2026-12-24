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
    """UX-V31-D22-02 (Q17: có trừ hàng đang về): hàng đang về của (vật tư, kho), theo ĐVT kho:
    đơn mua chưa nhận hết (trừ phần đã đóng) + phần yêu cầu vật tư đang mở chưa lên đơn mua
    (đã trình / đã duyệt, hoặc nháp tự sinh từ ngưỡng).
    UX-R7-G1-01: đơn mua còn nháp / chờ duyệt cũng tính (trước chỉ tính đơn đã ghi sổ → đề nghị đã gộp vào đơn nháp
    bị rơi khỏi cả hai phần, gợi ý đặt trùng). Đơn hủy (docstatus 2) / bị từ chối không tính; phần đề nghị đã gộp vào
    đơn được tính chỉ trừ theo SL liên kết từng dòng (SC PO Request Link, trừ phần đã đóng trả lại) → không đếm trùng,
    đơn bị từ chối / hủy thì phần đề nghị đã duyệt lại được tính."""
    if not item or not warehouse:
        return 0.0
    po = frappe.db.sql(f"""
        SELECT COALESCE(SUM(GREATEST(COALESCE(i.qty, 0) - COALESCE(i.received_qty, 0) - COALESCE(i.sc_closed_qty, 0), 0)
                            * COALESCE(NULLIF(i.conversion_factor, 0), 1)), 0)
        FROM `tabSC Purchase Order Item` i JOIN `tabSC Purchase Order` po ON po.name = i.parent
        WHERE {_live_po_cond("po")} AND po.status NOT IN ('Received', 'Closed', 'Cancelled')
          AND i.item = %(i)s AND COALESCE(NULLIF(i.warehouse, ''), po.to_warehouse) = %(w)s
    """, {"i": item, "w": warehouse})[0][0]
    mr = frappe.db.sql(f"""
        SELECT COALESCE(SUM(GREATEST(COALESCE(i.qty, 0) - COALESCE(lk.q, 0), 0)
                            * COALESCE(NULLIF(i.stock_qty, 0) / NULLIF(i.qty, 0), 1)), 0)
        FROM `tabSC Material Request Item` i JOIN `tabSC Material Request` mr ON mr.name = i.parent
        LEFT JOIN (SELECT l.mr_item, SUM(COALESCE(l.qty, 0) - COALESCE(l.released_qty, 0)) AS q
                   FROM `tabSC PO Request Link` l JOIN `tabSC Purchase Order` p2 ON p2.name = l.parent
                   WHERE {_live_po_cond("p2")} GROUP BY l.mr_item) lk ON lk.mr_item = i.name
        WHERE i.item = %(i)s AND COALESCE(NULLIF(i.warehouse, ''), mr.warehouse) = %(w)s
          AND ((mr.docstatus = 1 AND mr.status IN ('Pending', 'Approved', 'Ordered'))
               OR (mr.docstatus = 0 AND mr.auto_generated = 1))
          AND NOT EXISTS (SELECT 1 FROM `tabSC Purchase Order` p WHERE p.material_request = mr.name AND {_live_po_cond("p")}
                          AND NOT EXISTS (SELECT 1 FROM `tabSC PO Request Link` l3 WHERE l3.parent = p.name))
    """, {"i": item, "w": warehouse})[0][0]
    return flt(po) + flt(mr)


def _live_po_cond(a: str) -> str:
    """UX-R7-G1-01: đơn mua còn hiệu lực = đã ghi sổ, hoặc nháp / chờ duyệt chưa bị từ chối, chưa hủy."""
    return (f"({a}.docstatus = 1 OR ({a}.docstatus = 0 AND COALESCE({a}.approval_status, '') != 'Từ chối'"
            f" AND COALESCE({a}.status, '') NOT IN ('Cancelled', 'Closed')))")


PURCHASE_WH_TYPES = ("Main", "Sub", "Transit")


def purchase_warehouse_issue(warehouse: str):
    """UX-R6-G1-03: chỉ kho tổng / kho mua hàng sinh yêu cầu vật tư theo ngưỡng. Trả None nếu kho hợp lệ,
    hoặc câu lý do (tiếng Việt) nếu là kho vai trò đặc biệt (Biệt trữ, Chờ kiểm nhập, Chờ hủy, Đang chuyển, Cách ly QC),
    kho khoa / tủ trực (bù qua cấp phát / yêu cầu chuyển kho / bù cơ số), kho nhóm hoặc kho ngừng dùng."""
    if not warehouse:
        return None
    w = frappe.db.get_value("SC Warehouse", warehouse, ["warehouse_type", "sc_warehouse_role", "sc_is_usable",
                                                        "sc_is_ward_cabinet", "is_group", "disabled"], as_dict=True)
    if not w:
        return None
    role = w.sc_warehouse_role or "Bình thường"
    if role != "Bình thường" or (w.sc_is_usable is not None and not int(w.sc_is_usable or 0)) or w.warehouse_type == "Quarantine":
        return frappe._("{0} là kho {1} — không dùng để lập kế hoạch / yêu cầu vật tư").format(
            _wh_label(warehouse), role if role != "Bình thường" else frappe._("biệt trữ / không dùng được"))
    if w.sc_is_ward_cabinet or w.warehouse_type == "Department":
        return frappe._("{0} là kho khoa / tủ trực — bổ sung qua yêu cầu cấp phát, yêu cầu chuyển kho hoặc bù cơ số tủ trực, "
                        "không lập yêu cầu vật tư").format(_wh_label(warehouse))
    if int(w.is_group or 0) or int(w.disabled or 0):
        return frappe._("{0} là kho nhóm hoặc đã ngừng dùng — chọn kho con nhận hàng").format(_wh_label(warehouse))
    if w.warehouse_type not in PURCHASE_WH_TYPES:
        return frappe._("{0} không phải kho mua hàng").format(_wh_label(warehouse))
    return None


def _wh_label(warehouse: str) -> str:
    """UX-R7-G1-04: tên kho đã bắt đầu bằng "Kho" → không thêm chữ "Kho" (tránh "Kho Kho …")."""
    w = (warehouse or "").strip()
    return w if w.lower().startswith("kho") else frappe._("Kho {0}").format(w)


def is_purchase_warehouse(warehouse: str) -> bool:
    """UX-R6-G1-03."""
    return purchase_warehouse_issue(warehouse) is None


def purchase_warehouses() -> list:
    """UX-R8-G1-03: các kho mua hàng hợp lệ (kho tổng / kho con / trung chuyển, vai trò Bình thường, không phải kho khoa)."""
    names = frappe.get_all("SC Warehouse", filters={"disabled": 0, "is_group": 0,
                                                    "warehouse_type": ["in", list(PURCHASE_WH_TYPES)]}, pluck="name")
    return [w for w in names if is_purchase_warehouse(w)]


def reorder_items_for_warehouse(warehouse: str, limit: int = None) -> list:
    """UX-R8-G1-03: vật tư có mức tái đặt hàng áp dụng cho kho — ngưỡng cấp vật tư hoặc dòng thiết lập riêng của kho,
    KHÔNG cần đã có dòng sổ kho. Dùng chung cho "Nạp theo mức tái đặt hàng" (Kế hoạch mua sắm) và job check_reorder_levels
    để hai nơi gợi ý cùng một tập (vật tư, kho)."""
    return frappe.db.sql("""
        SELECT i.name AS item_code, i.item_name, i.uom AS stock_uom,
               COALESCE(i.lead_time_days, 30) AS lead_time_days
        FROM `tabSC Item` i
        WHERE i.disabled = 0
          AND i.is_stock_item = 1
          AND i.is_purchase_item = 1
          AND (
              -- ngưỡng cấp vật tư chỉ áp cho kho mặc định của vật tư hoặc kho đã từng có phát sinh vật tư đó,
              -- tránh sinh yêu cầu vật tư ở mọi kho mua hàng (kể cả Kho Trung chuyển)
              (i.reorder_level > 0 AND (i.default_warehouse = %(warehouse)s OR EXISTS (
                  SELECT 1 FROM `tabSC Stock Ledger Entry` s WHERE s.item = i.name AND s.warehouse = %(warehouse)s LIMIT 1)))
              OR EXISTS (
                  SELECT 1 FROM `tabSC Item Reorder` r
                  WHERE r.parent = i.name AND r.parenttype = 'SC Item'
                    AND r.warehouse = %(warehouse)s AND r.reorder_level > 0
              )
          )
        ORDER BY i.item_code
    """ + (" LIMIT %d" % int(limit) if limit else ""), {"warehouse": warehouse}, as_dict=True)
