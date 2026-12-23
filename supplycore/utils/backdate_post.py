"""UX-R6-R6-G3-01 — Ghi sổ lùi ngày quá giới hạn (Q12: chỉ Kế toán trưởng, bắt buộc lý do).

Đường đi trên giao diện:
- Chứng từ qua luồng duyệt (phiếu chi…): bậc cuối duyệt xong mà ghi sổ bị chặn vì lùi ngày → chứng từ giữ "Đã duyệt",
  giao việc (ToDo) cho Kế toán trưởng thay vì quay về Chờ duyệt / Nháp (approval._finish).
- Phiếu kho / phiếu nhập… người lập bị chặn → bấm "Chuyển Kế toán trưởng ghi sổ" (request_backdate_post) → giao việc KTT.
- KTT: màn "Chờ tôi duyệt" có bảng "Chờ Kế toán trưởng ghi sổ lùi ngày" (backdate_queue) → nhập lý do → backdate_post.

Quyền: KTT không có DocPerm submit Phiếu kho (không đổi DocPerm — ngoài quyết định BA). backdate_post tự kiểm vai KTT,
chỉ nhận chứng từ nháp thật sự lùi quá giới hạn (period_lock.backdate_exceeded), chứng từ có luồng duyệt phải Đã duyệt;
rồi mới ghi sổ với ignore_permissions. Mọi hook nghiệp vụ (tồn kho, khóa kỳ, lô…) vẫn chạy.
"""

import frappe
from frappe import _

from supplycore.utils.period_lock import BACKDATE_ROLES, BACKDATE_EXEMPT_DOCTYPES, DOC_DATES, backdate_exceeded

MARK = "[Ghi sổ lùi ngày]"
KTT_ROLE = "SupplyCore Chief Accountant"


def _is_ktt(user=None):
    user = user or frappe.session.user
    return user == "Administrator" or bool(BACKDATE_ROLES & set(frappe.get_roles(user)))


