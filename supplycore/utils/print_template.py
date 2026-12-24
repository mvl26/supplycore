"""PRINT-CFG — Mẫu in người dùng tự cấu hình (SC Print Template).

Mỗi SC Print Template sinh ra một Print Format thật (custom_format=1, standard="No", module Supplycore) cùng tên với
mẫu → nút In / PDF / printview dùng đúng cơ chế cũ. Mẫu "Cấu hình nhanh" render qua templates/sc_print/configurable.html
bằng các helper sẵn có; mẫu "Nâng cao" là HTML/Jinja do Quản trị (System Manager) viết, chạy trong sandbox Jinja của Frappe.
"""

import json
import re
import sys

import frappe
from frappe import _
from frappe.utils import cint, escape_html, flt

from supplycore.utils import printing as pr

DT = "SC Print Template"
MODE_QUICK = "Cấu hình nhanh"
MODE_ADV = "Nâng cao"
MANAGER_ROLES = ("System Manager", "SupplyCore Manager")  # PRINT-CFG: như feature "settings"
ADV_ROLES = ("System Manager",)  # PRINT-CFG: chỉ Quản trị hệ thống sửa HTML/Jinja

# PRINT-CFG: chứng từ chính của app được tạo mẫu cấu hình nhanh (ngoài các doctype đã có PF-xx)
EXTRA_DOCTYPES = [
    "SC Purchase Order", "SC Purchase Receipt", "SC Purchase Invoice", "SC Material Request", "SC Stock Entry",
    "SC Patient Dispensing", "SC Dispensing Request", "SC Transfer Request", "SC Transfer Receipt", "Framework Contract",
    "SC Contract Amendment", "SC Receiving Inspection Record", "SC Quality Inspection", "SC Payment Request",
    "SC Payment Entry", "SC Disposal Request", "SC Batch Status Change", "SC Supplier Quotation",
    "SC Quotation Comparison", "SC Recall Notice", "SC Investigation Report", "SC Inventory Count Sheet",
    "SC Stock Reconciliation", "SC Stock Count Campaign", "SC Department Forecast", "SC Forecast Consolidation",
    "SC Supplier Reconciliation", "SC Item Request", "SC Tender Plan", "SC Award Decision", "SC Cabinet Replenishment",
    "SC Chemical Incident", "Procurement Plan",
]

DEFAULT_SIGNERS = {
    "SC Purchase Receipt": ["Người lập phiếu", "Người giao hàng", "Thủ kho", "Kế toán trưởng", "Thủ trưởng đơn vị"],
    "SC Stock Entry": ["Người lập phiếu", "Người nhận hàng", "Thủ kho", "Kế toán trưởng", "Thủ trưởng đơn vị"],
    "SC Dispensing Request": ["Người lĩnh", "Trưởng khoa", "Thủ kho", "Trưởng phòng Vật tư"],
    "SC Purchase Invoice": ["Người lập", "Kế toán trưởng", "Thủ trưởng đơn vị"],
    "SC Payment Entry": ["Người lập phiếu", "Thủ quỹ", "Kế toán trưởng", "Thủ trưởng đơn vị"],
}
_LAYOUT = {"Section Break", "Column Break", "Tab Break", "HTML", "Button", "Image", "Fold", "Heading"}
_SKIP_HEADER = {"naming_series", "amended_from", "status", "docstatus", "workflow_state", "approval_steps", "attachments"}
_MONEY_GUESS = ("grand_total", "rounded_total", "total_amount", "net_total", "total_value", "amount_total", "total")
_PAPER = {"A4 dọc": ("A4", False), "A4 ngang": ("A4", True), "A5 dọc": ("A5", False), "A5 ngang": ("A5", True)}


def is_manager(user=None):
    return bool(set(frappe.get_roles(user)) & set(MANAGER_ROLES))


def is_adv_admin(user=None):
    user = user or frappe.session.user
    return user == "Administrator" or bool(set(frappe.get_roles(user)) & set(ADV_ROLES))


def check_manager():
    if not is_manager():
        frappe.throw(_("Chỉ Trưởng phòng Vật tư hoặc Quản trị hệ thống được cấu hình mẫu in."), frappe.PermissionError)


