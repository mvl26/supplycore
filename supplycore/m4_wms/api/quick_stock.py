"""UC-13 — Quick stock entry API (no PDA, manual web form).

Mục tiêu: biết hàng nào / lô nào / số lượng / bin nào — qua form nhập tay
+ autocomplete search thay vì barcode scan.
"""

import frappe
from frappe.utils import flt, today

# UX-D5-01: nhập / lấy nhanh chỉ cho vai kho (thủ kho, nhân viên kho, trưởng phòng VT, quản trị)
QUICK_ROLES = {"SupplyCore Storekeeper", "Warehouse Officer", "SupplyCore Manager", "System Manager"}


def _guard(warehouse=None):
    if frappe.session.user != "Administrator" and not (QUICK_ROLES & set(frappe.get_roles())):
        frappe.throw(frappe._("Chỉ thủ kho / nhân viên kho được nhập, lấy hàng nhanh"), frappe.PermissionError)
    frappe.has_permission("SC Stock Entry", "create", throw=True)
    frappe.has_permission("SC Stock Entry", "submit", throw=True)
    # UX-RT-G2-04c: kiểm phạm vi kho trước khi tạo phiếu (câu tiếng Việt, không lộ số phiếu)
    if warehouse:
        from supplycore.utils.scope import allowed_warehouses
        whs = allowed_warehouses()
        if whs is not None and warehouse not in whs:
            from supplycore.utils.labels import wh_label  # UX-R2-G2-08: bỏ lặp "Kho Kho"
            frappe.throw(frappe._("{0} nằm ngoài phạm vi kho được giao cho tài khoản của anh/chị").format(wh_label(warehouse)),
                         frappe.PermissionError, title=frappe._("Ngoài phạm vi kho"))


_LABELS = {"item": "Vật tư", "qty": "Số lượng", "uom": "Đơn vị tính", "warehouse": "Kho", "bin_location": "Vị trí kệ"}


def _require(**kw):
    """UX-R5-G2-06: thiếu tham số → câu tiếng Việt (trước: lỗi 500 TypeError tiếng Anh)."""
    miss = [frappe._(_LABELS[k]) for k, v in kw.items() if v in (None, "")]
    if miss:
        frappe.throw(frappe._("Thiếu thông tin: {0}").format(", ".join(miss)), title=frappe._("Thiếu thông tin"))
    if flt(kw.get("qty")) <= 0:
        frappe.throw(frappe._("Số lượng phải lớn hơn 0"))


def _resolve_bin(bin_location, warehouse):
    """UX-R6-G2-08: vị trí kệ nhập bằng mã ô (vd R2G2-A1) → tên bản ghi; không có thì báo tiếng Việt (không để lõi báo "Target Bin")."""
    if frappe.db.exists("Bin Location", bin_location):
        return bin_location
    name = frappe.db.get_value("Bin Location", {"bin_code": bin_location, "warehouse": warehouse}, "name") \
        or frappe.db.get_value("Bin Location", {"bin_code": bin_location}, "name")
    if not name:
        frappe.throw(frappe._("Không tìm thấy vị trí kệ {0}").format(bin_location), title=frappe._("Sai vị trí kệ"))
    return name


@frappe.whitelist()
def quick_putaway(item: str = None, qty=None, uom: str = None, warehouse: str = None,
                   bin_location: str = None, batch: str = None,
                   valuation_rate=0, remarks: str = None) -> dict:
    """Xếp hàng vào bin — tạo SC Stock Entry Material Receipt + submit."""
    _guard(warehouse)
    _require(item=item, qty=qty, uom=uom, warehouse=warehouse, bin_location=bin_location)
    bin_location = _resolve_bin(bin_location, warehouse)  # UX-R6-G2-08: nhận cả mã ô kệ (bin_code)
    from supplycore.m4_wms.doctype.bin_location.bin_location import assert_whole_qty
    if not uom or uom == frappe.get_cached_value("SC Item", item, "uom"):
        assert_whole_qty(item, qty, _("Số lượng xếp kệ"))  # UX-R9-G2-07 (SL theo ĐVT gốc)
    se = frappe.new_doc("SC Stock Entry")
    se.entry_type = "Material Receipt"
    se.posting_date = today()
    se.to_warehouse = warehouse
    se.purpose = "Xếp kệ nhanh"  # UX-R13-G2-04: nhãn Việt, không mã nội bộ
    se.remarks = remarks or "Xếp kệ qua biểu mẫu nhanh"
    se.append("items", {
        "item": item,
        "qty": flt(qty),
        "uom": uom,
        "valuation_rate": flt(valuation_rate),
        "batch": batch,
        "target_bin": bin_location,
    })
    se.insert()
    se.submit()
    return {"stock_entry": se.name, "status": "OK", "qty": flt(qty),
            "bin": bin_location, "warehouse": warehouse}


