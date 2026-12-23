"""F08 — Chuẩn hóa dữ liệu vật tư: quy đổi nhiều cấp ĐVT, lô và hạn bắt buộc, điều kiện bảo quản.

- validate_item: bảng quy đổi (BR02, BR05), bắt buộc lô theo loại hàng (BR01)
- set_stock_qty: stock_qty = qty × hệ số trên dòng chứng từ (BR03)
- check_storage: vật tư vào vị trí/kho không đúng điều kiện bảo quản (BR04)
"""

import frappe
from frappe import _
from frappe.utils import flt, cint

from supplycore.utils.legal import default_item_type

MANAGER_ROLES = {"SupplyCore Manager", "System Manager", "Administrator"}


# ---------------------------------------------------------------------------
# Quy đổi ĐVT
# ---------------------------------------------------------------------------
def conversion_map(item) -> dict:
    """{uom: factor} của vật tư, gồm ĐVT gốc = 1."""
    key = f"supplycore:uomconv:{item}"
    m = frappe.cache.get_value(key)
    if m is None:
        base = frappe.db.get_value("SC Item", item, "uom")
        m = {base: 1.0} if base else {}
        for r in frappe.get_all("SC Item UOM Conversion", filters={"parent": item, "parenttype": "SC Item"},
                                fields=["uom", "conversion_factor"]):
            m[r.uom] = flt(r.conversion_factor) or 1.0
        frappe.cache.set_value(key, m, expires_in_sec=3600)
    return m


def factor(item, uom) -> float:
    if not item or not uom:
        return 1.0
    m = conversion_map(item)
    if uom in m:
        return m[uom]
    frappe.throw(_("ĐVT {0} chưa khai báo quy đổi cho vật tư {1}").format(uom, item), title=_("Thiếu quy đổi ĐVT"))


def conversion_text(base, rows) -> str:
    """"1 Thùng = 10 Hộp = 1.000 Cái" — xếp theo hệ số giảm dần."""
    pairs = sorted({(r.uom, flt(r.conversion_factor)) for r in rows if r.uom and r.uom != base}, key=lambda p: -p[1])
    if not pairs:
        return ""
    top_uom, top_f = pairs[0]
    parts = [f"1 {top_uom}"] + [f"{_fmt(top_f / f)} {u}" for u, f in pairs[1:]] + [f"{_fmt(top_f)} {base}"]
    return " = ".join(parts)


def _fmt(v):
    v = round(v, 3)
    s = f"{v:,.3f}".rstrip("0").rstrip(".")
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def has_transactions(item) -> bool:
    return bool(item and frappe.db.exists("SC Stock Ledger Entry", {"item": item}))


