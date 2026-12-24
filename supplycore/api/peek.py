# UX-LINKPEEK: xem nhanh bản ghi được liên kết (panel nhỏ bên phải của giao diện /supplycore).
#
# peek(doctype, name)   → tiêu đề, trạng thái, 6–10 trường tóm tắt (nhãn tiếng Việt, giá trị đã định dạng)
# link_meta(doctype)    → các trường Link / Dynamic Link của doctype và bảng con (để giao diện biết ô nào bấm được)
#
# Bảo mật: kiểm frappe.has_permission đọc trên chính bản ghi (kể cả hook phạm vi kho); chỉ trả trường permlevel 0,
# không ẩn, không phải mật khẩu / mã / HTML; tồn kho tôn trọng phạm vi kho + kho đang đếm mù + tài khoản tích hợp.
import re

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, get_datetime

# Kiểu trường hiển thị được trong panel
_SHOW_TYPES = {"Data", "Link", "Dynamic Link", "Select", "Date", "Datetime", "Currency", "Float", "Int", "Percent",
               "Check", "Small Text", "Text", "Read Only", "Phone", "Autocomplete", "Barcode", "Time"}
_NEVER = {"owner", "modified_by", "amended_from", "naming_series", "idx", "docstatus", "lft", "rgt", "old_parent",
          "approval_rule", "current_step", "step_started_at"}
# Không mở peek cho các doctype hệ thống này (dữ liệu tài khoản / cấu hình)
_NO_PEEK = {"User", "DocType", "Role", "Module Def", "Report", "Print Format", "File", "Version", "Comment"}

# Trường ưu tiên theo doctype (theo yêu cầu: vật tư, NCC, lô, chứng từ)
_CURATED = {
    "SC Item": ["item_code", "item_name", "uom", "item_group", "item_type", "registration_no", "registration_status",
                "default_supplier"],
    "SC Supplier": ["supplier_name", "supplier_code", "tax_id", "mobile_no", "email_id", "address", "province",
                    "sc_supplier_status", "sc_doc_status", "sc_scorecard_grade"],
    "SC Batch": ["item", "item_name", "supplier_batch_no", "expiry_date", "manufacturing_date", "qc_status",
                 "sc_batch_status", "supplier", "blocked"],
}
# Trường thường gặp ở chứng từ (theo thứ tự ưu tiên) — dùng khi doctype không có cấu hình riêng
_PRIORITY = ["transaction_date", "posting_date", "request_date", "inspection_date", "count_date", "schedule_date",
             "valid_from", "valid_to", "contract_number", "supplier", "department", "sc_department",
             "requesting_department", "warehouse", "set_warehouse", "from_warehouse", "to_warehouse", "source_warehouse",
             "target_warehouse", "item", "item_code", "purchase_order", "material_request", "framework_contract",
             "grand_total", "total_amount", "rounded_total", "net_total", "total", "outstanding_amount",
             "approval_status", "status", "workflow_state"]
# Nhãn tiếng Anh còn sót trong JSON doctype
_EN_LABEL = {"Status": "Trạng thái", "Stage": "Giai đoạn duyệt", "Disabled": "Ngừng sử dụng", "Company": "Đơn vị",
             "Remarks": "Ghi chú", "Title": "Tiêu đề", "Posting Date": "Ngày ghi sổ", "Supplier": "Nhà cung cấp",
             "Warehouse": "Kho", "Item": "Vật tư", "Batch": "Lô", "Grand Total": "Tổng cộng"}
_STATUS_FIELDS = ["status", "approval_status", "sc_batch_status", "sc_supplier_status", "qc_status", "workflow_state"]


def _vn_num(v, decimals=3):
    v = flt(v)
    if abs(v - round(v)) < 1e-9:
        s = f"{int(round(v)):,}".replace(",", ".")
    else:
        s = f"{v:,.{decimals}f}".rstrip("0").rstrip(".")
        s = s.replace(",", "§").replace(".", ",").replace("§", ".")
    return s


def _vn_money(v):
    v = round(flt(v), 2)
    return _vn_num(v, 2) + " ₫"


def _fmt_date(v):
    try:
        return getdate(v).strftime("%d/%m/%Y")
    except Exception:
        return str(v)


def _fmt_dt(v):
    try:
        return get_datetime(v).strftime("%d/%m/%Y %H:%M")
    except Exception:
        return str(v)


