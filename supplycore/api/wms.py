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
    from supplycore.utils.guards import deny_technical_stock
    deny_technical_stock()  # UX-R9-G2-03: tài khoản tích hợp không tra vật tư / ô kệ trong kho
    if not barcode:
        frappe.throw(_("Chưa có mã vạch để tra"))  # UX-R9-G2-08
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
        frappe.throw(_("Vật tư {0} không tồn tại").format(item_code))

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
    from supplycore.utils.guards import stock_hidden
    # UX-R9-G2-03: tích hợp → 403; kho ngoài phạm vi / đang đếm mù → không gợi ý ô
    if warehouse and stock_hidden(warehouse):
        return {"source": "none", "warehouse": warehouse, "bin_location": None}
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
        frappe.throw(_("Không tìm thấy vị trí kệ {0}").format(bin_location))
    bin_doc = frappe.get_doc("Bin Location", bin_location)
    from supplycore.utils.guards import stock_hidden
    if stock_hidden(bin_doc.warehouse):  # UX-R9-G2-03: tích hợp → 403; ngoài phạm vi / kho đang đếm mù → []
        return []
    return bin_doc.get_current_inventory()


# ---------------------------------------------------------------------------
# confirm_putaway — PDA xác nhận xếp kệ: chỉ gán vị trí cho tồn ĐÃ NHẬP (UX-R6-G2-03)
# ---------------------------------------------------------------------------
@frappe.whitelist()
def confirm_putaway(item_code: str, warehouse: str, qty: float,
                    bin_location: str = None, batch_no: str = None,
                    pda_session: str = None) -> dict:
    """PDA endpoint: xác nhận xếp kệ.

    UX-R6-G2-03: xếp kệ KHÔNG tạo phiếu nhập kho (trước đây lập "Material Receipt" → tồn tăng lần hai).
    Chỉ gán / đổi vị trí kệ (bin) cho các dòng sổ kho đã nhập của vật tư + lô ở kho này (như assign_bin).
    Hàng chưa có trong kho → báo nhận hàng / kiểm nhập trước.
    """
    from supplycore.utils.guards import require  # UX-R3-G4-07
    require({"SupplyCore Storekeeper", "Warehouse Officer", "SupplyCore Manager", "System Manager"}, _("xác nhận xếp kệ"))
    if flt(qty) <= 0:
        frappe.throw(_("Số lượng xếp kệ phải lớn hơn 0"))
    if not frappe.db.exists("SC Warehouse", warehouse):
        frappe.throw(_("Không tìm thấy kho {0}").format(warehouse))
    from supplycore.utils.scope import assert_warehouse_scope
    assert_warehouse_scope(warehouse, _("xếp kệ"))  # UX-R3-G4-07

    if not frappe.db.exists("SC Item", item_code):
        frappe.throw(_("Vật tư {0} không tồn tại trong danh mục").format(item_code))
    from supplycore.m4_wms.doctype.bin_location.bin_location import assert_whole_qty
    assert_whole_qty(item_code, qty, _("Số lượng xếp kệ"))  # UX-R9-G2-07: ĐVT nguyên (Đôi, Cái…) không nhận 2,5
    if not bin_location:
        frappe.throw(_("Thiếu thông tin: Vị trí kệ"))
    if not frappe.db.exists("Bin Location", bin_location):  # nhận cả mã ô kệ (bin_code)
        bin_location = frappe.db.get_value("Bin Location", {"bin_code": bin_location, "warehouse": warehouse}, "name") \
            or frappe.throw(_("Không tìm thấy vị trí kệ {0} trong {1}").format(bin_location, warehouse))
    # UX-V31-D21-02: gọi lại cùng gói PDA → trả lại kết quả lần trước, không xếp lại
    key = f"sc_pda_putaway:{pda_session}:{item_code}:{batch_no or ''}" if pda_session else None
    if key:
        prev = frappe.cache().get_value(key, expires=True)  # expires: không giữ None trong cache cục bộ của request
        if prev:
            return {**prev, "duplicate": True}

    stock = flt(frappe.db.sql("""SELECT SUM(qty_change) FROM `tabSC Stock Ledger Entry`
        WHERE item = %s AND warehouse = %s AND IFNULL(batch, '') = %s AND is_cancelled = 0""",
        (item_code, warehouse, batch_no or ""))[0][0])
    if stock <= 1e-9:
        frappe.throw(_("{0}{1} chưa có tồn ở {2} — xếp kệ chỉ đổi vị trí cho hàng đã nhập kho. "
                       "Nhận hàng (phiếu nhận hàng / kiểm nhập) trước rồi mới xếp kệ.").format(
            item_code, _(" lô {0}").format(batch_no) if batch_no else "", warehouse), title=_("Chưa nhận hàng"))
    if flt(qty) > stock + 1e-9:
        frappe.throw(_("Tồn {0}{1} ở {2} chỉ còn {3} — không xếp kệ {4} được.").format(
            item_code, _(" lô {0}").format(batch_no) if batch_no else "", warehouse, f"{stock:g}", f"{flt(qty):g}"),
            title=_("Vượt tồn"))
    # UX-R7-G2-01: không gán quá tồn còn lại — phần lô này đang ở ô đích cộng SL xếp thêm ≤ tồn của lô ở kho
    from supplycore.m4_wms.doctype.bin_location.bin_location import bin_group_qty
    here = flt(bin_group_qty(bin_location).get((item_code, batch_no or ""), 0))
    bcode = frappe.db.get_value("Bin Location", bin_location, "bin_code") or bin_location
    if here + flt(qty) > stock + 1e-9:
        if stock - here <= 1e-9:
            frappe.throw(_("Hàng này đã nằm ở vị trí {0} — không cần xếp lại.").format(bcode), title=_("Đã xếp kệ"))
        frappe.throw(_("Vị trí {0} đã có {1} của {2}{3}; tồn ở {4} chỉ còn {5} — chỉ xếp thêm tối đa {6}.").format(
            bcode, f"{here:g}", item_code, _(" lô {0}").format(batch_no) if batch_no else "", warehouse,
            f"{stock:g}", f"{stock - here:g}"), title=_("Vượt tồn"))
    # Dòng nhập (qty_change > 0) chưa ở vị trí đích — ưu tiên dòng chưa có vị trí, mới nhất trước
    rows = frappe.db.sql("""SELECT name, qty_change, bin_location FROM `tabSC Stock Ledger Entry`
        WHERE item = %s AND warehouse = %s AND IFNULL(batch, '') = %s AND is_cancelled = 0 AND qty_change > 0
          AND IFNULL(bin_location, '') != %s
        ORDER BY (IFNULL(bin_location, '') = '') DESC, posting_date DESC, creation DESC""",
        (item_code, warehouse, batch_no or "", bin_location), as_dict=True)
    # UX-R7-G2-01: xếp đúng SL quét — dòng cuối lớn hơn phần còn thiếu thì tách dòng sổ kho (tổng SL / giá trị không đổi)
    picked, total = [], 0.0
    for r in rows:
        need = flt(qty) - total
        if need <= 1e-9:
            break
        if flt(r.qty_change) > need + 1e-9:
            picked.append(_split_sle(r.name, need))
            total += need
        else:
            picked.append(r.name)
            total += flt(r.qty_change)
    if not picked:
        frappe.throw(_("Hàng này đã nằm ở vị trí {0} — không cần xếp lại.").format(bcode), title=_("Đã xếp kệ"))
    from supplycore.api.frontend import assign_bin
    assign_bin([{"sle_name": n, "bin_location": bin_location} for n in picked])
    res = {"bin_location": bin_location, "stock_ledger_entries": picked, "qty": total, "status": "Placed",
           "message": _("Đã xếp {0} dòng sổ kho (SL {1}) lên vị trí {2}").format(
               len(picked), __import__("supplycore.utils.printing", fromlist=["fmt_qty"]).fmt_qty(total),  # UX-R8-G2-07: 2,5
               frappe.db.get_value("Bin Location", bin_location, "bin_code") or bin_location)}
    if key:
        frappe.cache().set_value(key, res, expires_in_sec=86400)
    return res


