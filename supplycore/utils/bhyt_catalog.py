"""F07 — Mã dùng chung và danh mục BHYT (QĐ 7603/QĐ-BYT; TT 04/2017 sửa bởi TT 24/2025; CV 2046/BHXH-TTKS).

SupplyCore không gửi lên cổng BHXH: chỉ kiểm tra mã, xuất danh mục 04/DM, 06/DM (Excel) và trả JSON cho HIS.
Quy tắc định dạng mã nằm trong SC Code Format Rule (dữ liệu), không viết cứng trong code.
"""

import re

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, nowdate, now

from supplycore.utils import settings

LIST_TYPES = {"04": "04/DM (TBYT dùng trong thanh toán)", "06": "06/DM (TBYT dùng cho DVKT)"}
BHYT_FIELDS = ("has_bhyt", "bhyt_code", "common_code", "bhyt_name", "bhyt_list_type", "bhyt_effective_from")

# Thứ tự cột file xuất. Đối chiếu với biểu mẫu danh mục của Sở Y tế / BHXH tỉnh trước khi gửi; sửa ở đây là đủ
# (mỗi cột: tiêu đề, khóa trong dòng dữ liệu).
COLUMNS = [
    ("STT", "stt"), ("MA_VAT_TU", "common_code"), ("NHOM_VAT_TU", "bhyt_group"), ("TEN_VAT_TU", "bhyt_name"),
    ("MA_HIEU", "item"), ("TEN_THUONG_MAI", "brand_name"), ("QUY_CACH", "specification"),
    ("HANG_SX", "manufacturer"), ("NUOC_SX", "country_of_origin"), ("DON_VI_TINH", "uom"),
    ("SO_LUU_HANH", "registration_no"), ("DON_GIA_THAU", "contract_price"), ("GIA_TRAN_BH", "ceiling_price"),
    ("TYLE_TT_BH", "payment_rate"), ("DIEU_KIEN_TT", "payment_condition"), ("NHA_THAU", "supplier_name"),
    ("SO_QD_TRUNG_THAU", "award_decision_no"), ("NGAY_QD_TRUNG_THAU", "award_decision_date"),
    ("SO_HOP_DONG", "contract_number"), ("TU_NGAY", "effective_from"),
]


# ---------------------------------------------------------------------------
# Quy tắc định dạng
# ---------------------------------------------------------------------------
def active_rules(code_field, on_date=None):
    d = getdate(on_date or nowdate())
    rules = frappe.cache.get_value("supplycore:code_rules")
    if rules is None:
        rules = frappe.get_all("SC Code Format Rule", filters={"enabled": 1},
                               fields=["name", "code_field", "regex", "effective_from", "effective_to", "description"])
        frappe.cache.set_value("supplycore:code_rules", rules, expires_in_sec=3600)
    return [r for r in rules if r["code_field"] == code_field
            and (not r.get("effective_from") or getdate(r["effective_from"]) <= d)
            and (not r.get("effective_to") or getdate(r["effective_to"]) >= d)]


def check_format(code_field, value, on_date=None):
    """→ (ok, message). Không có quy tắc nào hiệu lực thì coi là hợp lệ (chưa cấu hình)."""
    rules = active_rules(code_field, on_date)
    if not value or not rules:
        return True, ""
    for r in rules:
        try:
            if re.fullmatch(r["regex"], value.strip()):
                return True, ""
        except re.error:
            continue
    # UX-V12-03: hiện dạng dễ đọc (Nxx.xx.xxx…) thay cho biểu thức chính quy
    return False, _("Mã {0} không đúng định dạng. Dạng đúng: {1}").format(
        value, "; ".join(f"{pattern_text(r['regex'])} (quy tắc {r['name']})" for r in rules))


