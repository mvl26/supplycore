"""PRINT-CFG — API màn "Mẫu in" (Vue /print-templates): danh sách, tạo từ mẫu chuẩn, lưu, đặt mặc định, tắt, xem trước."""

import frappe
from frappe import _

from supplycore.utils import print_template as ptl

DT = ptl.DT
_EDITABLE = ("mode", "enabled", "is_default", "title", "subtitle", "form_no", "form_symbol", "paper", "font_size",
             "margin_top", "margin_right", "margin_bottom", "margin_left", "show_logo", "show_parent_agency",
             "show_hospital_name", "show_address", "show_tax_id", "show_watermark", "header_fields", "item_table",
             "columns", "show_totals", "show_money_words", "money_field", "signers", "show_signer_name",
             "show_sign_hint", "show_date_line", "footer_note", "html",
             "condition_field", "condition_value", "show_barcode", "show_ghs")  # UX-R12-G2-02/04


def _doctypes():
    std = frappe.get_all("Print Format", filters={"standard": "Yes", "disabled": 0, "module": ["in", _app_modules()]},
                         fields=["name", "doc_type"], order_by="name asc")
    by_dt = {}
    for r in std:
        by_dt.setdefault(r.doc_type, []).append(r.name)
    out = list(by_dt)
    for dt in ptl.EXTRA_DOCTYPES:
        if dt not in by_dt and frappe.db.exists("DocType", dt):
            out.append(dt)
    return out, by_dt


def _app_modules():
    return frappe.get_all("Module Def", filters={"app_name": "supplycore"}, pluck="name") or ["Supplycore"]


@frappe.whitelist()
def overview():
    ptl.check_manager()
    from supplycore.utils.scope import _dt_label
    dts, std = _doctypes()
    tpls = frappe.get_all(DT, fields=["name", "template_name", "doc_type", "mode", "enabled", "is_default", "modified",
                                      "modified_by", "based_on", "condition_field", "condition_value"],
                       order_by="template_name asc")
    users = {u: frappe.db.get_value("User", u, "full_name") or u for u in {t.modified_by for t in tpls}}
    by_dt = {}
    for t in tpls:
        t.modified_by_name = users.get(t.modified_by)
        t.condition_label = ptl.condition_label(t)  # UX-R12-G2-02
        by_dt.setdefault(t.doc_type, []).append(t)
        if t.doc_type not in dts:
            dts.append(t.doc_type)
    rows = [{"doctype": dt, "label": _dt_label(dt), "standard": std.get(dt, []), "templates": by_dt.get(dt, [])}
            for dt in dts]
    rows.sort(key=lambda r: (not (r["standard"] or r["templates"]), r["label"]))
    return {"doctypes": rows, "can_advanced": int(ptl.is_adv_admin())}


@frappe.whitelist()
def get_template(name):
    ptl.check_manager()
    doc = frappe.get_doc(DT, name)
    d = doc.as_dict()
    for f in ("header_fields", "columns", "signers"):
        d[f] = ptl._json(d.get(f), [])
    return {"doc": d, "options": ptl.field_options(doc.doc_type), "history": history(name),
            "can_advanced": int(ptl.is_adv_admin())}


@frappe.whitelist()
def new_config(doctype, based_on=None, mode=None):
    """Cấu hình đề xuất cho mẫu mới (chưa lưu) — dựng từ meta; nâng cao + mẫu chuẩn → chép HTML mẫu chuẩn."""
    ptl.check_manager()
    if not frappe.db.exists("DocType", doctype):
        frappe.throw(_("Không có loại chứng từ {0}").format(doctype))
    cfg = ptl.default_config(doctype, based_on)
    base = cfg["title"]
    n, name = 1, f"{base} (tùy chỉnh)"
    while frappe.db.exists("Print Format", name) or frappe.db.exists(DT, {"template_name": name}):
        n += 1
        name = f"{base} (tùy chỉnh {n})"
    cfg["template_name"] = name
    cfg["enabled"], cfg["is_default"] = 1, 0
    if mode == ptl.MODE_ADV:
        if not ptl.is_adv_admin():
            frappe.throw(_("Chỉ Quản trị hệ thống được tạo mẫu in nâng cao."), frappe.PermissionError)
        cfg["mode"] = ptl.MODE_ADV
        cfg["html"] = ptl.standard_html(based_on) if based_on else \
            '<div class="sc-print">\n<h1>' + base + '</h1>\n<p>Số: {{ doc.name }}</p>\n</div>'
    return {"doc": cfg, "options": ptl.field_options(doctype), "history": [], "can_advanced": int(ptl.is_adv_admin())}


