"""UC-29 Truy xuất nguồn gốc batch (M10)."""

import frappe
from frappe import _
from frappe.utils import flt


@frappe.whitelist()
def get_batch_trace(batch_no: str) -> dict:
    """UC-29: trả full vòng đời batch — header + origin + movements +
    dispensing + current_stock + data_quality."""
    from supplycore.utils.guards import TRACE, require
    require(TRACE, _("truy xuất lô (nguồn NCC, đơn mua, người bệnh)"))  # UX-D4-17
    if not batch_no or not frappe.db.exists("SC Batch", batch_no):
        return {"exists": False, "batch_no": batch_no}

    batch = frappe.get_doc("SC Batch", batch_no)

    header = {
        "name": batch.name, "batch_id": batch.batch_id,
        "item": batch.item, "item_name": batch.item_name,
        "manufacturer": batch.manufacturer,
        "supplier": batch.supplier,
        "supplier_batch_no": batch.supplier_batch_no,
        "country_of_origin": batch.country_of_origin,
        "manufacturing_date": str(batch.manufacturing_date) if batch.manufacturing_date else None,
        "expiry_date": str(batch.expiry_date) if batch.expiry_date else None,
        "qc_status": batch.qc_status,
        "blocked": bool(batch.blocked),
        "block_reason": batch.block_reason,
    }

    # Origin: PR → PO → QI
    pr_data = frappe.db.sql("""
        SELECT pri.parent AS pr, pr.posting_date, pr.supplier, pr.supplier_name,
               pr.purchase_order, pr.qc_status, pr.owner AS pr_owner, pr.creation AS pr_created
        FROM `tabSC Purchase Receipt Item` pri
        JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
        WHERE pri.batch_no = %s AND pr.docstatus = 1 AND pr.is_return = 0
        ORDER BY pr.posting_date ASC LIMIT 1
    """, batch_no, as_dict=True)
    origin = None
    if pr_data:
        p = pr_data[0]
        qi = frappe.db.get_value("SC Quality Inspection",
            {"purchase_receipt": p["pr"], "batch": batch_no},
            ["name", "overall_status", "inspection_date", "inspected_by"], as_dict=True)
        # F09: bổ sung mắt xích HĐK → YCVT + người thực hiện từng bước
        po = None
        if p["purchase_order"]:
            po = frappe.db.get_value("SC Purchase Order", p["purchase_order"],
                ["framework_contract", "material_request", "owner", "transaction_date"], as_dict=True)
        origin = {
            "purchase_receipt": p["pr"],
            "received_date": str(p["posting_date"]),
            "supplier": p["supplier"],
            "supplier_name": p.get("supplier_name"),
            "purchase_order": p["purchase_order"],
            "framework_contract": po.get("framework_contract") if po else None,
            "material_request": po.get("material_request") if po else None,
            "po_date": (str(po.get("transaction_date")) if po and po.get("transaction_date") else None),
            "pr_qc_status": p["qc_status"],
            "qc_inspection": qi.get("name") if qi else None,
            "qc_result": qi.get("overall_status") if qi else None,
            "qc_date": (str(qi.get("inspection_date"))
                         if qi and qi.get("inspection_date") else None),
            # Actor từng mắt xích
            "pr_by": p.get("pr_owner"),
            "po_by": po.get("owner") if po else None,
            "qc_by": qi.get("inspected_by") if qi else None,
        }

    # Movements: tất cả SLE
    movements_raw = frappe.db.sql("""
        SELECT posting_date, posting_time,
               warehouse, bin_location, qty_change,
               valuation_rate, voucher_type, voucher_no,
               remarks, is_cancelled
        FROM `tabSC Stock Ledger Entry`
        WHERE batch = %s
        ORDER BY posting_date ASC, posting_time ASC, creation ASC
    """, batch_no, as_dict=True)
    movements = []
    for m in movements_raw:
        movements.append({
            "posting_date": str(m["posting_date"]),
            "posting_time": str(m["posting_time"]) if m["posting_time"] else None,
            "warehouse": m["warehouse"],
            "bin_location": m["bin_location"],
            "qty_change": flt(m["qty_change"]),
            "valuation_rate": flt(m["valuation_rate"]),
            "voucher_type": m["voucher_type"],
            "voucher_no": m["voucher_no"],
            "remarks": m["remarks"],
            "is_cancelled": bool(m["is_cancelled"]),
        })

    # Dispensing: SC PD Item
    dispensing_raw = frappe.db.sql("""
        SELECT pdi.parent AS pd, pd.dispensing_date, pd.patient, pd.encounter_id,
               pd.ward, pdi.qty, pdi.unit_cost,
               pdi.bhyt_amount, pdi.patient_pays
        FROM `tabSC PD Item` pdi
        JOIN `tabSC Patient Dispensing` pd ON pd.name = pdi.parent
        WHERE pdi.batch = %s AND pd.docstatus = 1
        ORDER BY pd.dispensing_date ASC
    """, batch_no, as_dict=True)
    dispensing = [{
        "pd": d["pd"],
        "dispensing_date": str(d["dispensing_date"]),
        # F31-AC03: chỉ mã lượt khám / mã người bệnh HIS — không trả tên người bệnh
        "encounter_id": d["encounter_id"] or d["patient"],
        "ward": d["ward"],
        "qty": flt(d["qty"]),
        "unit_cost": flt(d["unit_cost"]),
        "bhyt_amount": flt(d["bhyt_amount"]),
        "patient_pays": flt(d["patient_pays"]),
    } for d in dispensing_raw]

    # Current stock per warehouse
    by_wh_raw = frappe.db.sql("""
        SELECT warehouse, COALESCE(SUM(qty_change), 0) AS qty
        FROM `tabSC Stock Ledger Entry`
        WHERE batch = %s AND is_cancelled = 0
        GROUP BY warehouse
        HAVING qty > 0
    """, batch_no, as_dict=True)
    by_wh = [{"warehouse": r["warehouse"], "qty": flt(r["qty"])} for r in by_wh_raw]
    # UX-V17-02: vị trí đang cất lô trong từng kho
    # UX-R8-G2-01: SL ở ô theo cùng cách tính tồn ô (lot_bin_splits) — không cộng thô sổ kho theo ô
    if by_wh:
        from supplycore.m4_wms.doctype.bin_location.bin_location import lot_bin_splits
        _item = frappe.db.get_value("SC Batch", batch_no, "item")
        _sp = lot_bin_splits(items=[_item], batch=batch_no) if _item else {}
        for w in by_wh:
            g = _sp.get((_item, w["warehouse"], batch_no)) or {"bins": {}}
            w["bins"] = [{"bin": b, "bin_code": frappe.get_cached_value("Bin Location", b, "bin_code") or b, "qty": q}
                         for b, q in sorted(g["bins"].items())]
    # UX-R2-G2-04 / D4-12: kho đang đếm mù — người không phải quản lý không thấy SL tồn sổ của kho đó
    from supplycore.utils.stock_count import blind_warehouses_for
    blind = set(blind_warehouses_for())
    for m in movements:  # UX-R3-G2-05: lịch sử luân chuyển tại kho đang đếm mù — cộng lại ra tồn sổ, nên che số lượng
        if m["warehouse"] in blind:
            m.update({"qty_change": None, "blind_count": 1})
    for w in by_wh:
        if w["warehouse"] in blind:
            w.update({"qty": None, "bins": [], "blind_count": 1})
    total_current = sum(r["qty"] for r in by_wh if r["qty"] is not None)
    current_stock = {"total_qty": total_current, "by_warehouse": by_wh, "hidden_blind": bool(blind & {w["warehouse"] for w in by_wh})}

    # Data quality
    missing = []
    if not batch.supplier:
        missing.append("supplier")
    if not batch.supplier_batch_no:
        missing.append("supplier_batch_no")
    if not batch.manufacturer:
        missing.append("manufacturer")
    if not batch.manufacturing_date:
        missing.append("manufacturing_date")
    if not origin:
        missing.append("purchase_receipt_origin")
    if batch.qc_status == "Pending":
        missing.append("qc_inspection_pending")
    data_quality = {
        "complete": len(missing) == 0,
        "missing": missing,
    }

    # F31: các lượt khám (HIS) đã dùng lô — phục vụ thu hồi; bệnh viện tra HIS để biết người bệnh
    from supplycore.utils.his_consumption import encounters_for_batch
    encounters = [{"encounter_id": e.encounter_id, "consumed_on": str(e.consumed_on), "department": e.department,
                   "warehouse": e.warehouse, "service": e.service, "qty": flt(e.qty)} for e in encounters_for_batch(batch_no)]

    return {
        "exists": True,
        "header": header,
        "origin": origin,
        "movements": movements,
        "dispensing": dispensing,
        "encounters": encounters,
        "current_stock": current_stock,
        "data_quality": data_quality,
    }


@frappe.whitelist()
def list_batches_for_item(item_code_or_name: str, limit: int = 20) -> list:
    """UC-29 luồng 2a: search batches by item code OR name LIKE."""
    from supplycore.utils.guards import TRACE, require
    require(TRACE, _("truy xuất lô (nguồn NCC, đơn mua, người bệnh)"))  # UX-D4-17
    if not item_code_or_name:
        return []
    items = frappe.db.sql_list("""
        SELECT name FROM `tabSC Item`
        WHERE name LIKE %(t)s OR item_name LIKE %(t)s
        LIMIT 10
    """, {"t": f"%{item_code_or_name}%"})
    if not items:
        return []
    placeholders = ", ".join(["%s"] * len(items))
    return frappe.db.sql(f"""
        SELECT b.name, b.batch_id, b.item, i.item_name,
               b.supplier, b.supplier_batch_no, b.manufacturer,
               b.expiry_date, b.qc_status, b.blocked, b.disabled
        FROM `tabSC Batch` b
        JOIN `tabSC Item` i ON i.name = b.item
        WHERE b.item IN ({placeholders})
        ORDER BY b.expiry_date DESC LIMIT {int(limit or 50)}
    """, tuple(items), as_dict=True)