def validate_item(doc, method=None):
    rows = doc.get("uom_conversions") or []
    base = doc.uom
    # BR05 (tương thích): chưa có bảng thì sinh từ buy_uom / use_uom / uom_conversion_factor
    if not rows and base:
        doc.append("uom_conversions", {"uom": base, "conversion_factor": 1, "is_default_purchase": 1, "is_default_issue": 1})
        if doc.buy_uom and doc.buy_uom != base and flt(doc.uom_conversion_factor) > 0:
            doc.uom_conversions[0].is_default_purchase = 0
            doc.append("uom_conversions", {"uom": doc.buy_uom, "conversion_factor": flt(doc.uom_conversion_factor),
                                           "is_default_purchase": 1})
        rows = doc.uom_conversions
    if base and not any(r.uom == base for r in rows):
        doc.append("uom_conversions", {"uom": base, "conversion_factor": 1})
    seen = set()
    for r in rows:
        if r.uom in seen:
            frappe.throw(_("ĐVT {0} lặp trong bảng quy đổi").format(r.uom))
        seen.add(r.uom)
        if flt(r.conversion_factor) <= 0:
            frappe.throw(_("Dòng {0}: hệ số quy đổi phải lớn hơn 0").format(r.idx))
        if r.uom == base and flt(r.conversion_factor) != 1:
            frappe.throw(_("ĐVT gốc {0} phải có hệ số 1").format(base))
        if r.barcode:
            r.barcode = r.barcode.strip()
            dup = frappe.db.sql("""SELECT parent FROM `tabSC Item UOM Conversion` WHERE barcode=%s AND parent!=%s
                UNION SELECT parent FROM `tabSC Item Barcode` WHERE barcode=%s AND parent!=%s LIMIT 1""",
                                (r.barcode, doc.name or "", r.barcode, doc.name or ""))
            if dup or sum(1 for x in rows if x.barcode == r.barcode) > 1:
                frappe.throw(_("Mã vạch {0} đã dùng cho vật tư {1}").format(r.barcode, dup[0][0] if dup else doc.name))
    for flag, label in (("is_default_purchase", _("ĐVT mua mặc định")), ("is_default_issue", _("ĐVT cấp phát mặc định"))):
        marked = [r for r in rows if r.get(flag)]
        if not marked:
            next(r for r in rows if r.uom == base).set(flag, 1)
        elif len(marked) > 1:
            frappe.throw(_("Chỉ được một {0}").format(label))
    # BR02: đã có giao dịch thì không sửa / xóa dòng quy đổi
    if not doc.is_new() and has_transactions(doc.name):
        before = doc.get_doc_before_save()
        old = {r.uom: flt(r.conversion_factor) for r in (before.get("uom_conversions") or [])} if before else {}
        new = {r.uom: flt(r.conversion_factor) for r in rows}
        changed = [u for u, f in old.items() if u not in new or abs(new[u] - f) > 1e-9]
        if changed and old:
            frappe.throw(_("Vật tư đã có giao dịch kho: không sửa hoặc xóa quy đổi của {0}. Muốn đổi thì thêm ĐVT mới.")
                         .format(", ".join(changed)), title=_("F08-BR02"))
        if before and before.uom != doc.uom:
            frappe.throw(_("Vật tư đã có giao dịch kho: không đổi ĐVT gốc"), title=_("F08-BR02"))
    # Đồng bộ trường cũ (ẩn) cho code đang dùng buy_uom / use_uom / uom_conversion_factor
    pur = next(r for r in rows if r.is_default_purchase)
    iss = next(r for r in rows if r.is_default_issue)
    doc.buy_uom, doc.uom_conversion_factor = pur.uom, flt(pur.conversion_factor)
    doc.use_uom = iss.uom
    doc.uom_conversion_text = conversion_text(base, rows)
    frappe.cache.delete_value(f"supplycore:uomconv:{doc.name}")
    _validate_batch(doc)


def _validate_batch(doc):
    """BR01: loại hàng ≠ Vật tư khác → bắt buộc quản lý lô, trừ ngoại lệ do Quản lý bật kèm lý do."""
    item_type = doc.get("item_type") or default_item_type(doc.item_group) or "Vật tư khác"
    if doc.no_batch_exception:
        if not (doc.no_batch_reason or "").strip():
            frappe.throw(_("Nhập lý do không quản lý lô"))
        before = None if doc.is_new() else doc.get_doc_before_save()
        if (not before or not before.no_batch_exception) and not (MANAGER_ROLES & set(frappe.get_roles())):
            frappe.throw(_("Chỉ Quản lý được bật ngoại lệ không quản lý lô"), frappe.PermissionError)
        return
    if item_type != "Vật tư khác" and cint(doc.get("is_stock_item", 1)) and not doc.has_batch_no:
        doc.has_batch_no = 1
        frappe.msgprint(_("Vật tư loại {0} bắt buộc quản lý lô và hạn dùng — đã bật Có quản lý lô").format(item_type),
                        indicator="blue", alert=True)