def _split_sle(sle_name: str, qty: float) -> str:
    """UX-R7-G2-01: tách `qty` khỏi một dòng nhập thành dòng sổ kho mới (cùng chứng từ, cùng thời điểm, cùng ô cũ).

    Tổng SL / giá trị theo (vật tư, kho, lô) và theo chứng từ không đổi; hủy chứng từ vẫn đảo từng dòng.
    Trả về tên dòng mới (mang đúng `qty`) để gán ô kệ.
    """
    src = frappe.get_doc("SC Stock Ledger Entry", sle_name)
    qty, total = flt(qty), flt(src.qty_change)
    part_val = flt(flt(src.stock_value_difference) * qty / total, 2) if total else 0.0
    new = frappe.copy_doc(src)
    new.qty_change = qty
    new.stock_value_difference = part_val
    new.balance_qty = flt(src.balance_qty)  # dòng mới tạo sau → đứng sau dòng gốc trong sổ, mang số dư sau cùng
    new.stock_value = flt(src.stock_value)
    new.remarks = ((src.remarks or "") + " " + _("(tách {0} từ dòng {1} khi xếp kệ)").format(f"{qty:g}", sle_name)).strip()
    new.flags.allow_sle_edit = True
    new.insert(ignore_permissions=True)
    frappe.db.set_value("SC Stock Ledger Entry", sle_name, {
        "qty_change": total - qty,
        "stock_value_difference": flt(src.stock_value_difference) - part_val,
        "balance_qty": flt(src.balance_qty) - qty,
        "stock_value": (flt(src.balance_qty) - qty) * flt(src.valuation_rate),
    }, update_modified=False)
    # UX-R8-G3-04: tách nhiều lần → số dư lũy kế lưu ở các dòng tách sai (mỗi dòng mang số dư của dòng gốc lúc đó).
    # Tính lại lũy kế cho đúng (vật tư, kho, lô) theo thứ tự sổ (ngày, giờ, lúc tạo, tên).
    from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import _repost_balances
    _repost_balances(src.item, src.warehouse, src.batch or "")
    return new.name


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
