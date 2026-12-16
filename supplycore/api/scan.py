"""F22 — Quét mã GS1 / UDI khi nhận, cấp phát, kiểm kê.

parse(code) → {gtin, batch, expiry, mfg, serial, item, uom, conversion_factor, warnings, …}
- tìm vật tư theo GTIN (SC Item Barcode, mã vạch theo ĐVT của F08), mã nội bộ, mã vật tư, số lô (E5)
- lô đã có mà hạn khác hạn trên mã → chặn (E2); seri trùng → chặn (BR03); cấp phát lệch FEFO → chặn / cảnh báo (E4)
- mỗi lần quét ghi SC Scan Log (BR02)
link_gtin: gắn GTIN chưa biết vào vật tư (E1)
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, now

from supplycore.utils import settings
from supplycore.utils.barcode import gtin_variants, looks_gs1, parse_gs1

CONTEXTS = {"receipt", "issue", "count", "lookup"}
LINK_ROLES = {"System Manager", "SupplyCore Item Master"}


def _find_barcode(codes):
    """→ (item, uom, conversion_factor, supplier) theo mã vạch (bảng mã của vật tư, rồi mã vạch theo ĐVT — F08)."""
    if not codes:
        return None
    r = frappe.db.sql("""SELECT parent AS item, uom, supplier FROM `tabSC Item Barcode` WHERE barcode IN %s
        AND parenttype = 'SC Item' LIMIT 1""", (tuple(codes),), as_dict=True)
    if r:
        r = r[0]
        r.conversion_factor = _cf(r.item, r.uom)
        return r
    r = frappe.db.sql("""SELECT parent AS item, uom, conversion_factor FROM `tabSC Item UOM Conversion`
        WHERE barcode IN %s LIMIT 1""", (tuple(codes),), as_dict=True)
    if r:
        r = r[0]
        r.supplier = None
        r.conversion_factor = flt(r.conversion_factor) or 1
        return r
    return None


def _cf(item, uom):
    stock_uom = frappe.get_cached_value("SC Item", item, "uom")
    if not uom or uom == stock_uom:
        return 1.0
    return flt(frappe.db.get_value("SC Item UOM Conversion", {"parent": item, "uom": uom}, "conversion_factor")) or 1.0


def _batch(item, lot):
    """SC Batch theo số lô NCC (hoặc mã lô hệ thống)."""
    if not (item and lot):
        return None
    return frappe.db.get_value("SC Batch", {"item": item, "supplier_batch_no": lot}, ["name", "expiry_date", "blocked"],
                               as_dict=True, order_by="creation desc") or \
        frappe.db.get_value("SC Batch", {"item": item, "batch_id": lot}, ["name", "expiry_date", "blocked"], as_dict=True)


def _serial_used(item, serial, reference_doctype=None, reference_name=None):
    """BR03: seri đã nhận trên phiếu nhận khác còn hiệu lực (hoặc đã quét trên chính phiếu này)."""
    for lg in frappe.get_all("SC Scan Log", filters={"item": item, "serial_no": serial, "context": "receipt", "result": ["!=", "Lỗi"]},
                             fields=["reference_doctype", "reference_name"], limit=20):
        if not lg.reference_name:
            continue
        if lg.reference_doctype == reference_doctype and lg.reference_name == reference_name:
            return lg.reference_name
        ds = frappe.db.get_value(lg.reference_doctype, lg.reference_name, "docstatus") if lg.reference_doctype else None
        if ds is not None and ds != 2:
            return lg.reference_name
    return None


def _fefo(item, warehouse, batch):
    if not (item and warehouse):
        return None
    from supplycore.api.fefo import get_suggested_batches
    try:
        sug = get_suggested_batches(item, warehouse, 1).get("batches") or []
    except Exception:
        return None
    first = next((b for b in sug if flt(b.get("available_qty")) > 0), None)
    return first.get("batch_no") if first else None


def _log(res, code, context, reference_doctype, reference_name):
    try:
        frappe.get_doc({"doctype": "SC Scan Log", "scanned_at": now(), "user": frappe.session.user, "context": context or "lookup",
                        "result": res["result"], "reference_doctype": reference_doctype if reference_name else None,
                        "reference_name": reference_name, "raw_code": (code or "")[:500], "gtin": res.get("gtin"),
                        "item": res.get("item"), "batch_no": res.get("batch"), "expiry_date": res.get("expiry"),
                        "serial_no": res.get("serial"), "message": "; ".join(res.get("errors", []) + res.get("warnings", []))[:1000]
                        }).insert(ignore_permissions=True)
    except Exception:
        frappe.log_error(title="F22 scan log", message=frappe.get_traceback())


@frappe.whitelist()
def parse(code, context=None, reference_doctype=None, reference_name=None, warehouse=None, log=1):
    """Phân tích mã quét → thông tin điền phiếu. errors ≠ rỗng → không được thêm dòng."""
    if not code or not str(code).strip():
        frappe.throw(_("Mã quét rỗng"))
    code = str(code)
    context = context if context in CONTEXTS else "lookup"
    g = parse_gs1(code) if looks_gs1(code) else {}
    res = frappe._dict(raw=code, is_gs1=bool(g), gtin=g.get("gtin"), batch=g.get("batch"), serial=g.get("serial"),
                       expiry=g.get("expiry"), mfg=g.get("mfg"), warnings=list(g.get("warnings") or []), errors=[],
                       item=None, item_name=None, uom=None, stock_uom=None, conversion_factor=1.0, batch_name=None,
                       fefo_batch=None, fefo_violation=False, fefo_strict=False, unknown_gtin=False)
    hit = None
    if res.gtin:
        hit = _find_barcode(gtin_variants(res.gtin))
        if not hit:
            res.unknown_gtin = True  # E1
            res.can_link = can_link_gtin()  # UX-T02: chỉ hiện ô gắn mã cho người có quyền
            res.errors.append(_("GTIN {0} chưa gắn vật tư nào").format(res.gtin))
    else:  # E5: mã nội bộ / mã vật tư / số lô
        c = code.strip()
        hit = _find_barcode([c])
        if not hit and frappe.db.exists("SC Item", c):
            hit = frappe._dict(item=c, uom=None, conversion_factor=1.0, supplier=None)
        if not hit:
            b = frappe.db.get_value("SC Batch", c, ["item", "supplier_batch_no", "batch_id", "expiry_date", "manufacturing_date"],
                                    as_dict=True) or frappe.db.get_value(
                "SC Batch", {"barcode": c}, ["name", "item", "supplier_batch_no", "batch_id", "expiry_date", "manufacturing_date"],
                as_dict=True)
            if b:
                hit = frappe._dict(item=b.item, uom=None, conversion_factor=1.0, supplier=None)
                res.batch = b.supplier_batch_no or b.batch_id or c
                res.expiry, res.mfg = b.expiry_date, b.manufacturing_date
        if not hit:
            res.errors.append(_("Mã {0} không nhận dạng được").format(c))
    if hit:
        it = frappe.get_cached_value("SC Item", hit.item, ["item_name", "uom", "has_batch_no", "sc_serial_tracked", "disabled"], as_dict=True)
        res.update(item=hit.item, item_name=it.item_name, stock_uom=it.uom, uom=hit.uom or it.uom,
                   conversion_factor=flt(hit.conversion_factor) or 1.0, serial_tracked=cint(it.sc_serial_tracked),
                   has_batch=cint(it.has_batch_no))
        if it.disabled:
            res.warnings.append(_("Vật tư {0} đã ngừng sử dụng").format(hit.item))
        b = _batch(res.item, res.batch)
        if b:
            res.batch_name = b.name
            if res.expiry and b.expiry_date and getdate(b.expiry_date) != getdate(res.expiry):  # E2
                res.errors.append(_("Hạn dùng trên mã ({0}) khác hạn của lô {1} trong hệ thống ({2}) — kiểm tra lại").format(
                    getdate(res.expiry).strftime("%d/%m/%Y"), res.batch, getdate(b.expiry_date).strftime("%d/%m/%Y")))
            if not res.expiry:
                res.expiry = b.expiry_date
            if b.blocked:
                res.warnings.append(_("Lô {0} đang bị khóa").format(res.batch))
        elif res.batch and context in ("issue", "count"):
            res.warnings.append(_("Lô {0} chưa có trong hệ thống").format(res.batch))
        if res.has_batch and not res.batch and context == "receipt":
            res.warnings.append(_("Mã không có số lô — nhập lô tay"))
        if res.serial_tracked:
            if not res.serial and context == "receipt":
                res.errors.append(_("Vật tư quản lý seri — mã quét không có seri (21)"))
            elif res.serial and context == "receipt":
                dup = _serial_used(res.item, res.serial, reference_doctype, reference_name)
                if dup:  # BR03
                    res.errors.append(_("Seri {0} đã quét / nhận trên {1}").format(res.serial, dup))
        if context == "issue" and warehouse and res.batch_name:  # E4
            res.fefo_batch = _fefo(res.item, warehouse, res.batch_name)
            if res.fefo_batch and res.fefo_batch != res.batch_name:
                res.fefo_violation, res.fefo_strict = True, settings.fefo_strict()
                msg = _("Lô quét {0} không phải lô FEFO ({1})").format(res.batch_name, res.fefo_batch)
                (res.errors if res.fefo_strict else res.warnings).append(msg)
    res.result = "Lỗi" if res.errors else "Cảnh báo" if res.warnings else "OK"
    if cint(log):
        _log(res, code, context, reference_doctype, reference_name)
    for k in ("expiry", "mfg"):
        if res.get(k):
            res[k] = str(getdate(res[k]))
    return res


def can_link_gtin():
    roles = set(frappe.get_roles())
    if roles & LINK_ROLES:
        return True
    return bool(cint(settings.get("scan_storekeeper_link_gtin"))) and "SupplyCore Storekeeper" in roles


@frappe.whitelist(methods=["POST"])
def link_gtin(item, barcode, uom=None, supplier=None, barcode_type=None):
    """E1: gắn GTIN chưa biết vào vật tư (chuyên viên danh mục; thủ kho khi cấu hình cho phép)."""
    if not can_link_gtin():
        frappe.throw(_("Không có quyền gắn mã vạch cho vật tư"), frappe.PermissionError)
    code = (barcode or "").strip()
    if looks_gs1(code):
        code = parse_gs1(code).get("gtin") or code
    if not code:
        frappe.throw(_("Mã rỗng"))
    if _find_barcode(gtin_variants(code) if code.isdigit() else [code]):
        frappe.throw(_("Mã {0} đã gắn vật tư khác").format(code))
    doc = frappe.get_doc("SC Item", item)
    doc.append("barcodes", {"barcode": code, "uom": uom or doc.uom, "supplier": supplier,
                            "barcode_type": barcode_type or ("GTIN-14" if len(code) == 14 else "GTIN-13" if len(code) == 13
                                                             else "Mã nội bộ")})
    doc.flags.ignore_permissions = True
    doc.save()
    return code