def validate_batch_doc(doc, method=None):
    """SC Batch: vật tư quản lý lô thuộc loại khác "Vật tư khác" phải có hạn dùng (BR01)."""
    if doc.get("expiry_date") or not doc.get("item"):
        return
    it = frappe.db.get_value("SC Item", doc.item, ["item_type", "has_batch_no", "no_batch_exception"], as_dict=True)
    if it and it.has_batch_no and not it.no_batch_exception and (it.item_type or "Vật tư khác") != "Vật tư khác":
        frappe.throw(_("Lô của vật tư {0} ({1}) bắt buộc có hạn dùng").format(doc.item, it.item_type),
                     title=_("Thiếu hạn dùng (F08-BR01)"))


# ---------------------------------------------------------------------------
# BR03: stock_qty trên dòng chứng từ
# ---------------------------------------------------------------------------
def check_item_links(doc, title=None):
    """UX-R7-G1-03: trên v16 Document._validate_links chạy TRƯỚC before_validate → câu lõi "Không thể tìm thấy Hàng #1: Mã VT: …".
    Controller gọi hàm này trong _validate_links (trước super) để báo câu riêng "Dòng {n}: vật tư … không tồn tại trong danh mục".
    Chạy được cả v15 (ở đó thứ tự khác nhưng câu báo vẫn là câu riêng)."""
    if doc.flags.ignore_links:
        return
    for tf in doc.meta.get_table_fields():
        for row in doc.get(tf.fieldname) or []:
            for f in ("item", "item_code"):
                df = row.meta.get_field(f)
                v = row.get(f)
                if v and df and df.fieldtype == "Link" and df.options == "SC Item" and not frappe.db.exists("SC Item", v):
                    frappe.throw(_("Dòng {0}: vật tư {1} không tồn tại trong danh mục").format(row.idx, v),
                                 title=title or _("Sai mã vật tư"))


def set_stock_qty(doc, method=None):
    for row in doc.get("items") or []:
        item = row.get("item") or row.get("item_code")
        if not item or not row.meta.has_field("stock_qty"):
            continue
        if not frappe.db.exists("SC Item", item):  # UX-M23-L1: báo đúng lỗi trước khi kiểm quy đổi ĐVT
            frappe.throw(_("Dòng {0}: vật tư {1} không tồn tại trong danh mục").format(row.idx, item))
        uom = row.get("uom") or frappe.db.get_value("SC Item", item, "uom")
        row.uom = uom
        row.conversion_factor = factor(item, uom)
        row.stock_qty = flt(row.qty) * flt(row.conversion_factor)


def stock_qty(row) -> float:
    """Số lượng theo ĐVT gốc của dòng (dòng cũ chưa có stock_qty → qty)."""
    return flt(row.get("stock_qty")) if row.get("stock_qty") else flt(row.get("qty"))


def base_rate(row, rate_field="rate") -> float:
    return flt(row.get(rate_field)) / (flt(row.get("conversion_factor")) or 1)


def safe_factor(item, uom) -> float:
    """HDND-A-05: như factor() nhưng ĐVT chưa khai quy đổi → 1 (dùng khi quy đổi giá / SL giữa hai chứng từ)."""
    if not item or not uom:
        return 1.0
    return flt(conversion_map(item).get(uom)) or 1.0


def rate_in_uom(item, rate, from_uom, to_uom) -> float:
    """HDND-A-05: đơn giá theo from_uom → đơn giá theo to_uom (750 đ/Cái → 75.000 đ/Hộp khi Hộp = 100 Cái)."""
    if not from_uom or not to_uom or from_uom == to_uom:
        return flt(rate)
    return flt(flt(rate) / safe_factor(item, from_uom) * safe_factor(item, to_uom), 6)


# ---------------------------------------------------------------------------
# BR04: điều kiện bảo quản
# ---------------------------------------------------------------------------
def _cond(name):
    return frappe.get_cached_doc("SC Storage Condition", name) if name else None


def location_condition(warehouse=None, bin_location=None):
    c = frappe.db.get_value("Bin Location", bin_location, "storage_condition") if bin_location else None
    if not c and warehouse:
        wh = warehouse
        seen = set()
        while wh and wh not in seen and not c:  # kho con kế thừa điều kiện kho cha
            seen.add(wh)
            c, wh = frappe.db.get_value("SC Warehouse", wh, ["storage_condition", "parent_warehouse"]) or (None, None)
    return c