@frappe.whitelist()
def quick_picking(item: str = None, qty=None, uom: str = None, warehouse: str = None,
                   bin_location: str = None, batch: str = None,
                   remarks: str = None) -> dict:
    """Lấy hàng từ bin — tạo SC Stock Entry Material Issue + submit."""
    _guard(warehouse)
    _require(item=item, qty=qty, uom=uom, warehouse=warehouse, bin_location=bin_location)
    bin_location = _resolve_bin(bin_location, warehouse)  # UX-R6-G2-08: nhận cả mã ô kệ (bin_code)
    se = frappe.new_doc("SC Stock Entry")
    se.entry_type = "Material Issue"
    se.posting_date = today()
    se.from_warehouse = warehouse
    se.purpose = "Lấy hàng nhanh"  # UX-R13-G2-04
    se.remarks = remarks or "Lấy hàng qua biểu mẫu nhanh"
    se.append("items", {
        "item": item,
        "qty": flt(qty),
        "uom": uom,
        "batch": batch,
        "source_bin": bin_location,
    })
    se.insert()
    se.submit()
    return {"stock_entry": se.name, "status": "OK", "qty": flt(qty),
            "bin": bin_location, "warehouse": warehouse}


# ----------------------------------------------------------------------
# Lookup helpers — thay barcode scan bằng autocomplete search
# ----------------------------------------------------------------------

@frappe.whitelist()
def lookup_item(text: str, limit: int = 10) -> list:
    """Search SC Item theo item_code OR item_name LIKE."""
    return frappe.db.sql("""
        SELECT name AS item_code, item_name, uom, has_batch_no
        FROM `tabSC Item`
        WHERE disabled = 0 AND is_stock_item = 1
          AND (name LIKE %(t)s OR item_name LIKE %(t)s)
        ORDER BY item_name LIMIT %(lim)s
    """, {"t": f"%{text}%", "lim": int(limit)}, as_dict=True)


@frappe.whitelist()
def lookup_batch(item: str, text: str = "", limit: int = 10) -> list:
    """Search SC Batch của item theo batch_id OR supplier_batch_no LIKE.
    Sort theo expiry_date ASC (FEFO hint)."""
    return frappe.db.sql("""
        SELECT name AS batch_no, batch_id, expiry_date,
               manufacturing_date, supplier_batch_no, qc_status
        FROM `tabSC Batch`
        WHERE item = %(item)s AND disabled = 0 AND COALESCE(blocked, 0) = 0
          AND (batch_id LIKE %(t)s OR COALESCE(supplier_batch_no, '') LIKE %(t)s)
        ORDER BY COALESCE(expiry_date, '9999-12-31') ASC
        LIMIT %(lim)s
    """, {"item": item, "t": f"%{text}%", "lim": int(limit)}, as_dict=True)


