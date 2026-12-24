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
    return ktt_recipients([u for u in users if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")])


def ktt_recipients(users):
    """HDND-D-15 (UX-R11-G3-HDND-D-15): người nhận việc của Kế toán trưởng — có KTT được CẤU HÌNH (SC User Scope còn hiệu
    lực) thì chỉ giao những người đó, không giao cả mọi tài khoản mang vai KTT; không ai được cấu hình thì giữ nguyên."""
    from supplycore.utils.scope import SCOPE_DT, scope_is_active
    users = [u for u in (users or []) if u]
    configured = []
    for u in users:
        sc = frappe.db.get_value(SCOPE_DT, u, ["valid_from", "valid_to"], as_dict=True) if frappe.db.exists(SCOPE_DT, u) else None
        if sc and scope_is_active(sc):
            configured.append(u)
    return configured or users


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
    if is_pending(doctype, name):  # UX-R8-G3-05: đã chuyển rồi — không giao trùng, không ghi bình luận lặp
        return {"assigned": 0, "already": True}
    n = assign_ktt(doc, note)
    doc.add_comment("Info", _("Chuyển Kế toán trưởng ghi sổ lùi ngày{0}").format(
        (": " + frappe.utils.escape_html(note.strip()[:300])) if (note or "").strip() else ""))
    return {"assigned": n}


def is_pending(doctype, name):
    """UX-R8-G3-05: chứng từ đang có việc "[Ghi sổ lùi ngày]" mở (của bất kỳ KTT nào)."""
    if not name:
        return False
    return bool(frappe.db.exists("ToDo", {"reference_type": doctype, "reference_name": name, "status": "Open",
                                          "description": ["like", f"%{MARK}%"]}))


def _withdrawable(doctype):
    """Chứng từ qua luồng duyệt (vd phiếu chi Đã duyệt) không rút lại ở đây — nội dung đã khóa theo luồng duyệt."""
    from supplycore.utils import approval as eng
    return not (eng.is_registered(doctype) and not eng.cfg(doctype).get("post_submit"))


def _content_sig(doc):
    """Nội dung KTT xem trong bản xem chỉ đọc: ngày chứng từ, các trường đầu phiếu, dòng chi tiết."""
    out = [str(doc.get(DOC_DATES[doc.doctype][0]) or "")]
    for f in PREVIEW_HEADER:
        if doc.meta.has_field(f) and f not in ("total_qty", "total_value", "total_amount", "grand_total", "paid_amount",
                                               "total_cost", "total_difference_value"):
            out.append(doc.get(f) or None)
    for tdf in doc.meta.get_table_fields():
        if tdf.fieldname in PREVIEW_SKIP_TABLES:
            continue
        cmeta = frappe.get_meta(tdf.options)
        cols = [f for f in PREVIEW_ROW if cmeta.has_field(f)]
        for r in doc.get(tdf.fieldname) or []:
            out.append(tuple(str(r.get(f)) if r.get(f) not in (None, "") else None for f in cols))
    return out


def lock_while_pending(doc, method=None):
    """UX-R8-G3-05 (validate): đã chuyển KTT ghi sổ lùi ngày → khóa nội dung (giống phiếu điều chỉnh tồn "Đã gửi duyệt"),
    trừ KTT. Người lập muốn sửa: "Rút lại" (withdraw_backdate_request)."""
    if doc.is_new() or doc.docstatus != 0 or doc.flags.allow_backdate_pending_edit or _is_ktt():
        return
    if not is_pending(doc.doctype, doc.name):
        return
    before = doc.get_doc_before_save()
    if before and _content_sig(before) != _content_sig(doc):
        frappe.throw(_("{0} {1} đang chờ Kế toán trưởng ghi sổ lùi ngày — nội dung đã khóa. Bấm \"Rút lại\" để sửa "
                       "(sửa xong chuyển Kế toán trưởng lại).").format(_label(doc.doctype), doc.name),
                     title=_("Chờ KTT ghi sổ lùi ngày"))


def block_trash_while_pending(doc, method=None):
    """UX-R8-G3-05 (on_trash): không xóa nháp đang chờ KTT ghi sổ lùi ngày (trừ KTT) — rút lại trước."""
    if doc.docstatus == 0 and not _is_ktt() and is_pending(doc.doctype, doc.name):
        frappe.throw(_("{0} {1} đang chờ Kế toán trưởng ghi sổ lùi ngày — bấm \"Rút lại\" trước khi xóa.").format(
            _label(doc.doctype), doc.name), title=_("Chờ KTT ghi sổ lùi ngày"))


@frappe.whitelist()
def backdate_status(doctype, name):
    """UX-R8-G3-05: trạng thái "Chờ KTT ghi sổ lùi ngày" cho màn chứng từ (ẩn nút Ghi sổ, hiện nhãn / nút Rút lại)."""
    if doctype not in DOC_DATES or doctype in BACKDATE_EXEMPT_DOCTYPES or not frappe.db.exists(doctype, name):
        return {"pending": False}
    if not frappe.has_permission(doctype, "read", doc=name) and not _is_ktt():
        return {"pending": False}
    if frappe.db.get_value(doctype, name, "docstatus") != 0 or not is_pending(doctype, name):
        return {"pending": False}
    t = frappe.get_all("ToDo", filters={"reference_type": doctype, "reference_name": name, "status": "Open",
                                        "description": ["like", f"%{MARK}%"]},
                       fields=["assigned_by", "creation"], order_by="creation asc", limit_page_length=1)
    ktt = _is_ktt()
    if _withdrawable(doctype):
        can_w = (not ktt
                 and bool(frappe.has_permission(doctype, "write", doc=name) or frappe.has_permission(doctype, "submit", doc=name)))
    else:  # UX-R9-G3-03: chứng từ qua luồng duyệt — người lập rút lại theo bộ máy duyệt (về Nháp, đóng việc KTT)
        can_w = _engine_can_withdraw(doctype, name)
    return {"pending": True, "is_ktt": ktt, "can_withdraw": can_w,
            "requested_by": frappe.utils.get_fullname(t[0].assigned_by) if t and t[0].assigned_by else None,
            "requested_at": t[0].creation if t else None}


@frappe.whitelist(methods=["POST"])
def withdraw_backdate_request(doctype, name):
    """UX-R8-G3-05: người lập rút lại yêu cầu KTT ghi sổ lùi ngày để sửa — đóng việc của KTT, mở khóa nội dung."""
    _check_doctype(doctype)
    doc = frappe.get_doc(doctype, name)
    if not (frappe.has_permission(doctype, "write", doc=doc) or frappe.has_permission(doctype, "submit", doc=doc)):
        frappe.throw(_("Không có quyền với {0} {1}").format(_label(doctype), name), frappe.PermissionError)
    if doc.docstatus != 0:
        frappe.throw(_("{0} {1} không còn ở trạng thái nháp").format(_label(doctype), name))
    if not is_pending(doctype, name):
        frappe.throw(_("{0} {1} không có yêu cầu ghi sổ lùi ngày đang chờ").format(_label(doctype), name))
    if not _withdrawable(doctype):
        # UX-R9-G3-03: chứng từ qua luồng duyệt (phiếu chi Đã duyệt chờ KTT ghi lùi) — rút lại theo bộ máy duyệt: về Nháp,
        # các lượt duyệt hết hiệu lực, đóng việc KTT; sửa xong trình duyệt lại
        from supplycore.utils import approval as eng
        eng.withdraw(doc)
        _close_todos(doctype, name)
        return {"withdrawn": True, "approval_status": doc.get("approval_status")}
    _close_todos(doctype, name)
    doc.add_comment("Info", _("Rút lại yêu cầu Kế toán trưởng ghi sổ lùi ngày để sửa"))
    return {"withdrawn": True}


def _engine_can_withdraw(doctype, name):
    """UX-R9-G3-03: người xem rút lại được theo bộ máy duyệt (người lập, chứng từ Chờ duyệt / Đã duyệt chưa ghi sổ)."""
    try:
        from supplycore.utils import approval as eng
        return bool(eng.summary(frappe.get_doc(doctype, name)).get("can_withdraw"))
    except Exception:
        return False


@frappe.whitelist(methods=["POST"])
def return_backdate_request(doctype, name, reason):
    """UX-R9-G3-03: Kế toán trưởng trả lại người lập chứng từ đang chờ ghi sổ lùi ngày (kèm lý do) — đóng việc của KTT,
    mở khóa nội dung. Chứng từ qua luồng duyệt chuyển "Từ chối" (người lập sửa rồi trình lại từ bậc 1)."""
    if not _is_ktt():
        frappe.throw(_("Chỉ Kế toán trưởng trả lại chứng từ chờ ghi sổ lùi ngày"), frappe.PermissionError)
    _check_doctype(doctype)
    reason = (reason or "").strip()
    if len(reason) < 5:
        frappe.throw(_("Nhập lý do trả lại (tối thiểu 5 ký tự)"), title=_("Thiếu lý do"))
    frappe.db.sql(f"SELECT name FROM `tab{doctype}` WHERE name = %s FOR UPDATE", name)
    if not frappe.db.exists(doctype, name) or not is_pending(doctype, name):
        frappe.throw(_("{0} {1} không nằm trong danh sách chờ ghi sổ lùi ngày").format(_label(doctype), name))
    doc = frappe.get_doc(doctype, name)
    if doc.docstatus != 0:
        _close_todos(doctype, name)
        frappe.throw(_("{0} {1} đã ghi sổ hoặc đã hủy").format(_label(doctype), name))
    from supplycore.utils import approval as eng
    if eng.is_registered(doctype) and not eng.cfg(doctype).get("post_submit") \
            and doc.get("approval_status") in (eng.PENDING, eng.APPROVED):
        eng._log(doc, eng.LOG_RESET, _("Kế toán trưởng trả lại (chờ ghi sổ lùi ngày): {0}").format(reason),
                 step=eng.current_step(doc) or {})
        eng._set(doc, {"approval_status": eng.REJECTED, "step_started_at": None})
        eng._sync_legacy(doc, reject_reason=reason)
        eng._call_hook(doc, "on_approval_rejected", reason)
    _close_todos(doctype, name)
    msg = _("Kế toán trưởng {0} trả lại {1} {2} (chờ ghi sổ lùi ngày): {3}").format(
        frappe.utils.get_fullname(frappe.session.user), _label(doctype), name, frappe.utils.escape_html(reason[:300]))
    doc.add_comment("Comment", msg)
    if doc.owner and doc.owner != frappe.session.user and doc.owner not in ("Administrator", "Guest"):
        try:
            frappe.get_doc({"doctype": "Notification Log", "for_user": doc.owner, "type": "Alert", "document_type": doctype,
                            "document_name": name, "subject": msg}).insert(ignore_permissions=True)
        except Exception:
            frappe.log_error(title="SupplyCore: báo trả lại ghi sổ lùi ngày")
    return {"returned": True, "approval_status": doc.get("approval_status")}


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
# UX-R8-G3-03: nhãn cột / giá trị Select tiếng Việt như form Vue (meta còn vài nhãn tiếng Anh, giá trị Select lưu tiếng Anh)
PREVIEW_LABELS = {"uom": "ĐVT", "source_bin": "Ô nguồn", "target_bin": "Ô đích", "purchase_invoice": "Hóa đơn",
                  "difference": "Chênh lệch SL", "amount_change": "Chênh lệch giá trị",
                  "total_difference_value": "Tổng chênh lệch giá trị", "entry_type": "Loại giao dịch",
                  "payment_method": "Phương thức"}
PREVIEW_VALUES = {"Material Receipt": "Nhập kho", "Material Issue": "Xuất kho", "Material Transfer": "Chuyển kho",
                  "Manufacture": "Sản xuất", "Repack": "Đóng gói lại", "Bank Transfer": "Chuyển khoản",
                  "Cash": "Tiền mặt", "Check": "Séc", "Cheque": "Séc", "Credit Card": "Thẻ tín dụng", "Other": "Khác"}


def _plabel(df):
    return PREVIEW_LABELS.get(df.fieldname) or _(df.label)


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
        if df.fieldtype == "Select":
            return PREVIEW_VALUES.get(v) or _(v)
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
                header.append({"label": _plabel(df), "value": v, "fieldtype": df.fieldtype})
    tables = []
    for tdf in doc.meta.get_table_fields():
        if tdf.fieldname in PREVIEW_SKIP_TABLES or tdf.hidden:
            continue
        rows = doc.get(tdf.fieldname) or []
        if not rows:
            continue
        cmeta = frappe.get_meta(tdf.options)
        cols = [cmeta.get_field(f) for f in PREVIEW_ROW if cmeta.get_field(f) and not cmeta.get_field(f).hidden]
        tables.append({"label": _(tdf.label), "columns": [{"fieldname": c.fieldname, "label": _plabel(c), "fieldtype": c.fieldtype}
                                                          for c in cols],
                       "rows": [{c.fieldname: _val(r, c) if c.fieldtype == "Select" else r.get(c.fieldname) for c in cols}
                                for r in rows[:300]],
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