def storage_problem(item, warehouse=None, bin_location=None):
    """→ (level, message): level 'block' | 'warn' | None."""
    ic = frappe.db.get_value("SC Item", item, "storage_condition")
    if not ic:
        return None, ""
    lc = location_condition(warehouse, bin_location)
    where = bin_location or warehouse
    item_c = _cond(ic)
    if not lc:
        if item_c.cold_chain:
            return "block", _("{0} cần bảo quản {1} (dây chuyền lạnh) nhưng {2} chưa khai báo điều kiện bảo quản").format(
                item, ic, where)
        return None, ""
    if lc == ic:
        return None, ""
    loc_c = _cond(lc)
    if item_c.cold_chain and not loc_c.cold_chain:
        return "block", _("{0} cần bảo quản {1} (dây chuyền lạnh), {2} là {3}").format(item, ic, where, lc)
    lo_ok = item_c.temp_min is None or (loc_c.temp_min is not None and flt(loc_c.temp_min) >= flt(item_c.temp_min))
    hi_ok = item_c.temp_max is None or (loc_c.temp_max is not None and flt(loc_c.temp_max) <= flt(item_c.temp_max))
    if not (lo_ok and hi_ok) or (item_c.protect_from_light and not loc_c.protect_from_light):
        return "warn", _("{0} cần {1}, {2} là {3}").format(item, ic, where, lc)
    return None, ""


def check_storage(rows, title=_("Sai điều kiện bảo quản (F08-BR04)")):
    """rows: [(idx, item, warehouse, bin)]. Chặn lỗi dây chuyền lạnh, cảnh báo phần còn lại."""
    blocks, warns = [], []
    for idx, item, wh, bin_ in rows:
        if not item or not (wh or bin_):
            continue
        lvl, msg = storage_problem(item, wh, bin_)
        if lvl == "block":
            blocks.append(_("Dòng {0}: {1}").format(idx, msg))
        elif lvl == "warn":
            warns.append(_("Dòng {0}: {1}").format(idx, msg))
    if blocks:
        frappe.throw("<br>".join(blocks), title=title)
    if warns:
        frappe.msgprint("<br>".join(warns), title=title, indicator="orange")


def check_doc_storage(doc, method=None):
    """Phiếu nhập: vị trí đích; Stock Entry nhập/chuyển: kho/vị trí đích."""
    if doc.docstatus != 0:
        return
    if doc.doctype == "SC Purchase Receipt":
        rows = [(r.idx, r.item, r.warehouse or doc.to_warehouse, r.target_bin) for r in doc.items]
    else:
        if not doc.get("to_warehouse") and not any(r.get("target_bin") for r in doc.items):
            return
        rows = [(r.idx, r.item, doc.to_warehouse, r.get("target_bin")) for r in doc.items]
    check_storage(rows)


def sync_bins_from_condition(condition):
    """Bin Location gắn điều kiện → đồng bộ temperature_controlled, min/max."""
    c = _cond(condition) if frappe.db.exists("SC Storage Condition", condition) else None
    if not c:
        return
    for b in frappe.get_all("Bin Location", filters={"storage_condition": condition}, pluck="name"):
        frappe.db.set_value("Bin Location", b, {"temperature_controlled": 1 if (c.temp_min is not None or c.temp_max is not None) else 0,
                                                "min_temperature": c.temp_min, "max_temperature": c.temp_max})


def bin_validate(doc, method=None):
    if doc.get("storage_condition") and doc.has_value_changed("storage_condition"):
        c = _cond(doc.storage_condition)
        doc.temperature_controlled = 1 if (c.temp_min is not None or c.temp_max is not None) else 0
        doc.min_temperature, doc.max_temperature = c.temp_min, c.temp_max


