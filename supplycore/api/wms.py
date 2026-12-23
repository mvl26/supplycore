"""WMS / PDA REST endpoints (M4) — used bởi mobile app + barcode scanner."""

import frappe
from frappe import _
from frappe.utils import flt, today


# ---------------------------------------------------------------------------
# scan_barcode — resolve barcode → Item / Batch / Bin Location
# ---------------------------------------------------------------------------
@frappe.whitelist()
def scan_barcode(barcode: str, context: str = None):
    """Trả thông tin entity theo barcode quét được.

    Thứ tự lookup:
    1. Item Barcode (tabItem Barcode)
    2. Item.name trực tiếp
    3. Batch.name (số lô)
    4. Bin Location (theo barcode hoặc name)

    Args:
        barcode: chuỗi barcode quét được
        context: 'receipt' / 'issue' / 'transfer' / 'count' (optional, ảnh hưởng suggestion)
    """
    if not barcode:
        frappe.throw(_("barcode không được rỗng"))
    barcode = barcode.strip()

    # 0. F22: mã GS1 (GTIN + lô + hạn + seri)
    from supplycore.utils.barcode import looks_gs1
    if looks_gs1(barcode):
        from supplycore.api.scan import parse
        r = parse(barcode, context={"receipt": "receipt", "issue": "issue", "count": "count"}.get(context, "lookup"))
        if not r.item:
            frappe.throw("; ".join(r.errors) or _("Mã GS1 không nhận dạng được"), title="SC-WMS-404")
        resp = _build_item_response(r.item, context)
        resp.update({"gs1": True, "gtin": r.gtin, "batch_no": r.batch_name or r.batch, "supplier_batch_no": r.batch,
                     "expiry_date": r.expiry, "manufacturing_date": r.mfg, "serial_no": r.serial, "scan_uom": r.uom,
                     "conversion_factor": r.conversion_factor, "warnings": r.warnings + r.errors})
        return resp

    # 1. SC Item Barcode (multi-barcode per item)
    item_via_barcode = frappe.db.get_value("SC Item Barcode", {"barcode": barcode}, "parent")
    if item_via_barcode:
        return _build_item_response(item_via_barcode, context)

    # 2. SC Item code trực tiếp
    if frappe.db.exists("SC Item", barcode):
        return _build_item_response(barcode, context)

    # 3. SC Batch
    if frappe.db.exists("SC Batch", barcode):
        batch = frappe.db.get_value("SC Batch", barcode,
                                     ["name", "item", "expiry_date", "manufacturing_date"],
                                     as_dict=True)
        item_info = _build_item_response(batch.item, context)
        return {
            "type": "batch",
            "batch_no": batch.name,
            "item_code": batch.item,
            "expiry_date": str(batch.expiry_date) if batch.expiry_date else None,
            "manufacturing_date": str(batch.manufacturing_date) if batch.manufacturing_date else None,
            "item": item_info,
        }

    # 4. Bin Location: by barcode field hoặc by name
    bin_via_barcode = frappe.db.get_value("Bin Location", {"barcode": barcode}, "name")
    bin_loc_name = bin_via_barcode or (barcode if frappe.db.exists("Bin Location", barcode) else None)
    if bin_loc_name:
        bin_doc = frappe.get_doc("Bin Location", bin_loc_name)
        return {
            "type": "bin",
            "bin_location": bin_doc.name,
            "bin_code": bin_doc.bin_code,
            "warehouse": bin_doc.warehouse,
            "is_quarantine": bool(bin_doc.is_quarantine),
        }

    frappe.throw(_("Barcode {0} không nhận dạng được").format(barcode), title="SC-WMS-404")