def pattern_text(regex):
    """N\\d{2}\\.\\d{2} → Nxx.xx; biểu thức phức tạp hơn thì giữ nguyên."""
    s = (regex or "").strip().lstrip("^").rstrip("$")
    s = re.sub(r"\\d\{(\d+)\}", lambda m: "x" * int(m.group(1)), s)
    s = re.sub(r"\\d\{(\d+),(\d*)\}", lambda m: "x" * int(m.group(1)) + "…", s)
    s = s.replace("\\d+", "x…").replace("\\d", "x").replace("\\.", ".").replace("\\-", "-")
    return regex if re.search(r"[\\\[\]()|*+?{}]", s) else s


@frappe.whitelist()
def format_rule_hint(code_field="common_code"):
    """UX-V12-03: lời nhắc dưới ô mã trên form vật tư — nói rõ đang kiểm hay chưa."""
    rules = active_rules(code_field)
    if not rules:
        return _("Chưa bật quy tắc định dạng nào — mã chưa được kiểm tra định dạng")
    return _("Kiểm tra theo quy tắc: {0}").format("; ".join(f"{r['name']} — dạng {pattern_text(r['regex'])}" for r in rules))


# ---------------------------------------------------------------------------
# SC Item validate
# ---------------------------------------------------------------------------
def validate_item(doc, method=None):
    if not settings.has_bhyt() or not doc.get("has_bhyt"):
        return
    before = None if doc.is_new() else doc.get_doc_before_save()
    touched = before is None or any((before.get(f) or None) != (doc.get(f) or None) for f in BHYT_FIELDS)
    if not touched:
        return
    miss = [lbl for fld, lbl in (("common_code", _("Mã dùng chung")), ("bhyt_name", _("Tên theo danh mục BHYT")))
            if not doc.get(fld)]
    if miss:
        frappe.throw(_("Vật tư thanh toán BHYT phải có: {0}").format(", ".join(miss)), title=_("Thiếu thông tin BHYT"))
    doc.common_code = doc.common_code.strip()
    for fld in ("common_code", "bhyt_code"):
        ok, msg = check_format(fld, doc.get(fld))
        if not ok:
            frappe.throw(msg, title=_("Sai định dạng mã (F07-BR01)"))
    # BR02: một mã dùng chung có thể gắn nhiều vật tư (nhiều hãng) — cảnh báo để BH xác nhận
    others = frappe.get_all("SC Item", filters={"common_code": doc.common_code, "name": ["!=", doc.name or ""],
                                                "disabled": 0}, pluck="name", limit=5)
    if others:
        frappe.msgprint(_("Mã dùng chung {0} đang gắn với: {1}. Kiểm tra lại nếu không phải cùng mã khác hãng.").format(
            doc.common_code, ", ".join(others)), indicator="orange", alert=True)


# ---------------------------------------------------------------------------
# Dữ liệu danh mục
# ---------------------------------------------------------------------------
def _contracts(items, on_date):
    """Hợp đồng hiệu lực tại ngày cho từng vật tư (E1: nhiều hợp đồng → nhiều dòng)."""
    if not items:
        return {}
    fc_meta = frappe.get_meta("Framework Contract")
    extra = [f for f in ("award_decision_no", "award_decision_date") if fc_meta.has_field(f)]
    from supplycore.utils.contract_rows import ROW_ITEMS_SQL  # F39: mã cỡ mang đơn giá của dòng hợp đồng
    rows = frappe.db.sql(f"""
        SELECT ri.item_code, fi.unit_price, fc.name fc, fc.contract_number, fc.contract_date, fc.supplier_name,
               fc.modified fc_modified {''.join(', fc.' + f for f in extra)}
        FROM {ROW_ITEMS_SQL} ri JOIN `tabFC Item` fi ON fi.name = ri.fc_item
        JOIN `tabFramework Contract` fc ON fc.name = fi.parent
        WHERE fc.docstatus = 1 AND fc.status = 'Active' AND fc.valid_from <= %(d)s AND fc.valid_to >= %(d)s
          AND ri.item_code IN %(items)s
        ORDER BY fc.valid_from""", {"d": on_date, "items": tuple(items)}, as_dict=True)
    out = {}
    for r in rows:
        out.setdefault(r.item_code, []).append(r)
    return out