def _title_of(doctype, name):
    """Tên hiển thị của bản ghi liên kết ("Tên (mã)") — chỉ khi người dùng đọc được doctype đó."""
    if not name or not doctype:
        return name
    try:
        if doctype == "User":
            return frappe.db.get_value("User", name, "full_name") or name
        meta = frappe.get_meta(doctype)
        tf = meta.title_field
        if not tf or tf == "name" or not frappe.has_permission(doctype, "read"):
            return name
        t = frappe.db.get_value(doctype, name, tf)
        return f"{t} ({name})" if t and t != name else name
    except Exception:
        return name


def _allowed_field(df):
    return (df.fieldtype in _SHOW_TYPES and not df.hidden and not cint(df.permlevel)
            and df.fieldname not in _NEVER and df.fieldtype not in ("Password",))


def _format_field(doc, df):
    """→ dict {field, label, value, display, link_doctype?} hoặc None nếu trống."""
    v = doc.get(df.fieldname)
    if v in (None, "") or (df.fieldtype not in ("Check",) and v == 0 and df.fieldtype in ("Link", "Data")):
        return None
    lbl = _(df.label or df.fieldname)
    out = {"field": df.fieldname, "label": _EN_LABEL.get(lbl, lbl), "value": v, "type": df.fieldtype}
    t = df.fieldtype
    if t == "Date":
        out["display"] = _fmt_date(v)
    elif t == "Datetime":
        out["display"] = _fmt_dt(v)
    elif t == "Currency":
        out["display"] = _vn_money(v)
    elif t in ("Float", "Int"):
        out["display"] = _vn_num(v)
    elif t == "Percent":
        out["display"] = _vn_num(v, 2) + "%"
    elif t == "Check":
        out["display"] = "Có" if cint(v) else "Không"
    elif t == "Link":
        out["link_doctype"] = df.options
        out["display"] = _title_of(df.options, v)
        if df.options in _NO_PEEK:
            out.pop("link_doctype")
    elif t == "Dynamic Link":
        target = doc.get(df.options) if df.options else None
        if target and target not in _NO_PEEK:
            out["link_doctype"] = target
        out["display"] = _title_of(target, v) if target else str(v)
    elif t in ("Small Text", "Text"):
        s = re.sub(r"<[^>]+>", "", str(v)).strip()
        out["display"] = s[:200] + ("…" if len(s) > 200 else "")
    else:
        out["display"] = str(v)
    if t == "Check" and not cint(v):
        return None  # ô đánh dấu tắt — không chiếm chỗ trong bản tóm tắt
    return out


def _pick_fields(meta):
    fields = [df for df in meta.fields if _allowed_field(df)]
    by_name = {df.fieldname: df for df in fields}
    order = []
    for fn in _CURATED.get(meta.name) or []:
        if fn in by_name and fn not in order:
            order.append(fn)
    if meta.title_field and meta.title_field in by_name and meta.title_field not in order:
        order.insert(0, meta.title_field)
    for fn in _PRIORITY:
        if fn in by_name and fn not in order:
            order.append(fn)
    for df in fields:
        if (df.in_list_view or df.bold or df.in_standard_filter) and df.fieldname not in order:
            order.append(df.fieldname)
    for df in fields:
        if df.reqd and df.fieldname not in order:
            order.append(df.fieldname)
    for df in fields:  # còn thiếu → các trường đầu tiên của form
        if df.fieldname not in order:
            order.append(df.fieldname)
    return [by_name[fn] for fn in order]


def _item_extras(name):
    """Tồn kho (trong phạm vi kho của người dùng) + giá hợp đồng thấp nhất đang hiệu lực."""
    extras = []
    from supplycore.utils.guards import technical_only
    if not technical_only():
        try:
            from supplycore.utils.scope import warehouse_condition
            from supplycore.utils.stock_count import blind_condition
            qty = frappe.db.sql(f"""SELECT COALESCE(SUM(sle.qty_change), 0) FROM `tabSC Stock Ledger Entry` sle
                WHERE sle.item = %s AND sle.is_cancelled = 0{warehouse_condition("sle.warehouse")}{blind_condition("sle.warehouse")}""",
                name)[0][0]
            uom = frappe.db.get_value("SC Item", name, "uom") or ""
            extras.append({"field": "_stock_qty", "label": "Tồn kho", "value": flt(qty),
                           "display": f"{_vn_num(qty)} {uom}".strip(), "type": "Float"})
        except Exception:
            pass
    if frappe.has_permission("Framework Contract", "read"):
        try:
            from supplycore.utils.contract_rows import contract_rows_for_item
            rows = contract_rows_for_item(name)
            if rows:
                r = rows[0]
                extras.append({"field": "_contract_price", "label": "Giá hợp đồng", "value": flt(r.unit_price),
                               "display": f"{_vn_money(r.unit_price)} — {r.contract_number or r.fc}",
                               "type": "Currency", "link_doctype": "Framework Contract", "link_name": r.fc})
        except Exception:
            pass
    return extras


