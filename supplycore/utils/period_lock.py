"""F27 — Khóa kỳ kho và kế toán (SC Period Closing).

Kỳ Đã khóa chặn tạo, sửa, hủy chứng từ kho / kế toán có ngày thuộc kỳ (BR04: cả SC GL Entry). Chặn ở hai lớp:
chứng từ nguồn (validate / before_cancel, theo ngày chứng từ) và sổ (SC Stock Ledger Entry, SC GL Entry before_insert).
"""

import frappe
from frappe import _
from frappe.utils import getdate, now

LOCKED = "Đã khóa"
LOCK_ROLES = {"SupplyCore Chief Accountant", "System Manager"}  # UX-D15-02: chỉ KTT khóa / mở kỳ

# doctype → (trường ngày, các trường kho)
DOC_DATES = {
    "SC Purchase Receipt": ("posting_date", ("to_warehouse",)),
    "SC Stock Entry": ("posting_date", ("from_warehouse", "to_warehouse")),
    "SC Stock Reconciliation": ("posting_date", ("warehouse",)),
    "SC Patient Dispensing": ("dispensing_date", ()),
    "SC Disposal Request": ("disposal_date", ("warehouse",)),
    "SC Purchase Invoice": ("invoice_date", ()),
    "SC Payment Entry": ("payment_date", ()),
}


def _closings(fresh=False):
    """fresh=True: đọc thẳng DB (dùng khi chặn ghi / sửa / hủy — HDND-D-01), không qua bộ nhớ đệm."""
    if not frappe.db.table_exists("SC Period Closing"):
        return []
    out = None if fresh else frappe.cache.get_value("sc_period_locks")
    if out is None:
        out = []
        for c in frappe.get_all("SC Period Closing", filters={"docstatus": 1, "status": LOCKED},
                                fields=["name", "from_date", "to_date"]):
            c.warehouses = frappe.get_all("SC User Scope Warehouse", filters={"parent": c.name, "parenttype": "SC Period Closing"},
                                          pluck="warehouse")
            out.append(c)
        if not fresh:
            frappe.cache.set_value("sc_period_locks", out)
    return out


def _delete_cache():
    frappe.cache.delete_value("sc_period_locks")


def clear_cache():
    # HDND-D-01: xóa ngay và xóa lại SAU commit — tiến trình khác đọc DB trước commit rồi ghi đệm giá trị cũ sẽ bị xóa
    _delete_cache()
    try:
        frappe.db.after_commit.add(_delete_cache)
        frappe.db.after_rollback.add(_delete_cache)
    except AttributeError:  # Frappe cũ không có after_commit
        pass


def _store(warehouse):
    if not warehouse:
        return None
    return frappe.get_cached_value("SC Warehouse", warehouse, "sc_parent_store") or warehouse


def locked_by(posting_date, warehouse=None, fresh=False):
    if not posting_date:
        return None
    d = getdate(posting_date)
    for c in _closings(fresh):
        if getdate(c.from_date) <= d <= getdate(c.to_date):
            if not c.warehouses or not warehouse or warehouse in c.warehouses or _store(warehouse) in c.warehouses:
                return c
    return None


def locked_until(warehouse=None):
    cs = [c for c in _closings() if not c.warehouses or not warehouse or warehouse in c.warehouses]
    return max((getdate(c.to_date) for c in cs), default=None)


def check(posting_date, warehouse=None):
    # HDND-D-01: chặn ghi / sửa / hủy luôn đọc kỳ khóa từ DB — khóa có hiệu lực ngay sau khi lưu
    c = locked_by(posting_date, warehouse, fresh=True)
    if c:
        frappe.throw(_("Kỳ {0} – {1} đã khóa ({2}) — không ghi, sửa, hủy chứng từ ngày {3}. Ghi chứng từ điều chỉnh vào kỳ "
                       "hiện tại hoặc đề nghị kế toán trưởng mở lại kỳ.").format(
            getdate(c.from_date).strftime("%d/%m/%Y"), getdate(c.to_date).strftime("%d/%m/%Y"), c.name,
            getdate(posting_date).strftime("%d/%m/%Y")), title=_("Kỳ đã khóa (F27)"))


BACKDATE_EXEMPT_DOCTYPES = ("SC Purchase Invoice",)  # ngày hóa đơn là ngày NCC lập, thường trước ngày nhập máy
BACKDATE_ROLES = {"SupplyCore Chief Accountant", "System Manager"}


class BackdateLimitError(frappe.ValidationError):
    """UX-R6-R6-G3-01: ghi lùi ngày quá giới hạn — cần Kế toán trưởng ghi sổ kèm lý do (luồng duyệt chuyển KTT thay vì kẹt)."""