def _configs(items, on_date):
    rows = frappe.db.sql("""SELECT item, bhyt_group, payment_rate, ceiling_price, effective_to FROM `tabSC BHYT Code Config`
        WHERE is_active = 1 AND item IN %(items)s AND IFNULL(effective_from, '1900-01-01') <= %(d)s
          AND IFNULL(effective_to, '2999-12-31') >= %(d)s ORDER BY effective_from""",
                         {"items": tuple(items), "d": on_date}, as_dict=True) if items else []
    return {r.item: r for r in rows}


def catalog_rows(list_type=None, on_date=None, modified_since=None):
    """→ (rows, errors). list_type '04' / '06' / None (tất cả)."""
    on_date = getdate(on_date or nowdate())
    filters = {"has_bhyt": 1, "disabled": 0}
    if list_type:
        filters["bhyt_list_type"] = LIST_TYPES[list_type]
    items = frappe.get_all("SC Item", filters=filters, limit_page_length=0, order_by="common_code, name", fields=[
        "name", "item_name", "uom", "common_code", "bhyt_code", "bhyt_name", "bhyt_group", "bhyt_payment_rate",
        "bhyt_ceiling_price", "bhyt_payment_condition", "bhyt_effective_from", "bhyt_list_type", "brand_name",
        "specification", "manufacturer", "country_of_origin", "registration_no", "modified"])
    names = [i.name for i in items]
    contracts, configs = _contracts(names, on_date), _configs(names, on_date)
    since = frappe.utils.get_datetime(modified_since) if modified_since else None
    rows, errors = [], []
    for it in items:
        cfg = configs.get(it.name) or {}
        fcs = contracts.get(it.name) or []
        if since and it.modified < since and not any(c.fc_modified >= since for c in fcs):
            continue
        errs = []
        if not it.common_code:
            errs.append(_("Thiếu mã dùng chung"))
        else:
            ok, msg = check_format("common_code", it.common_code, on_date)
            if not ok:
                errs.append(msg)
        if not it.bhyt_name:
            errs.append(_("Thiếu tên theo danh mục BHYT"))
        if not fcs:
            errs.append(_("Không có hợp đồng hiệu lực tại {0}").format(on_date.strftime("%d/%m/%Y")))
        base = {
            "item": it.name, "item_name": it.item_name, "common_code": it.common_code, "bhyt_code": it.bhyt_code,
            "bhyt_name": it.bhyt_name, "bhyt_group": cfg.get("bhyt_group") or it.bhyt_group, "uom": it.uom,
            "brand_name": it.brand_name, "specification": it.specification, "manufacturer": it.manufacturer,
            "country_of_origin": it.country_of_origin, "registration_no": it.registration_no,
            "ceiling_price": flt(it.bhyt_ceiling_price or cfg.get("ceiling_price")) or None,
            "payment_rate": flt(cfg.get("payment_rate") or it.bhyt_payment_rate),
            "payment_condition": it.bhyt_payment_condition, "list_type": (it.bhyt_list_type or "")[:5],
            "effective_from": it.bhyt_effective_from, "modified": it.modified,
        }
        for c in fcs or [{}]:
            row = dict(base, contract_price=c.get("unit_price"), contract_number=c.get("contract_number"),
                       framework_contract=c.get("fc"), supplier_name=c.get("supplier_name"),
                       award_decision_no=c.get("award_decision_no"), award_decision_date=c.get("award_decision_date"))
            if c and not flt(c.get("unit_price")):
                errs = errs + [_("Thiếu giá trúng thầu trên hợp đồng {0}").format(c.get("contract_number"))]
            rows.append(row)
        if errs:
            errors.append({"item": it.name, "item_name": it.item_name, "common_code": it.common_code,
                           "errors": "; ".join(dict.fromkeys(errs))})
    for i, r in enumerate(rows, 1):
        r["stt"] = i
    return rows, errors