def _build_item_response(item_code: str, context: str = None) -> dict:
    item = frappe.db.get_value("SC Item", item_code,
                                ["name", "item_name", "uom", "has_batch_no",
                                 "is_stock_item", "default_bin_location",
                                 "inspection_required_before_purchase"],
                                as_dict=True)
    if not item:
        frappe.throw(_("Item {0} không tồn tại").format(item_code))

    response = {
        "type": "item",
        "item_code": item.name,
        "item_name": item.item_name,
        "uom": item.uom,
        "has_batch": bool(item.has_batch_no),
        "is_stock_item": bool(item.is_stock_item),
        "qc_required": bool(item.inspection_required_before_purchase),
    }
    if item.default_bin_location:
        bin_doc = frappe.db.get_value("Bin Location", item.default_bin_location,
                                       ["name", "bin_code", "warehouse"], as_dict=True)
        if bin_doc:
            response["suggested_bin"] = bin_doc
    return response


# ---------------------------------------------------------------------------
# lookup_bin_for_item — gợi ý bin để putaway
# ---------------------------------------------------------------------------
@frappe.whitelist()
def lookup_bin_for_item(item_code: str, warehouse: str = None) -> dict:
    """Gợi ý bin theo thứ tự: Item.default → Putaway Rule → bin trống đầu tiên trong warehouse."""
    # 1. Item default
    default_bin = frappe.db.get_value("SC Item", item_code, "default_bin_location")
    if default_bin and frappe.db.exists("Bin Location", default_bin):
        bin_info = frappe.db.get_value("Bin Location", default_bin,
                                        ["name", "bin_code", "warehouse"], as_dict=True)
        from supplycore.utils.chemical import bin_ok
        if (not warehouse or bin_info.warehouse == warehouse) and bin_ok(item_code, bin_info.name):
            return {"source": "item_default", "bin_location": bin_info.name,
                    "warehouse": bin_info.warehouse, "bin_code": bin_info.bin_code}

    # 2. Bin enabled đầu tiên trong warehouse
    if warehouse:
        from supplycore.utils.chemical import bin_ok  # F37-AC02: bỏ Bin chứa hóa chất tương kỵ
        bin_first = next((b for b in frappe.get_all("Bin Location", filters={"warehouse": warehouse, "enabled": 1, "is_quarantine": 0},
                                                    fields=["name", "bin_code"], order_by="bin_code")
                          if bin_ok(item_code, b.name)), None)
        if bin_first:
            return {"source": "first_available", "bin_location": bin_first.name,
                    "warehouse": warehouse, "bin_code": bin_first.bin_code}

    return {"source": "none", "warehouse": warehouse, "bin_location": None}


# ---------------------------------------------------------------------------
# get_bin_inventory — list items hiện ở bin
# ---------------------------------------------------------------------------
@frappe.whitelist()
def get_bin_inventory(bin_location: str) -> list:
    if not frappe.db.exists("Bin Location", bin_location):
        frappe.throw(_("Bin Location {0} không tồn tại").format(bin_location))
    bin_doc = frappe.get_doc("Bin Location", bin_location)
    return bin_doc.get_current_inventory()