def _json(v, default):
    if v in (None, ""):
        return default
    if isinstance(v, (list, dict)):
        return v
    try:
        return json.loads(v)
    except Exception:
        return default


def _label(df):
    return _(df.label or df.fieldname)


# ---------------------------------------------------------------------------
# Meta: trường đầu phiếu / bảng con / trường tiền cho màn cấu hình
# ---------------------------------------------------------------------------
def field_options(doctype):
    meta = frappe.get_meta(doctype)
    head, tables, money = [], [], []
    for df in meta.fields:
        if df.fieldtype in _LAYOUT or df.fieldtype in ("JSON", "Code", "Password", "Attach", "Attach Image", "Signature"):
            continue
        if df.fieldtype in ("Table", "Table MultiSelect"):
            if df.fieldtype == "Table" and df.options:
                tables.append({"fieldname": df.fieldname, "label": _label(df), "fields": _child_fields(df.options)})
            continue
        head.append({"fieldname": df.fieldname, "label": _label(df), "fieldtype": df.fieldtype})
        if df.fieldtype == "Currency":
            money.append({"fieldname": df.fieldname, "label": _label(df)})
    return {"header_fields": head, "tables": tables, "money_fields": money}


def _child_fields(child_dt):
    out = []
    for df in frappe.get_meta(child_dt).fields:
        if df.fieldtype in _LAYOUT or df.fieldtype in ("Table", "Table MultiSelect", "JSON", "Code", "Password"):
            continue
        out.append({"fieldname": df.fieldname, "label": _label(df), "fieldtype": df.fieldtype})
    return out


def default_config(doctype, based_on=None):
    """Cấu hình nhanh mặc định dựng từ meta (dùng khi tạo mẫu mới / sao chép mẫu chuẩn)."""
    meta = frappe.get_meta(doctype)
    from supplycore.utils.scope import _dt_label
    title = _dt_label(doctype)
    if based_on:
        title = re.sub(r"^PF-\d+\w?\s*", "", based_on).strip() or title
    head = []
    for df in meta.fields:
        if df.fieldtype in _LAYOUT or df.fieldtype in ("Table", "Table MultiSelect", "JSON", "Code", "Check", "Attach",
                                                        "Long Text", "Text Editor", "Datetime", "Currency") \
                or df.fieldname in _SKIP_HEADER or df.hidden:
            continue
        if df.in_list_view or df.in_standard_filter or df.bold or df.reqd:
            head.append({"fieldname": df.fieldname, "label": _label(df)})
        if len(head) >= 6:
            break
    table = next((df for df in meta.fields if df.fieldtype == "Table" and df.fieldname == "items"), None) \
        or next((df for df in meta.fields if df.fieldtype == "Table"), None)
    cols = []
    if table:
        cmeta = frappe.get_meta(table.options)
        cands = [df for df in cmeta.fields if df.fieldtype not in _LAYOUT and not df.hidden
                 and df.fieldtype not in ("Table", "JSON", "Code", "Check")]
        picked = [df for df in cands if df.in_list_view] or cands[:6]
        # tiền và đơn giá luôn có nếu bảng có
        for fn in ("uom", "rate", "amount"):
            df = cmeta.get_field(fn)
            if df and df not in picked:
                picked.append(df)
        order = {df.fieldname: i for i, df in enumerate(cmeta.fields)}
        picked.sort(key=lambda d: order.get(d.fieldname, 999))
        cols = [{"fieldname": "__idx", "label": "STT"}] + [{"fieldname": df.fieldname, "label": _label(df)} for df in picked[:9]]
    money = next((fn for fn in _MONEY_GUESS if (meta.get_field(fn) and meta.get_field(fn).fieldtype == "Currency")), None)
    signers = DEFAULT_SIGNERS.get(doctype) or ["Người lập", "Thủ trưởng đơn vị"]
    return {
        "doc_type": doctype, "mode": MODE_QUICK, "title": title, "subtitle": "", "form_no": "", "form_symbol": "",
        "paper": "A4 dọc", "font_size": 12.5, "margin_top": 12, "margin_right": 12, "margin_bottom": 14, "margin_left": 14,
        "show_logo": 1, "show_parent_agency": 1, "show_hospital_name": 1, "show_address": 1, "show_tax_id": 0,
        "show_watermark": 1, "header_fields": head, "item_table": table.fieldname if table else "", "columns": cols,
        "show_totals": 1, "show_money_words": 1 if money else 0, "money_field": money or "",
        "signers": [{"title": s, "name": ""} for s in signers], "show_signer_name": 1, "show_sign_hint": 1,
        "show_date_line": 1, "footer_note": "", "based_on": based_on or "",
    }