@frappe.whitelist()
def lookup_bin(text: str, warehouse: str = None, limit: int = 10) -> list:
    """Search Bin Location theo bin_code OR barcode LIKE."""
    cond = "AND warehouse = %(warehouse)s" if warehouse else ""
    sql = f"""
        SELECT name, bin_code, warehouse, barcode, zone,
               COALESCE(current_qty, 0) AS current_qty,
               capacity_qty, status
        FROM `tabBin Location`
        WHERE enabled = 1 {cond}
          AND (bin_code LIKE %(t)s OR COALESCE(barcode, '') LIKE %(t)s)
        ORDER BY bin_code LIMIT %(lim)s
    """
    params = {"t": f"%{text}%", "lim": int(limit)}
    if warehouse:
        params["warehouse"] = warehouse
    # UX-R9-G2-03: tích hợp → 403; bỏ ô của kho ngoài phạm vi / kho đang kiểm kê đếm mù
    from supplycore.utils.guards import stock_visible_rows
    return stock_visible_rows(frappe.db.sql(sql, params, as_dict=True))


# ----------------------------------------------------------------------
# Query: "biết hàng / lô / qty / ở đâu"
# ----------------------------------------------------------------------

@frappe.whitelist()
def get_stock_balance(item: str = None, item_group: str = None,
                      warehouse: str = None, bin_location: str = None,
                      batch: str = None,
                      expiry_from: str = None, expiry_to: str = None,
                      as_of_date: str = None, limit: int = 500) -> list:
    """UC-14: stock balance với filter mở rộng + value + is_negative flag.

    Filter optional: item, item_group, warehouse, bin_location, batch,
    expiry_from/to (theo batch.expiry_date), as_of_date (point-in-time).

    Returns: list dict với keys
      item, item_name, item_group, uom, warehouse, bin_location, bin_code,
      batch, batch_id, expiry_date, qc_status, qty, avg_rate, value, is_negative
    """
    _no_integration()  # UX-R8-G2-04
    where = ["sle.is_cancelled = 0"]
    params = {"lim": int(limit)}
    if item:
        where.append("sle.item = %(item)s"); params["item"] = item
    if item_group:
        where.append("i.item_group = %(ig)s"); params["ig"] = item_group
    if warehouse:
        where.append("sle.warehouse = %(wh)s"); params["wh"] = warehouse
    if bin_location:  # UX-R8-G2-01: các lô từng xếp vào ô này — SL ở ô tính theo tồn ô (bên dưới)
        where.append("""(sle.item, sle.warehouse, IFNULL(sle.batch, '')) IN (SELECT x.item, x.warehouse, IFNULL(x.batch, '')
            FROM `tabSC Stock Ledger Entry` x WHERE x.bin_location = %(bin)s AND x.is_cancelled = 0)""")
        params["bin"] = bin_location
    if batch:
        where.append("sle.batch = %(batch)s"); params["batch"] = batch
    if expiry_from:
        where.append("b.expiry_date >= %(efrom)s"); params["efrom"] = expiry_from
    if expiry_to:
        where.append("b.expiry_date <= %(eto)s"); params["eto"] = expiry_to
    if as_of_date:
        where.append("sle.posting_date <= %(asof)s"); params["asof"] = as_of_date
    # UX-D6-04: chỉ kho trong phạm vi dữ liệu của người xem
    from supplycore.utils.scope import warehouse_condition
    cond = warehouse_condition("sle.warehouse")
    if cond:
        where.append(cond[len(" AND "):])
    from supplycore.utils.stock_count import blind_warehouses_for
    blind = blind_warehouses_for()
    if blind:  # UX-D4-12: không lộ tồn sổ của kho đang đếm mù
        where.append("sle.warehouse NOT IN ({0})".format(", ".join(frappe.db.escape(w) for w in blind)))

    # UX-R8-G2-01: tồn theo (vật tư, kho, lô) rồi chia theo ô bằng cùng cách tính tồn ô (lot_bin_splits) —
    # không cộng thô sổ kho theo ô (xuất không ghi ô → ô không giảm, dòng "chưa xếp ô" âm)
    sql = f"""
        SELECT sle.item, i.item_name, i.item_group, i.uom,
               sle.warehouse,
               sle.batch,
               COALESCE(b.batch_id, '') AS batch_id,
               b.expiry_date, COALESCE(b.qc_status, '') AS qc_status,
               SUM(sle.qty_change) AS qty,
               AVG(CASE WHEN sle.qty_change > 0 THEN sle.valuation_rate ELSE NULL END) AS avg_rate,
               COALESCE(SUM(sle.qty_change * sle.valuation_rate), 0) AS value,  -- UX-D5-13: cùng cách tính màn Tồn kho
               CASE WHEN SUM(sle.qty_change) < 0 THEN 1 ELSE 0 END AS is_negative
        FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Item` i ON i.name = sle.item
        LEFT JOIN `tabSC Batch` b ON b.name = sle.batch
        WHERE {' AND '.join(where)}
        GROUP BY sle.item, sle.warehouse, sle.batch
        HAVING ABS(qty) > 0.000001
        ORDER BY i.item_name, sle.warehouse, expiry_date
        LIMIT %(lim)s
    """
    rows = frappe.db.sql(sql, params, as_dict=True)
    rows = _by_bin(rows, bin_location, as_of_date)[:int(limit)]
    from supplycore.utils.stock_reports import value_negative
    return value_negative(rows)  # UX-D5-13