def _ktt_users():
    users = frappe.get_all("Has Role", filters={"role": KTT_ROLE, "parenttype": "User"}, pluck="parent", distinct=True)
    return [u for u in users if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")]


def _label(doctype):
    try:
        from supplycore.utils.approval import doc_label
        return doc_label(doctype)
    except Exception:
        return _(doctype)


def _fmt(d):
    return d.strftime("%d/%m/%Y") if d else ""


def assign_ktt(doc, note=None):
    """Giao việc cho mọi Kế toán trưởng (không trùng việc đang mở). Trả số người được giao."""
    info = backdate_exceeded(doc)
    desc = "{0} {1} {2}: ngày chứng từ {3} lùi {4} ngày so với ngày lập {5} — Kế toán trưởng nhập lý do và ghi sổ.".format(
        MARK, _label(doc.doctype), doc.name, _fmt(info.date) if info else "", info.days if info else "",
        _fmt(info.base) if info else "")
    if note:
        desc += " " + _("Ghi chú: {0}").format(frappe.utils.escape_html(note.strip()[:300]))
    n = 0
    for u in _ktt_users():
        if frappe.db.exists("ToDo", {"reference_type": doc.doctype, "reference_name": doc.name, "allocated_to": u,
                                     "status": "Open", "description": ["like", f"%{MARK}%"]}):
            continue
        frappe.get_doc({"doctype": "ToDo", "allocated_to": u, "reference_type": doc.doctype, "reference_name": doc.name,
                        "description": desc, "priority": "High", "assigned_by": frappe.session.user,
                        "date": frappe.utils.today()}).insert(ignore_permissions=True)
        n += 1
    return n


def _close_todos(doctype, name):
    for t in frappe.get_all("ToDo", filters={"reference_type": doctype, "reference_name": name, "status": "Open",
                                             "description": ["like", f"%{MARK}%"]}, pluck="name"):
        frappe.db.set_value("ToDo", t, "status", "Closed", update_modified=False)


def _check_doctype(doctype):
    if doctype not in DOC_DATES or doctype in BACKDATE_EXEMPT_DOCTYPES:
        frappe.throw(_("Loại chứng từ {0} không dùng ghi sổ lùi ngày qua Kế toán trưởng").format(_label(doctype)))


@frappe.whitelist(methods=["POST"])
def request_backdate_post(doctype, name, note=None):
    """Người lập (thủ kho, kế toán…) bị chặn vì lùi ngày quá giới hạn → chuyển Kế toán trưởng ghi sổ."""
    _check_doctype(doctype)
    doc = frappe.get_doc(doctype, name)
    if not (frappe.has_permission(doctype, "submit", doc=doc) or frappe.has_permission(doctype, "write", doc=doc)):
        frappe.throw(_("Không có quyền với {0} {1}").format(_label(doctype), name), frappe.PermissionError)
    if doc.docstatus != 0:
        frappe.throw(_("{0} {1} không còn ở trạng thái nháp").format(_label(doctype), name))
    if not backdate_exceeded(doc):
        frappe.throw(_("{0} {1} không lùi ngày quá giới hạn — ghi sổ bình thường.").format(_label(doctype), name))
    n = assign_ktt(doc, note)
    doc.add_comment("Info", _("Chuyển Kế toán trưởng ghi sổ lùi ngày{0}").format(
        (": " + frappe.utils.escape_html(note.strip()[:300])) if (note or "").strip() else ""))
    return {"assigned": n}


@frappe.whitelist()
def backdate_queue():
    """Danh sách chứng từ chờ Kế toán trưởng ghi sổ lùi ngày (việc đang mở, chứng từ còn nháp)."""
    if not _is_ktt():
        frappe.throw(_("Chỉ Kế toán trưởng xem danh sách này"), frappe.PermissionError)
    filters = {"status": "Open", "description": ["like", f"%{MARK}%"]}
    if frappe.session.user != "Administrator" and "System Manager" not in frappe.get_roles():
        filters["allocated_to"] = frappe.session.user
    seen, out = set(), []
    for t in frappe.get_all("ToDo", filters=filters, fields=["reference_type", "reference_name", "assigned_by", "creation"],
                            order_by="creation asc", limit_page_length=500):
        key = (t.reference_type, t.reference_name)
        if key in seen or not t.reference_type or not frappe.db.exists(t.reference_type, t.reference_name):
            continue
        seen.add(key)
        doc = frappe.get_doc(t.reference_type, t.reference_name)
        if doc.docstatus != 0:
            continue
        info = backdate_exceeded(doc)
        out.append({"doctype": doc.doctype, "name": doc.name, "label": _label(doc.doctype),
                    "posting_date": info.date if info else doc.get(DOC_DATES[doc.doctype][0]),
                    "created_on": info.base if info else None, "days": info.days if info else None,
                    "limit": info.limit if info else None,
                    "owner_name": frappe.utils.get_fullname(doc.owner),
                    "requested_by": frappe.utils.get_fullname(t.assigned_by) if t.assigned_by else None,
                    "amount": _amount(doc),  # UX-R7-G3-02: phiếu kho dùng total_value
                    "approval_status": doc.get("approval_status"), "requested_at": t.creation})
    return {"rows": out}


def _amount(doc):
    """UX-R7-G3-02: số tiền hiển thị trên hàng chờ — phiếu kho / phiếu nhập dùng total_value (nháp chưa tính thì cộng dòng)."""
    for f in ("amount", "grand_total", "total_amount", "paid_amount", "total_value", "total_cost", "total_difference_value"):
        if doc.meta.has_field(f) and doc.get(f):
            return doc.get(f)
    tot = 0.0
    for r in doc.get("items") or []:
        v = r.get("amount") if r.meta.has_field("amount") else r.get("total_cost")
        if v is None and r.get("qty") is not None:
            v = frappe.utils.flt(r.get("qty")) * frappe.utils.flt(r.get("valuation_rate") or r.get("rate") or r.get("unit_cost"))
        tot += frappe.utils.flt(v)
    return tot if doc.get("items") else None


def _in_queue(doctype, name):
    """Chứng từ đang có việc "Ghi sổ lùi ngày" mở (giao cho người xem; Administrator / System Manager xem mọi việc)."""
    filters = {"reference_type": doctype, "reference_name": name, "status": "Open", "description": ["like", f"%{MARK}%"]}
    if frappe.session.user != "Administrator" and "System Manager" not in frappe.get_roles():
        filters["allocated_to"] = frappe.session.user
    return bool(frappe.db.exists("ToDo", filters))


PREVIEW_HEADER = ("entry_type", "purpose", "from_warehouse", "to_warehouse", "warehouse", "supplier", "supplier_name",
                  "purchase_order", "patient_name", "ward", "reason_type", "method", "payment_method", "party",
                  "total_qty", "total_value", "total_amount", "grand_total", "paid_amount", "total_cost",
                  "total_difference_value", "remarks", "sc_chem_purpose")
PREVIEW_ROW = ("item", "item_name", "purchase_invoice", "batch", "batch_no", "uom", "qty", "system_qty", "actual_qty",
               "difference", "rate", "valuation_rate", "unit_cost", "amount", "total_cost", "amount_change",
               "allocated_amount", "warehouse", "source_warehouse", "source_bin", "target_bin", "expiry_date")
PREVIEW_SKIP_TABLES = {"approval_log", "receipt_docs", "docs_checklist"}


@frappe.whitelist()
def backdate_preview(doctype, name):
    """UX-R7-G3-02: bản xem chỉ đọc nội dung chứng từ trong hàng chờ ghi sổ lùi ngày — KTT không có DocPerm đọc Phiếu kho
    (không đổi DocPerm). Chỉ người có quyền ghi sổ lùi, chỉ chứng từ nháp đang có việc chờ trong hàng."""
    if not _is_ktt():
        frappe.throw(_("Chỉ Kế toán trưởng xem chứng từ chờ ghi sổ lùi ngày"), frappe.PermissionError)
    _check_doctype(doctype)
    if not frappe.db.exists(doctype, name) or not _in_queue(doctype, name):
        frappe.throw(_("{0} {1} không nằm trong danh sách chờ ghi sổ lùi ngày").format(_label(doctype), name),
                     frappe.PermissionError)
    doc = frappe.get_doc(doctype, name)
    if doc.docstatus != 0:
        frappe.throw(_("{0} {1} đã ghi sổ hoặc đã hủy").format(_label(doctype), name))

    def _val(d, df):
        v = d.get(df.fieldname)
        if v in (None, ""):
            return None
        if df.fieldtype == "Link" and df.options:
            title = frappe.get_meta(df.options).get_title_field()
            if title and title != "name":
                t = frappe.db.get_value(df.options, v, title)
                if t and t != v:
                    return f"{v} — {t}"
        return v

    header = []
    for f in PREVIEW_HEADER:
        df = doc.meta.get_field(f)
        if df and not df.hidden:
            v = _val(doc, df)
            if v not in (None, "", 0):
                header.append({"label": _(df.label), "value": v, "fieldtype": df.fieldtype})
    tables = []
    for tdf in doc.meta.get_table_fields():
        if tdf.fieldname in PREVIEW_SKIP_TABLES or tdf.hidden:
            continue
        rows = doc.get(tdf.fieldname) or []
        if not rows:
            continue
        cmeta = frappe.get_meta(tdf.options)
        cols = [cmeta.get_field(f) for f in PREVIEW_ROW if cmeta.get_field(f) and not cmeta.get_field(f).hidden]
        tables.append({"label": _(tdf.label), "columns": [{"fieldname": c.fieldname, "label": _(c.label), "fieldtype": c.fieldtype}
                                                          for c in cols],
                       "rows": [{c.fieldname: r.get(c.fieldname) for c in cols} for r in rows[:300]],
                       "more": max(0, len(rows) - 300)})
    info = backdate_exceeded(doc)
    return {"doctype": doctype, "name": name, "label": _label(doctype), "header": header, "tables": tables,
            "amount": _amount(doc), "posting_date": info.date if info else doc.get(DOC_DATES[doctype][0]),
            "owner_name": frappe.utils.get_fullname(doc.owner)}


@frappe.whitelist(methods=["POST"])
def backdate_post(doctype, name, reason):
    """Kế toán trưởng ghi sổ chứng từ lùi ngày quá giới hạn, kèm lý do (bình luận trên chứng từ — period_lock)."""
    if not _is_ktt():
        frappe.throw(_("Chỉ Kế toán trưởng ghi sổ lùi ngày quá giới hạn"), frappe.PermissionError)
    _check_doctype(doctype)
    reason = (reason or "").strip()
    if len(reason) < 5:
        frappe.throw(_("Nhập lý do ghi lùi ngày (tối thiểu 5 ký tự)"), title=_("Thiếu lý do"))
    frappe.db.sql(f"SELECT name FROM `tab{doctype}` WHERE name = %s FOR UPDATE", name)
    doc = frappe.get_doc(doctype, name)
    if doc.docstatus != 0:
        _close_todos(doctype, name)
        frappe.throw(_("{0} {1} đã ghi sổ hoặc đã hủy").format(_label(doctype), name))
    if not backdate_exceeded(doc):
        frappe.throw(_("{0} {1} không lùi ngày quá giới hạn — mở chứng từ và bấm ghi sổ bình thường.").format(_label(doctype), name))
    from supplycore.utils import approval as eng
    if eng.is_registered(doctype) and not eng.cfg(doctype).get("post_submit") and doc.get("approval_status") != eng.APPROVED:
        frappe.throw(_("{0} {1} chưa duyệt xong — chỉ ghi sổ lùi ngày chứng từ đã duyệt.").format(_label(doctype), name))
    doc.flags.sc_backdate_reason = reason
    # UX-R6-R6-G3-01: quyền đã kiểm ở trên (vai KTT, chứng từ nháp lùi quá giới hạn, đã duyệt) — KTT không có DocPerm
    # submit Phiếu kho / Phiếu nhập, không đổi DocPerm
    doc.flags.ignore_permissions = True
    doc.submit()
    _close_todos(doctype, name)
    return {"name": doc.name, "docstatus": doc.docstatus}