def standard_html(print_format):
    """Nội dung HTML/Jinja của mẫu chuẩn — mở rộng {% include "templates/sc_print/…" %} để sửa được (chế độ nâng cao)."""
    html = frappe.db.get_value("Print Format", print_format, "html") or ""

    def _inc(m):
        path = m.group(1)
        try:
            with open(frappe.get_app_path("supplycore", path), encoding="utf-8") as fh:
                return fh.read()
        except Exception:
            return m.group(0)
    return re.sub(r"""\{%-?\s*include\s+["'](templates/sc_print/[\w./-]+)["']\s*-?%\}""", _inc, html)


# ---------------------------------------------------------------------------
# Cấu hình → dict dùng trong configurable.html
# ---------------------------------------------------------------------------
def _int(v, d):
    return d if v in (None, "") else cint(v)


def cfg_from(src):
    g = (src.get if hasattr(src, "get") else (lambda k, d=None: getattr(src, k, d)))
    size, land = _PAPER.get(g("paper") or "A4 dọc", ("A4", False))
    return frappe._dict(
        name=g("name"), doc_type=g("doc_type"), title=g("title") or "", subtitle=g("subtitle") or "",
        form_no=g("form_no") or "", form_symbol=g("form_symbol") or "", page_size=size, landscape=land,
        font_size=flt(g("font_size")) or 12.5,
        margins=[_int(g("margin_top"), 12), _int(g("margin_right"), 12), _int(g("margin_bottom"), 14),
                 _int(g("margin_left"), 14)],
        show_logo=cint(g("show_logo")), show_parent_agency=cint(g("show_parent_agency")),
        show_hospital_name=cint(g("show_hospital_name")), show_address=cint(g("show_address")),
        show_tax_id=cint(g("show_tax_id")), show_watermark=cint(g("show_watermark")),
        header_fields=_json(g("header_fields"), []), item_table=g("item_table") or "", columns=_json(g("columns"), []),
        show_totals=cint(g("show_totals")), show_money_words=cint(g("show_money_words")), money_field=g("money_field") or "",
        signers=_json(g("signers"), []), show_signer_name=cint(g("show_signer_name")), show_sign_hint=cint(g("show_sign_hint")),
        show_date_line=cint(g("show_date_line")), footer_note=g("footer_note") or "",
    )


def sc_print_cfg(name):
    """Jinja: cấu hình của SC Print Template (đọc không cần quyền — người in chỉ cần quyền đọc chứng từ)."""
    return cfg_from(frappe.get_cached_doc(DT, name))


def _fmt(df, v, doc=None, link_title=False):
    if v in (None, ""):
        return ""
    ft = df.fieldtype if df else None
    if ft == "Date":
        return pr.fmt_date(v)
    if ft == "Datetime":
        from frappe.utils import get_datetime
        d = get_datetime(v)
        return d.strftime("%H:%M %d/%m/%Y") if d else ""
    if ft == "Currency":
        return pr.fmt_money(v)
    if ft in ("Float", "Int"):
        return pr.fmt_qty(v)
    if ft == "Percent":
        return pr.fmt_qty(v) + "%"
    if ft == "Check":
        return "Có" if cint(v) else ""
    if ft in ("Select",):
        return escape_html(_(str(v)))
    if ft == "Link" and df.options and link_title:
        try:
            m = frappe.get_meta(df.options)
            tf = m.title_field if m.title_field and m.title_field != "name" else None
            t = frappe.db.get_value(df.options, v, tf) if tf else None
            if t and t != v:
                return escape_html(f"{t}")
        except Exception:
            pass
    s = escape_html(str(v))
    return s.replace("\n", "<br>")