# ---------------------------------------------------------------------------
# confirm_putaway — tạo Stock Entry Material Receipt từ PDA
# ---------------------------------------------------------------------------
@frappe.whitelist()
def confirm_putaway(item_code: str, warehouse: str, qty: float,
                    bin_location: str = None, batch_no: str = None,
                    pda_session: str = None) -> dict:
    """PDA endpoint: xác nhận putaway, tạo SC Stock Entry draft."""
    from supplycore.utils.guards import require  # UX-R3-G4-07
    require({"SupplyCore Storekeeper", "Warehouse Officer", "SupplyCore Manager", "System Manager"}, 'xác nhận xếp kệ')
    if flt(qty) <= 0:
        frappe.throw(_("qty phải > 0"))
    if not frappe.db.exists("SC Warehouse", warehouse):
        frappe.throw(_("Warehouse {0} không tồn tại").format(warehouse))
    from supplycore.utils.scope import assert_warehouse_scope
    assert_warehouse_scope(warehouse, _("xếp kệ"))  # UX-R3-G4-07

    if not frappe.db.exists("SC Item", item_code):
        frappe.throw(_("Vật tư {0} không tồn tại trong danh mục").format(item_code))
    # UX-V31-D21-02: chống ghi trùng theo pda_session (gọi lại cùng gói → trả phiếu đã lập)
    if pda_session:
        frappe.db.sql("SELECT name FROM `tabSC Warehouse` WHERE name = %s FOR UPDATE", (warehouse,))
        dup = frappe.db.sql("""SELECT se.name FROM `tabSC Stock Entry` se
            JOIN `tabSC Stock Entry Item` it ON it.parent = se.name
            WHERE se.pda_session_id = %s AND se.docstatus < 2 AND it.item = %s
              AND IFNULL(it.batch, '') = %s LIMIT 1""", (pda_session, item_code, batch_no or ""))
        if dup:
            return {"stock_entry": dup[0][0], "status": "Draft", "duplicate": True}
    # UX-V31-D21-02: đơn giá lấy từ lô (giá nhập gần nhất của lô) hoặc giá vốn gần nhất của vật tư
    rate = _putaway_rate(item_code, batch_no)
    if rate <= 0:
        frappe.throw(_("Chưa xác định được đơn giá cho {0}{1} — lập phiếu nhập từ phiếu nhận hàng thay vì xếp kệ trực tiếp").format(
            item_code, f" lô {batch_no}" if batch_no else ""))
    item_uom = frappe.db.get_value("SC Item", item_code, "uom")
    se = frappe.new_doc("SC Stock Entry")
    se.entry_type = "Material Receipt"
    se.posting_date = today()
    se.to_warehouse = warehouse
    se.pda_session_id = pda_session
    se.append("items", {
        "item": item_code,
        "qty": flt(qty),
        "uom": item_uom,
        "batch": batch_no,
        "target_bin": bin_location,
        "valuation_rate": rate,
    })
    se.insert()  # UX-V31-D21-02: không ignore_permissions — quyền tạo phiếu kho theo DocPerm của người gọi
    return {"stock_entry": se.name, "status": "Draft"}


def _putaway_rate(item_code, batch_no=None):
    """UX-V31-D21-02: đơn giá cho phiếu xếp kệ PDA — lô trước, rồi vật tư."""
    q = """SELECT valuation_rate FROM `tabSC Stock Ledger Entry`
           WHERE item = %s AND is_cancelled = 0 AND valuation_rate > 0 {extra}
           ORDER BY posting_date DESC, creation DESC LIMIT 1"""
    if batch_no:
        v = frappe.db.sql(q.format(extra="AND batch = %s"), (item_code, batch_no))
        if v:
            return flt(v[0][0])
    v = frappe.db.sql(q.format(extra=""), (item_code,))
    return flt(v[0][0]) if v else 0.0


# ---------------------------------------------------------------------------
# search — tìm vật tư/bin theo keyword (cho PDA quick search)
# ---------------------------------------------------------------------------
@frappe.whitelist()
def quick_search(keyword: str, entity_type: str = "item", limit: int = 10) -> list:
    """Search Item / Bin Location theo prefix keyword."""
    keyword = (keyword or "").strip()
    if len(keyword) < 2:
        return []

    if entity_type == "item":
        return frappe.db.sql("""
            SELECT name AS item_code, item_name, uom
            FROM `tabSC Item`
            WHERE disabled = 0 AND is_stock_item = 1
              AND (name LIKE %(kw)s OR item_name LIKE %(kw)s)
            LIMIT %(limit)s
        """, {"kw": f"%{keyword}%", "limit": limit}, as_dict=True)

    if entity_type == "bin":
        return frappe.db.sql("""
            SELECT name AS bin_location, bin_code, warehouse
            FROM `tabBin Location`
            WHERE enabled = 1
              AND (bin_code LIKE %(kw)s OR name LIKE %(kw)s)
            LIMIT %(limit)s
        """, {"kw": f"%{keyword}%", "limit": limit}, as_dict=True)

    return []