# ---------------------------------------------------------------------------
# Rà soát danh mục (M0)
# ---------------------------------------------------------------------------
@frappe.whitelist()
def review():
    if not frappe.has_permission("SC Item", "read"):
        frappe.throw(_("Không có quyền"), frappe.PermissionError)
    from supplycore.utils.legal import missing_report

    items = frappe.get_all("SC Item", filters={"disabled": 0}, limit_page_length=0,
                           fields=["name", "item_name", "item_group", "item_type", "has_batch_no", "no_batch_exception",
                                   "storage_condition", "uom", "is_stock_item", "has_bhyt", "common_code", "bhyt_name",
                                   "bhyt_code"])
    no_batch = [i for i in items if (i.item_type or "Vật tư khác") != "Vật tư khác" and not i.has_batch_no
                and not i.no_batch_exception and cint(i.is_stock_item)]
    no_storage = [i for i in items if not i.storage_condition and (i.item_type or "Vật tư khác") != "Vật tư khác"]
    no_group = [i for i in items if not i.item_group]
    # UX-V13-05: vật tư thanh toán BHYT thiếu mã dùng chung / tên BHYT (V12-01) — chỉ khi bệnh viện dùng BHYT
    from supplycore.utils import settings
    no_bhyt = [] if not settings.has_bhyt() else [
        dict(item=i.name, item_name=i.item_name, item_group=i.item_group, item_type=i.item_type,
             missing=", ".join(lbl for f, lbl in (("bhyt_code", _("Mã BHYT")), ("common_code", _("Mã dùng chung")),
                                                    ("bhyt_name", _("Tên BHYT"))) if not i.get(f)))
        for i in items if cint(i.has_bhyt) and not (i.common_code and i.bhyt_name and i.bhyt_code)]
    uoms = frappe.get_all("SC UOM", pluck="name")
    norm = {}
    for u in uoms:
        norm.setdefault(u.strip().lower(), []).append(u)
    dup_uoms = [{"key": k, "uoms": ", ".join(v)} for k, v in norm.items() if len(v) > 1]
    dup_barcodes = frappe.db.sql("""SELECT barcode, GROUP_CONCAT(DISTINCT parent) items, COUNT(DISTINCT parent) n FROM (
            SELECT barcode, parent FROM `tabSC Item UOM Conversion` WHERE IFNULL(barcode,'')!=''
            UNION ALL SELECT barcode, parent FROM `tabSC Item Barcode` WHERE IFNULL(barcode,'')!='') x
        GROUP BY barcode HAVING n > 1""", as_dict=True)
    slim = lambda rows: [{"item": i.name, "item_name": i.item_name, "item_group": i.item_group, "item_type": i.item_type}
                         for i in rows]
    return {"no_batch": slim(no_batch), "no_storage": slim(no_storage), "no_group": slim(no_group),
            "dup_uoms": dup_uoms, "dup_barcodes": dup_barcodes, "missing_legal": missing_report(), "missing_bhyt": no_bhyt,
            "total_items": len(items)}


@frappe.whitelist()
def review_xlsx():
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font

    data = review()
    sheets = [("Thiếu lô", "no_batch"), ("Thiếu bảo quản", "no_storage"), ("Thiếu nhóm", "no_group"),
              ("Thiếu pháp lý", "missing_legal"), ("BHYT thiếu mã", "missing_bhyt"), ("ĐVT trùng", "dup_uoms"), ("Mã vạch trùng", "dup_barcodes")]
    wb = Workbook()
    wb.remove(wb.active)
    for title, key in sheets:
        ws = wb.create_sheet(title)
        rows = data[key]
        cols = list(rows[0].keys()) if rows else ["item", "item_name"]
        ws.append(cols)
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append([r.get(c) for c in cols])
    from supplycore.utils.safe_export import harden_wb
    harden_wb(wb)  # UX-V31-D19-01
    buf = BytesIO()
    wb.save(buf)
    frappe.local.response.filename = "ra-soat-danh-muc.xlsx"
    frappe.local.response.filecontent = buf.getvalue()
    frappe.local.response.type = "binary"