def _no_integration():
    """UX-R8-G2-04: tài khoản tích hợp (chỉ vai SupplyCore Integration) không xem tồn — như stock_balance."""
    from supplycore.utils.guards import technical_only
    if technical_only():
        frappe.throw(frappe._("Tài khoản tích hợp không xem tồn kho"), frappe.PermissionError)


def _by_bin(rows, bin_location=None, as_of=None):
    """UX-R8-G2-01: tách dòng tồn lô thành dòng theo ô (tồn ô đúng), sắp theo vật tư, kho, ô, HSD."""
    if not rows:
        return []
    from supplycore.m4_wms.doctype.bin_location.bin_location import expand_lot_rows, lot_bin_splits
    splits = lot_bin_splits(items=list({r.item for r in rows}), as_of=as_of)
    out = expand_lot_rows(rows, splits, bin_location=bin_location)
    out.sort(key=lambda r: (r.get("item_name") or "", r.get("warehouse") or "", r.get("bin_code") or "",
                            str(r.get("expiry_date") or "")))
    return out


@frappe.whitelist()
def get_bin_history(bin_location: str, limit: int = 20) -> list:
    """UC-14 bước 4: 20 SLE gần nhất tại bin (newest first)."""
    from supplycore.utils.guards import stock_hidden  # UX-R10-G2-02: hàng rào chung cho API trả tồn / ô kệ
    wh = frappe.db.get_value("Bin Location", bin_location, "warehouse")
    if not wh or stock_hidden(wh):
        return []
    return frappe.db.sql("""
        SELECT sle.posting_date, sle.posting_time,
               sle.item, i.item_name,
               sle.batch, COALESCE(b.batch_id, '') AS batch_id,
               sle.qty_change, sle.valuation_rate,
               sle.voucher_type, sle.voucher_no, sle.voucher_detail_no
        FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Item` i ON i.name = sle.item
        LEFT JOIN `tabSC Batch` b ON b.name = sle.batch
        WHERE sle.bin_location = %s AND sle.is_cancelled = 0
        ORDER BY sle.posting_date DESC, sle.posting_time DESC, sle.creation DESC
        LIMIT %s
    """, (bin_location, int(limit)), as_dict=True)


@frappe.whitelist()
def reconcile_bin(bin_name: str) -> dict:
    """UC-14 ngoại lệ: recompute current_qty + status của 1 bin từ SLE."""
    from supplycore.utils.guards import require  # UX-R3-G4-07
    require({"SupplyCore Storekeeper", "Warehouse Officer", "SupplyCore Manager", "System Manager"}, 'đối soát vị trí kệ')
    wh = frappe.db.get_value("Bin Location", bin_name, "warehouse")
    if not wh:
        frappe.throw(frappe._("Không tìm thấy vị trí kệ {0}").format(bin_name))
    from supplycore.utils.scope import assert_warehouse_scope
    assert_warehouse_scope(wh, frappe._("đối soát vị trí kệ"))  # UX-V31-D23-01: chỉ kho trong phạm vi
    return frappe.get_doc("Bin Location", bin_name).recompute_occupancy()