def _batch_extras(name):
    from supplycore.utils.guards import technical_only
    if technical_only():
        return []
    try:
        from supplycore.utils.scope import warehouse_condition
        from supplycore.utils.stock_count import blind_condition
        qty = frappe.db.sql(f"""SELECT COALESCE(SUM(sle.qty_change), 0) FROM `tabSC Stock Ledger Entry` sle
            WHERE sle.batch = %s AND sle.is_cancelled = 0{warehouse_condition("sle.warehouse")}{blind_condition("sle.warehouse")}""",
            name)[0][0]
        return [{"field": "_stock_qty", "label": "Tồn của lô", "value": flt(qty), "display": _vn_num(qty), "type": "Float"}]
    except Exception:
        return []


def _deny():
    frappe.throw(_("Không có quyền xem bản ghi này"), frappe.PermissionError, title=_("Không có quyền"))


@frappe.whitelist()
def peek(doctype, name, limit=10):
    """UX-LINKPEEK: tóm tắt một bản ghi để hiện trong panel bên phải."""
    if not doctype or not name or doctype in _NO_PEEK:
        _deny()
    if not frappe.db.exists("DocType", doctype):
        frappe.throw(_("Không tìm thấy loại chứng từ"), frappe.DoesNotExistError)
    meta = frappe.get_meta(doctype)
    if meta.istable:
        _deny()
    if not frappe.has_permission(doctype, "read"):
        _deny()
    if not frappe.db.exists(doctype, name):
        frappe.throw(_("Không tìm thấy bản ghi {0}").format(name), frappe.DoesNotExistError)
    doc = frappe.get_doc(doctype, name)
    if not frappe.has_permission(doctype, "read", doc=doc):
        _deny()

    limit = max(6, min(cint(limit) or 10, 12))
    extras = _item_extras(name) if doctype == "SC Item" else (_batch_extras(name) if doctype == "SC Batch" else [])
    status_field = next((f for f in _STATUS_FIELDS if meta.has_field(f) and doc.get(f)
                         and _allowed_field(meta.get_field(f))), None)
    fields = []
    for df in _pick_fields(meta):
        if len(fields) + len(extras) >= limit:
            break
        if df.fieldname == status_field or df.fieldname == "approval_stage":
            continue  # trạng thái đã hiện ở đầu panel
        base = df.fieldname[:-5] if df.fieldname.endswith("_name") else None
        if base and any(x["field"] == base and x.get("link_doctype") for x in fields):
            continue  # "Tên NCC" trùng với ô NCC đã hiện "Tên (mã)"
        f = _format_field(doc, df)
        if f:
            fields.append(f)
    # Phần bổ sung (tồn, giá HĐ) đặt ngay sau các trường định danh
    pos = min(len(fields), 4)
    fields[pos:pos] = extras

    tf = meta.title_field
    title = doc.get(tf) if tf and meta.has_field(tf) and _allowed_field(meta.get_field(tf)) else None
    return {
        "doctype": doctype,
        "name": doc.name,
        "doctype_label": _(doctype),
        "title": title or doc.name,
        "status": doc.get(status_field) if status_field else None,
        "status_field": status_field,
        "docstatus": cint(doc.docstatus) if meta.is_submittable else None,
        "fields": fields,
    }


@frappe.whitelist()
def link_meta(doctype):
    """UX-LINKPEEK: {fields: {fieldname: doctype | '@<trường loại>'}, tables: {bảng: {...}}} — ô nào là Link."""
    if not doctype or not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
        return {"fields": {}, "tables": {}}

    def links_of(meta):
        out = {}
        for df in meta.fields:
            if df.hidden or cint(df.permlevel):
                continue
            if df.fieldtype == "Link" and df.options and df.options not in _NO_PEEK \
                    and not frappe.get_meta(df.options).istable:
                out[df.fieldname] = df.options
            elif df.fieldtype == "Dynamic Link" and df.options:
                out[df.fieldname] = "@" + df.options
        return out

    meta = frappe.get_meta(doctype)
    tables = {}
    for df in meta.fields:
        if df.fieldtype in ("Table", "Table MultiSelect") and df.options and not df.hidden:
            tables[df.fieldname] = links_of(frappe.get_meta(df.options))
    return {"fields": links_of(meta), "tables": tables}