def sc_cfg_value(doc, fieldname):
    """Jinja: giá trị đã định dạng (tiếng Việt, đã thoát HTML) của một trường đầu phiếu."""
    from markupsafe import Markup
    df = frappe.get_meta(doc.doctype).get_field(fieldname)
    return Markup(_fmt(df, doc.get(fieldname), doc, link_title=True))


def sc_cfg_table(doc, cfg):
    """Jinja: bảng dòng hàng theo cấu hình → {columns:[{label, align}], rows:[[html]], totals:[html|None]}."""
    from markupsafe import Markup
    out = frappe._dict(columns=[], rows=[], totals=[], has_total=False, total_span=0, total_tail=[])
    tf = cfg.get("item_table")
    tdf = frappe.get_meta(doc.doctype).get_field(tf) if tf else None
    if not tdf or tdf.fieldtype != "Table":
        return out
    cmeta = frappe.get_meta(tdf.options)
    cols = []
    for c in cfg.get("columns") or []:
        fn = c.get("fieldname")
        if c.get("hidden"):
            continue
        df = cmeta.get_field(fn) if fn != "__idx" else None
        if fn != "__idx" and not df:
            continue
        ft = df.fieldtype if df else "Int"
        align = c.get("align") or ("c" if fn in ("__idx", "uom") or ft == "Date" else
                                   ("n" if ft in ("Currency", "Float", "Int", "Percent") else ""))
        cols.append((fn, df, align))
        out.columns.append(frappe._dict(label=c.get("label") or (_label(df) if df else "STT"), align=align,
                                        width=c.get("width") or ""))
    sums = {}
    for i, row in enumerate(doc.get(tf) or [], 1):
        cells = []
        for fn, df, _a in cols:
            if fn == "__idx":
                cells.append(Markup(str(i)))
                continue
            v = row.get(fn)
            if fn == "qty" and df.fieldtype == "Float":
                cells.append(Markup(escape_html(pr.qty_with_conversion(row))))
            else:
                cells.append(Markup(_fmt(df, v, row)))
            if df.fieldtype == "Currency" and fn not in ("rate", "price_list_rate", "unit_price", "fc_unit_price",
                                                         "sc_contract_rate"):
                sums[fn] = sums.get(fn, 0) + flt(v)
        out.rows.append(cells)
    if cfg.get("show_totals") and sums:
        out.has_total = True
        out.totals = [Markup(pr.fmt_money(sums[fn])) if fn in sums else None for fn, _d, _a in cols]
        first = next(i for i, x in enumerate(out.totals) if x is not None)
        out.total_span, out.total_tail = first, out.totals[first:]
    return out


def sc_cfg_money(doc, cfg):
    fn = cfg.get("money_field")
    if not fn:
        fn = next((f for f in _MONEY_GUESS if doc.get(f) not in (None, "")), None)
    return flt(doc.get(fn)) if fn else None


# ---------------------------------------------------------------------------
# Render / kiểm tra
# ---------------------------------------------------------------------------
QUICK_INCLUDE = '{%% set sc_cfg = sc_print_cfg("%s") %%}{%% include "templates/sc_print/configurable.html" %%}'


def sample_doc(doctype, docname=None):
    if docname:
        return frappe.get_doc(doctype, docname)
    meta = frappe.get_meta(doctype)
    filters = {"docstatus": ["<", 2]} if meta.is_submittable else {}
    n = frappe.get_all(doctype, filters=filters, pluck="name", limit=1, order_by="modified desc")
    return frappe.get_doc(doctype, n[0]) if n else None


def _ctx(doc):
    return {"doc": doc, "meta": frappe.get_meta(doc.doctype), "no_letterhead": 1, "letter_head": "",
            "print_settings": frappe._dict(), "trigger_print": 0, "_": _, "frappe": frappe}


def render_quick(doc, cfg):
    from frappe.utils.jinja import get_jenv
    jenv = get_jenv()
    return jenv.get_template("templates/sc_print/configurable.html", globals=jenv.globals).render(
        dict(_ctx(doc), sc_cfg=cfg))