@frappe.whitelist(methods=["POST"])
def save_template(data):
    ptl.check_manager()
    data = frappe.parse_json(data)
    if data.get("name") and frappe.db.exists(DT, data["name"]):
        doc = frappe.get_doc(DT, data["name"])
    else:
        doc = frappe.new_doc(DT)
        doc.template_name = data.get("template_name")
        doc.doc_type = data.get("doc_type")
        doc.based_on = data.get("based_on")
    for f in _EDITABLE:
        if f in data:
            doc.set(f, data[f])
    doc.save()
    return {"name": doc.name, "print_format": doc.print_format}


@frappe.whitelist(methods=["POST"])
def set_default(doctype, name=None):
    """Đặt mẫu tự cấu hình làm mặc định; name rỗng → dùng lại mẫu chuẩn làm mặc định."""
    ptl.check_manager()
    if not name:
        for n in frappe.get_all(DT, filters={"doc_type": doctype, "is_default": 1}, pluck="name"):
            frappe.db.set_value(DT, n, "is_default", 0)
    if name:  # UX-R12-G2-02: on_update bỏ mặc định của mẫu có điều kiện chồng lấn (mỗi loại phiếu một mặc định)
        doc = frappe.get_doc(DT, name)
        if doc.doc_type != doctype:
            frappe.throw(_("Mẫu {0} không thuộc loại chứng từ này.").format(doc.template_name))
        doc.enabled, doc.is_default = 1, 1
        doc.save()
    return True


@frappe.whitelist(methods=["POST"])
def set_enabled(name, enabled):
    ptl.check_manager()
    doc = frappe.get_doc(DT, name)
    doc.enabled = frappe.utils.cint(enabled)
    doc.save()
    return True


@frappe.whitelist(methods=["POST"])
def delete_template(name):
    ptl.check_manager()
    frappe.delete_doc(DT, name)
    return True


@frappe.whitelist()
def sample_docs(doctype, txt=None):
    """Chứng từ thật để xem trước (theo quyền đọc của người dùng)."""
    ptl.check_manager()
    meta = frappe.get_meta(doctype)
    filters = [[doctype, "docstatus", "<", 2]] if meta.is_submittable else []
    or_filters = [[doctype, "name", "like", f"%{txt}%"]] if txt else None
    tf = meta.title_field if meta.title_field and meta.title_field != "name" else None
    fields = ["name"] + ([tf] if tf else [])
    rows = frappe.get_list(doctype, filters=filters, or_filters=or_filters, fields=fields, limit_page_length=20,
                           order_by="modified desc")
    return [{"name": r.name, "title": r.get(tf) if tf else ""} for r in rows]


@frappe.whitelist(methods=["POST"])
def preview(doctype, docname, data=None, template=None, print_format=None):
    """HTML xem trước: cấu hình đang sửa (data), mẫu đã lưu (template) hoặc mẫu chuẩn (print_format)."""
    ptl.check_manager()
    data = frappe.parse_json(data) if data else None
    if data or template:
        body = ptl.render_preview(doctype, docname, data=data, template=template)
    else:
        if not frappe.has_permission(doctype, "read", doc=docname):
            frappe.throw(_("Không có quyền xem chứng từ {0}").format(docname), frappe.PermissionError)
        body = frappe.get_print(doctype, docname, print_format, no_letterhead=1)
        return {"html": body}
    return {"html": f'<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="background:#fff">'
                    f'<div class="print-format" style="padding:8mm">{body}</div></body></html>'}


@frappe.whitelist()
def history(name):
    """Lịch sử sửa (track_changes) — người sửa, thời điểm, trường đổi."""
    ptl.check_manager()
    out = []
    for v in frappe.get_all("Version", filters={"ref_doctype": DT, "docname": name},
                            fields=["owner", "creation", "data"], order_by="creation desc", limit=30):
        d = frappe.parse_json(v.data) or {}
        changed = [c[0] for c in (d.get("changed") or [])]
        # UX-R12-G2-07: chỉ bật / tắt (kèm bỏ mặc định) → ghi rõ "Tắt mẫu" / "Bật mẫu", không liệt kê như sửa nội dung
        action = ""
        en = next((c for c in (d.get("changed") or []) if c[0] == "enabled"), None)
        if en and set(changed) <= {"enabled", "is_default"}:
            action = _("Bật mẫu") if frappe.utils.cint(en[2]) else _("Tắt mẫu")
        elif changed and set(changed) <= {"is_default"}:
            df = next(c for c in d["changed"] if c[0] == "is_default")
            action = _("Đặt làm mặc định") if frappe.utils.cint(df[2]) else _("Bỏ mặc định")
        out.append({"by": frappe.db.get_value("User", v.owner, "full_name") or v.owner, "at": str(v.creation),
                    "fields": [] if action else changed, "action": action})
    return out