def _check_access():
    if not (frappe.has_permission("SC Item", "read") and
            {"BHYT Officer", "SupplyCore Manager", "System Manager", "SupplyCore Accountant", "SupplyCore Auditor",
             "Administrator"} & set(frappe.get_roles())):
        frappe.throw(_("Chỉ cán bộ BHYT, kế toán, quản lý được xem danh mục BHYT"), frappe.PermissionError)


@frappe.whitelist()
def check(list_type="04", on_date=None):
    _check_access()
    rows, errors = catalog_rows(list_type, on_date)
    # UX-V61-03: vật tư có BHYT nhưng chưa gán mẫu danh mục — gợi ý để gán
    unassigned = frappe.get_all("SC Item", filters={"has_bhyt": 1, "disabled": 0, "bhyt_list_type": ["in", ["", None]]},
                                fields=["name", "item_name", "bhyt_code"], limit=50) if not rows else []
    return {"rows": len(rows), "items": len({r["item"] for r in rows}), "errors": errors,
            "preview": rows[:20], "columns": [c[0] for c in COLUMNS], "unassigned": unassigned}


@frappe.whitelist()
def export_xlsx(list_type="04", on_date=None):
    """BR03: còn lỗi thì không xuất."""
    _check_access()
    from openpyxl import Workbook
    from openpyxl.styles import Font

    rows, errors = catalog_rows(list_type, on_date)
    if errors:
        frappe.throw(_("Còn {0} vật tư lỗi, sửa trước khi xuất (bấm Kiểm tra để xem danh sách)").format(len(errors)),
                     title=_("Không xuất được danh mục (F07-BR03)"))
    if not rows:
        frappe.throw(_("Không có vật tư nào thuộc mẫu {0}").format(LIST_TYPES[list_type]))
    wb = Workbook()
    ws = wb.active
    ws.title = f"{list_type}-DM"
    ws.append([c[0] for c in COLUMNS])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for r in rows:
        vals = []
        for _h, k in COLUMNS:
            v = r.get(k)
            if hasattr(v, "strftime"):
                v = v.strftime("%Y%m%d")
            vals.append(v)
        ws.append(vals)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(40, max(10, *(len(str(c.value or "")) for c in col[:50])))
    from io import BytesIO
    from supplycore.utils.safe_export import harden_wb
    harden_wb(wb)  # UX-V31-D19-01
    buf = BytesIO()
    wb.save(buf)
    frappe.local.response.filename = f"danh-muc-BHYT-{list_type}DM-{getdate(on_date or nowdate()).strftime('%Y%m%d')}.xlsx"
    frappe.local.response.filecontent = buf.getvalue()
    frappe.local.response.type = "binary"


@frappe.whitelist()
def error_report():
    """Báo cáo "Vật tư BHYT có lỗi mã" (mọi mẫu)."""
    _check_access()
    return catalog_rows(None)[1]


def daily_check():
    """E2: mã BHYT hết hiệu lực trong 30 ngày tới → bhyt_code_expiring."""
    if not settings.has_bhyt():
        return 0
    created = 0
    today = getdate(nowdate())
    for c in frappe.get_all("SC BHYT Code Config", filters={"is_active": 1, "effective_to": ["between", [today, add_days(today, 30)]]},
                            fields=["name", "bhyt_code", "item", "effective_to"]):
        title = _("Mã BHYT {0} hết hiệu lực {1}").format(c.bhyt_code, c.effective_to.strftime("%d/%m/%Y"))
        if frappe.db.exists("SC Alert", {"alert_type": "bhyt_code_expiring", "resolved": 0, "reference_name": c.name}):
            continue
        frappe.get_doc({"doctype": "SC Alert", "alert_type": "bhyt_code_expiring", "severity": "Warning",
                        "alert_date": now(), "title": title, "reference_doctype": "SC BHYT Code Config",
                        "reference_name": c.name, "due_date": c.effective_to,
                        "message": _("Vật tư {0}. Cập nhật cấu hình mã mới để HIS thanh toán đúng.").format(c.item or "")
                        }).insert(ignore_permissions=True)
        created += 1
    return created