def _check_posting_window(doc, date):
    """UX-D7-03: khi ghi sổ qua giao diện / API — ngày chứng từ không ở tương lai, không lùi quá
    SupplyCore Settings.backdate_limit_days (trừ Kế toán trưởng / quản trị). Script nhập liệu (không có request) không áp."""
    if not (doc.docstatus == 1 and getattr(doc, "_action", None) == "submit"):
        return
    if not getattr(frappe.local, "request", None) or frappe.session.user == "Administrator":
        return
    if (getattr(doc, "flags", None) or {}).get("sc_skip_backdate"):  # UX-RT-G3-01/02: chứng từ hệ thống sinh (vd phiếu điều chỉnh kiểm kê) mang ngày gốc
        return
    from frappe.utils import date_diff, today
    d = getdate(date)
    if d > getdate(today()):
        frappe.throw(_("Ngày chứng từ {0} ở tương lai — không ghi sổ được").format(d.strftime("%d/%m/%Y")),
                     title=_("Ngày ghi sổ không hợp lệ"))
    if doc.doctype in BACKDATE_EXEMPT_DOCTYPES:
        return
    # UX-R2-G3-04: phiếu kho hệ thống sinh khi đổi trạng thái lô (đề nghị hủy đã duyệt, biên bản kiểm nhập, thu hồi,
    # chuyển biệt trữ) mang ngày nghiệp vụ của chứng từ gốc — chứng từ gốc đã qua duyệt, không áp giới hạn lùi ngày
    if (getattr(doc, "flags", None) or {}).get("sc_status_change"):
        return
    limit = frappe.utils.cint(frappe.db.get_single_value("SupplyCore Settings", "backdate_limit_days"))
    # so với ngày LẬP chứng từ (không phải hôm nay): chứng từ chờ duyệt vài ngày không bị coi là ghi lùi
    base = getdate(doc.creation) if doc.get("creation") else getdate(today())
    if limit > 0 and date_diff(base, d) > limit:
        # UX-V31-Q12 (RT-G3-02 / D7-03, BA chốt 22/12): chỉ Kế toán trưởng ghi lùi quá giới hạn và BẮT BUỘC có lý do
        # (lưu thành bình luận trên chứng từ); vai trò khác bị chặn rõ ràng
        if not (BACKDATE_ROLES & set(frappe.get_roles())):
            frappe.throw(_("Ngày chứng từ {0} lùi quá {1} ngày so với ngày lập {2} — chỉ Kế toán trưởng ghi sổ lùi ngày quá giới hạn. "
                           "Sửa ngày chứng từ hoặc chuyển Kế toán trưởng ghi sổ.").format(
                d.strftime("%d/%m/%Y"), limit, base.strftime("%d/%m/%Y")), BackdateLimitError, title=_("Ghi lùi ngày quá giới hạn"))
        reason = ((getattr(doc, "flags", None) or {}).get("sc_backdate_reason") or "").strip()
        if len(reason) < 5:
            frappe.throw(_("Ngày chứng từ {0} lùi quá {1} ngày so với ngày lập {2}. Nhập lý do ghi lùi ngày (tối thiểu 5 ký tự) để ghi sổ.").format(
                d.strftime("%d/%m/%Y"), limit, base.strftime("%d/%m/%Y")), BackdateLimitError, title=_("Cần lý do ghi lùi ngày"))
        if not (getattr(doc, "flags", None) or {}).get("sc_backdate_logged"):
            doc.flags.sc_backdate_logged = True
            frappe.get_doc({"doctype": "Comment", "comment_type": "Info", "reference_doctype": doc.doctype,
                            "reference_name": doc.name, "comment_email": frappe.session.user,
                            "content": _("Kế toán trưởng ghi lùi ngày {0} (lùi {1} ngày so với ngày lập {2}). Lý do: {3}").format(
                                d.strftime("%d/%m/%Y"), date_diff(base, d), base.strftime("%d/%m/%Y"),
                                frappe.utils.escape_html(reason))}).insert(ignore_permissions=True)
            # UX-R6-R6-G3-01: KTT ghi sổ (nút Ghi sổ trên chứng từ hoặc màn Chờ tôi duyệt) → đóng việc "Ghi sổ lùi ngày"
            from supplycore.utils.backdate_post import _close_todos
            _close_todos(doc.doctype, doc.name)


def backdate_exceeded(doc):
    """UX-R6-R6-G3-01: ngày chứng từ lùi quá giới hạn so với ngày lập? Trả dict(date, base, limit, days) hoặc None."""
    from frappe.utils import date_diff, today
    spec = DOC_DATES.get(doc.doctype)
    if not spec or doc.doctype in BACKDATE_EXEMPT_DOCTYPES or not doc.get(spec[0]):
        return None
    limit = frappe.utils.cint(frappe.db.get_single_value("SupplyCore Settings", "backdate_limit_days"))
    d = getdate(doc.get(spec[0]))
    base = getdate(doc.creation) if doc.get("creation") else getdate(today())
    if limit > 0 and date_diff(base, d) > limit:
        return frappe._dict(date=d, base=base, limit=limit, days=date_diff(base, d))
    return None