def _template_lineno():
    tb = sys.exc_info()[2]
    line = None
    while tb:
        if tb.tb_frame.f_code.co_filename == "<template>":
            line = tb.tb_lineno
        tb = tb.tb_next
    return line


def check_advanced(html, doctype, docname=None):
    """Kiểm cú pháp + chạy thử với chứng từ mẫu. Lỗi → frappe.ValidationError tiếng Việt có số dòng. Trả HTML đã render."""
    from jinja2 import TemplateSyntaxError
    from frappe.utils.jinja import get_jenv
    if not (html or "").strip():
        frappe.throw(_("Mẫu nâng cao chưa có nội dung HTML."))
    if ".__" in html:
        frappe.throw(_("Mẫu in không được dùng thuộc tính bắt đầu bằng \"__\" (bị chặn vì lý do an toàn)."))
    jenv = get_jenv()
    try:
        tpl = jenv.from_string(html)
    except TemplateSyntaxError as e:
        frappe.throw(_("Mẫu in có lỗi cú pháp Jinja ở dòng {0}: {1}").format(e.lineno, e.message),
                     title=_("Lỗi cú pháp mẫu in"))
    doc = sample_doc(doctype, docname)
    if not doc:
        return ""
    try:
        return tpl.render(_ctx(doc))
    except frappe.ValidationError:
        raise
    except Exception as e:
        ln = _template_lineno()
        frappe.throw(_("Mẫu in lỗi khi chạy thử với chứng từ {0}{1}: {2}").format(
            doc.name, _(" (dòng {0})").format(ln) if ln else "", escape_html(str(e))[:300]),
            title=_("Lỗi chạy thử mẫu in"))


def render_preview(doctype, docname, data=None, template=None):
    """HTML xem trước cho màn Mẫu in. data: cấu hình chưa lưu (dict); template: tên SC Print Template đã lưu."""
    if not frappe.has_permission(doctype, "read", doc=docname):
        frappe.throw(_("Không có quyền xem chứng từ {0}").format(docname), frappe.PermissionError)
    doc = frappe.get_doc(doctype, docname)
    if data is None and template:
        data = frappe.get_doc(DT, template).as_dict()
    if not data:  # mẫu chuẩn
        return None
    if data.get("mode") == MODE_ADV:
        if not is_adv_admin():
            # người không phải Quản trị chỉ xem trước bản đã lưu (không chạy HTML tùy ý)
            if not template:
                frappe.throw(_("Chỉ Quản trị hệ thống được xem trước mẫu nâng cao chưa lưu."), frappe.PermissionError)
            data = frappe.get_doc(DT, template).as_dict()
        body = check_advanced(data.get("html"), doctype, docname)
    else:
        body = render_quick(doc, cfg_from(frappe._dict(data)))
    return body


def sync_print_format(tpl):
    """Tạo / cập nhật Print Format thật cho mẫu (cơ chế in cũ dùng được ngay)."""
    pf_name = tpl.template_name
    html = tpl.html if tpl.mode == MODE_ADV else QUICK_INCLUDE % tpl.name
    size, land = _PAPER.get(tpl.paper or "A4 dọc", ("A4", False))
    vals = {
        "doc_type": tpl.doc_type, "module": "Supplycore", "standard": "No", "custom_format": 1,
        "print_format_type": "Jinja", "html": html, "disabled": 0 if cint(tpl.enabled) else 1,
        "default_print_language": "vi", "font_size": cint(tpl.font_size) or 12,
        "margin_top": cint(tpl.margin_top), "margin_bottom": cint(tpl.margin_bottom),
        "margin_left": cint(tpl.margin_left), "margin_right": cint(tpl.margin_right),
        "page_number": "Hide",
    }
    if frappe.db.exists("Print Format", pf_name):
        pf = frappe.get_doc("Print Format", pf_name)
        pf.update(vals)
        pf.save(ignore_permissions=True)
    else:
        pf = frappe.new_doc("Print Format")
        pf.update(vals)
        pf.name = pf_name
        pf.flags.name_set = True
        pf.insert(ignore_permissions=True, set_name=pf_name)
    if tpl.print_format != pf.name:
        tpl.db_set("print_format", pf.name, update_modified=False)
    return pf.name