@frappe.whitelist()
def reconcile_all_bins(warehouse: str = None) -> dict:
    """UC-14 ngoại lệ: recompute tất cả Bin Location active."""
    from supplycore.utils.guards import require  # UX-R3-G4-07
    require({"SupplyCore Storekeeper", "Warehouse Officer", "SupplyCore Manager", "System Manager"}, 'đối soát vị trí kệ')
    filters = {"enabled": 1}
    if warehouse:
        filters["warehouse"] = warehouse
    from supplycore.utils.scope import allowed_warehouses  # UX-R3-G4-07: chỉ kho trong phạm vi
    allowed = allowed_warehouses()
    if allowed is not None:
        filters["warehouse"] = ["in", [w for w in allowed if not warehouse or w == warehouse] or ["__none__"]]
    names = frappe.get_all("Bin Location", filters=filters, pluck="name")
    count = 0
    for n in names:
        try:
            frappe.get_doc("Bin Location", n).recompute_occupancy()
            count += 1
        except Exception as e:
            frappe.log_error(message=f"bin={n}: {str(e)[:300]}",
                              title="UC-14 reconcile_all_bins")
    frappe.db.commit()
    return {"reconciled": count, "total": len(names)}


@frappe.whitelist()
def query_stock_position(item: str = None, warehouse: str = None,
                          bin_location: str = None, batch: str = None,
                          limit: int = 200) -> list:
    """UC-13 yêu cầu cốt lõi: biết hàng nào, lô nào, số lượng, ở bin nào.

    Group SC SLE theo (item, warehouse, bin_location, batch),
    HAVING qty > 0. Tất cả filter optional.

    Returns: list dict với keys
      item, item_name, uom, warehouse, bin_location, bin_code,
      batch, batch_id, expiry_date, qc_status, qty
    """
    _no_integration()  # UX-R8-G2-04
    where = ["sle.is_cancelled = 0"]
    params = {"lim": int(limit)}
    if item:
        where.append("sle.item = %(item)s"); params["item"] = item
    if warehouse:
        where.append("sle.warehouse = %(warehouse)s"); params["warehouse"] = warehouse
    if bin_location:  # UX-R8-G2-01
        where.append("""(sle.item, sle.warehouse, IFNULL(sle.batch, '')) IN (SELECT x.item, x.warehouse, IFNULL(x.batch, '')
            FROM `tabSC Stock Ledger Entry` x WHERE x.bin_location = %(bin)s AND x.is_cancelled = 0)""")
        params["bin"] = bin_location
    if batch:
        where.append("sle.batch = %(batch)s"); params["batch"] = batch
    # UX-D4-12: phạm vi kho + không lộ tồn sổ kho đang đếm mù
    from supplycore.utils.scope import warehouse_condition
    from supplycore.utils.stock_count import blind_condition
    extra = (warehouse_condition("sle.warehouse") + blind_condition("sle.warehouse"))[len(" AND "):]
    if extra:
        where.append(extra)

    sql = f"""
        SELECT sle.item, i.item_name, i.uom,
               sle.warehouse,
               sle.batch,
               COALESCE(b.batch_id, '') AS batch_id,
               b.expiry_date,
               COALESCE(b.qc_status, '') AS qc_status,
               SUM(sle.qty_change) AS qty
        FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Item` i ON i.name = sle.item
        LEFT JOIN `tabSC Batch` b ON b.name = sle.batch
        WHERE {' AND '.join(where)}
        GROUP BY sle.item, sle.warehouse, sle.batch
        HAVING qty > 0
        ORDER BY i.item_name, sle.warehouse, expiry_date
        LIMIT %(lim)s
    """
    # UX-R8-G2-01: SL theo ô = tồn ô (lot_bin_splits), không cộng thô sổ kho theo ô
    return [r for r in _by_bin(frappe.db.sql(sql, params, as_dict=True), bin_location) if flt(r.qty) > 1e-9][:int(limit)]