def check_doc(doc, method=None):
    """Hook validate / before_cancel cho chứng từ nguồn (AC01)."""
    spec = DOC_DATES.get(doc.doctype)
    if not spec or doc.flags.ignore_period_lock:
        return
    field, whs = spec
    date = doc.get(field)
    if doc.doctype == "SC Disposal Request" and not date:
        return  # chưa thực hiện hủy
    if not date:
        return
    warehouses = [doc.get(w) for w in whs if doc.get(w)] or [None]
    _check_posting_window(doc, date)
    for w in warehouses:
        check(date, w)
    if doc.doctype in ("SC Purchase Receipt",):
        for r in doc.get("items") or []:
            if r.get("warehouse"):
                check(date, r.warehouse)
    # sửa: cả ngày cũ cũng không được thuộc kỳ khóa
    if not doc.is_new() and method == "validate":
        before = doc.get_doc_before_save()
        if before and before.get(field) and str(before.get(field)) != str(date):
            for w in warehouses:
                check(before.get(field), w)


def check_sle(doc, method=None):
    check(doc.posting_date, doc.warehouse)


def check_gl(doc, method=None):
    check(doc.posting_date)


# ---------------------------------------------------------------------------
# Khóa / mở kỳ
# ---------------------------------------------------------------------------
def _ensure_role():
    if frappe.session.user != "Administrator" and not LOCK_ROLES & set(frappe.get_roles()):
        frappe.throw(_("Chỉ kế toán trưởng khóa / mở kỳ"), frappe.PermissionError)


def validate_closing(doc):
    if getdate(doc.from_date) > getdate(doc.to_date):
        frappe.throw(_("Từ ngày phải trước đến ngày"))
    overlap = frappe.db.sql("""SELECT name FROM `tabSC Period Closing` WHERE docstatus = 1 AND name != %s
        AND from_date <= %s AND to_date >= %s""", (doc.name or "", doc.to_date, doc.from_date), pluck=True)
    if overlap and not doc.warehouses:
        frappe.throw(_("Trùng kỳ đã có: {0}").format(", ".join(overlap)))
    if doc.docstatus == 0:
        doc.status = "Mở"


def _d(v):
    return getdate(v).strftime("%d/%m/%Y") if v else ""


def _log_line(doc, action, ts):
    from frappe.utils import format_datetime
    name = frappe.db.get_value("User", frappe.session.user, "full_name") or frappe.session.user
    line = f"{format_datetime(ts, 'dd/MM/yyyy HH:mm')} · {action} · {name}"
    old = frappe.db.get_value(doc.doctype, doc.name, "lock_log") or ""
    return (old + "\n" + line).strip()


def lock(doc):
    _ensure_role()
    # UX-RT-G4-04: chỉ khóa kỳ đã ghi sổ — lần đầu (đang ghi sổ) hoặc khóa lại kỳ đang "Mở lại"
    if doc.docstatus != 1 or doc.get_db_value("status") not in ("Mở", "Mở lại", None, ""):
        frappe.throw(_("Chỉ khóa lại kỳ đã ghi sổ và đang ở trạng thái Mở lại"), title=_("Không khóa được"))
    ts = now()
    doc.db_set({"status": LOCKED, "closed_by": frappe.session.user, "closed_on": ts,
                "lock_log": _log_line(doc, _("Khóa"), ts)})
    clear_cache()
    doc.add_comment("Info", _("Khóa kỳ {0} – {1}").format(_d(doc.from_date), _d(doc.to_date)))  # UX-R4-G4-08: dd/mm/yyyy
    return LOCKED


def reopen(doc, reason=None):
    """E1: mở lại kỳ có lý do, ghi log."""
    _ensure_role()
    if not (reason or "").strip():
        frappe.throw(_("Nhập lý do mở lại kỳ"))
    if doc.docstatus != 1 or doc.status != LOCKED:
        frappe.throw(_("Kỳ chưa khóa"))
    ts = now()
    # UX-V10-03 (F27-E1): ghi ai mở lại, lúc nào; mỗi lần khóa / mở lại thêm một dòng nhật ký
    doc.db_set({"status": "Mở lại", "reopen_reason": reason.strip(), "reopened_by": frappe.session.user, "reopened_on": ts,
                "lock_log": _log_line(doc, _("Mở lại — {0}").format(reason.strip()), ts)})
    clear_cache()
    doc.add_comment("Info", _("Mở lại kỳ: {0}").format(reason.strip()))
    return "Mở lại"


def before_cancel_closing(doc):
    """UX-D15-01: hủy kỳ khóa = mở kỳ → cùng quyền và phải có lý do + nhật ký như Mở lại."""
    _ensure_role()
    reason = (doc.flags.get("cancel_reason") or "").strip()
    if not reason and getattr(frappe.local, "request", None) and frappe.session.user != "Administrator":
        frappe.throw(_("Hủy kỳ khóa phải nhập lý do — dùng nút \"Hủy\" trên trang kỳ khóa sổ và ghi lý do."),
                     title=_("Thiếu lý do hủy"))
    ts = now()
    label = _("Hủy kỳ khóa — {0}").format(reason) if reason else _("Hủy kỳ khóa")
    doc.db_set("lock_log", _log_line(doc, label, ts), update_modified=False)


def after_cancel_closing(doc):
    clear_cache()
    doc.add_comment("Info", _("Hủy kỳ khóa {0} – {1}").format(_d(doc.from_date), _d(doc.to_date)))  # UX-R4-G4-08: dd/mm/yyyy
