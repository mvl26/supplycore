"""API bộ máy duyệt (F03) cho SPA và app di động."""

import json

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, get_datetime, now_datetime

from supplycore.utils import approval as eng


def _doc(doctype, name, ptype="read"):
    if not eng.is_registered(doctype):
        frappe.throw(_("{0} không dùng quy trình duyệt").format(doctype))
    doc = frappe.get_doc(doctype, name)
    doc.check_permission(ptype)
    return doc



def _party_label(field, value):
    """UX-V42-06: NCC hiện tên kèm mã thay vì chỉ mã."""
    if field == "supplier" and value:
        nm = frappe.db.get_value("SC Supplier", value, "supplier_name")
        return f"{nm} ({value})" if nm and nm != value else value
    return value

@frappe.whitelist()
def info(doctype, name):
    """Trạng thái duyệt + quyền của người xem (khối Phê duyệt trên chứng từ)."""
    if not eng.is_registered(doctype):
        return {"enabled": False}
    return eng.summary(_doc(doctype, name))


BUSY_ERRORS = (frappe.QueryDeadlockError, frappe.QueryTimeoutError, frappe.TimestampMismatchError)


def _busy():
    """UX-D12-05: thao tác đồng thời (deadlock / hết thời gian chờ khóa / bản đã đổi) → báo tiếng Việt, không lỗi 500."""
    frappe.db.rollback()
    frappe.clear_last_message()
    frappe.throw(_(eng.BUSY_MSG), title=_("Đang có người thao tác"))


def _out(doctype, name):
    out = eng.summary(frappe.get_doc(doctype, name))
    if frappe.local.flags.get("sc_backdate_handoff"):  # UX-R6-R6-G3-01: đã duyệt, chờ KTT ghi sổ lùi ngày
        out["backdate_handoff"] = 1
    err = frappe.local.flags.get("sc_post_error")
    if err:  # UX-D15-03: duyệt xong nhưng ghi sổ không được — giao diện báo lỗi, không báo "Đã duyệt"
        out["post_error"] = err
        out["post_error_text"] = frappe.local.flags.get("sc_post_error_text")
        # UX-R4-G4-07: giao diện tự báo post_error_text — bỏ lỗi gốc + msgprint trùng khỏi _server_messages (trước hiện 3 lần)
        import json as _json
        def _dup(m):
            try:
                o = _json.loads(m) if isinstance(m, str) else m
            except Exception:
                return False
            t = str((o or {}).get("message") or "")
            return bool((o or {}).get("raise_exception")) or (o or {}).get("title") == _("Ghi sổ không được") or (err and err[:60] in t)
        frappe.local.message_log = [m for m in (frappe.local.message_log or []) if not _dup(m)]
    return out


@frappe.whitelist(methods=["POST"])
def submit_for_approval(doctype, name):
    try:
        doc = _doc(doctype, name, "write")
        if eng.cfg(doctype).get("post_submit") and doc.docstatus == 0:
            # UX-V20-01: Yêu cầu vật tư duyệt sau khi submit — on_submit gọi bộ máy duyệt
            doc.submit()
        else:
            frappe.db.sql(f"SELECT name FROM `tab{doctype}` WHERE name = %s FOR UPDATE", name)  # UX-D6-11
            doc.reload()
            eng.start(doc)
    except BUSY_ERRORS:
        _busy()
    return _out(doctype, name)


@frappe.whitelist(methods=["POST"])
def approve(doctype, name, comment=None, expected_step=None, backdate_reason=None):
    if (backdate_reason or "").strip():  # UX-R6-R6-G3-01: KTT duyệt bậc cuối kèm lý do ghi lùi ngày (period_lock kiểm vai KTT)
        frappe.local.flags.sc_backdate_reason = backdate_reason.strip()
    try:
        doc = _doc(doctype, name)
        eng.approve(doc, comment, expected_step=expected_step)  # UX-D6-11: khóa + kiểm lại bậc trong bộ máy
    except BUSY_ERRORS:
        _busy()
    return _out(doctype, name)


@frappe.whitelist(methods=["POST"])
def reject(doctype, name, comment=None, expected_step=None):
    try:
        doc = _doc(doctype, name)
        # Giữ hành vi nghiệp vụ riêng (MR đổi status, PO báo người lập) qua hook trong bộ máy
        eng.reject(doc, comment, expected_step=expected_step)
    except BUSY_ERRORS:
        _busy()
    return _out(doctype, name)


@frappe.whitelist(methods=["POST"])
def withdraw(doctype, name):
    """UX-V15-02: người lập rút lại để sửa."""
    doc = _doc(doctype, name)
    doc.flags.in_approval = True
    res = eng.withdraw(doc)
    if eng.cfg(doctype).get("post_submit") and res and res != eng.DRAFT:
        # UX-V23-04: bản sửa đổi nháp mới — giao diện mở bản này
        out = eng.summary(frappe.get_doc(doctype, res))
        out["amended_to"] = res
        return out
    return eng.summary(frappe.get_doc(doctype, name))


@frappe.whitelist(methods=["POST"])
def return_to_owner(doctype, name, comment=None):
    """UX-V10-01: trả về người lập chứng từ đã duyệt nhưng chưa ghi sổ được."""
    doc = _doc(doctype, name)
    doc.flags.in_approval = True
    eng.return_to_owner(doc, comment)
    return eng.summary(frappe.get_doc(doctype, name))


def _pending_rows(user, doctype=None):
    roles = set(frappe.get_roles(user))
    delegated = {}
    for d in eng.active_delegations(user):
        for r in ([d.role] if d.role else frappe.get_roles(d.delegator)):
            delegated.setdefault(r, d.delegator)
    out = []
    for dt, c in eng.REGISTRY.items():
        if doctype and dt != doctype:
            continue
        if not frappe.has_permission(dt, "read", user=user):
            continue
        amount_f, party_f, wh_f = c.get("amount"), c.get("party"), c.get("warehouse")
        fields = ["name", "owner", "current_step", "approval_steps", "step_started_at", "approval_rule", "docstatus"]
        fields += [f for f in (amount_f, party_f, wh_f) if f]
        try:
            rows = frappe.get_list(dt, filters={"approval_status": eng.PENDING, "docstatus": ["<", 2]},
                                   fields=list(dict.fromkeys(fields)), limit_page_length=500, user=user,
                                   order_by="step_started_at asc")
        except frappe.PermissionError:
            continue
        for r in rows:
            steps = json.loads(r.approval_steps or "[]")
            step = next((s for s in steps if cint(s["step_no"]) == cint(r.current_step)), None)
            if not step or (step["role"] not in roles and step["role"] not in delegated and user != "Administrator"):
                continue
            doc = frappe.get_doc(dt, r.name)
            ok, behalf, _reason = eng.check_can_approve(doc, user)
            if not ok:
                continue
            due = add_to_date(get_datetime(r.step_started_at), hours=cint(step.get("sla_hours")) or 24) \
                if r.step_started_at else None
            out.append({
                "doctype": dt, "label": c.get("label"), "name": r.name, "owner": r.owner,
                "owner_name": eng._full_name(r.owner), "amount": r.get(amount_f) if amount_f else None,
                "party": _party_label(party_f, r.get(party_f)) if party_f else None, "warehouse": r.get(wh_f) if wh_f else None,
                "step_no": step["step_no"], "steps_total": len(steps), "role": step["role"],
                "step_started_at": r.step_started_at, "due_at": due, "overdue": bool(due and due < now_datetime()),
                "on_behalf_of": behalf,
            })
    if not doctype or doctype == "SC Receiving Inspection Record":
        out += _council_rows(user)
    if not doctype or doctype == "SC Stock Reconciliation":
        out += _sr_review_rows(user)  # UX-R6-G2-06
    out.sort(key=lambda x: (not x["overdue"], str(x["step_started_at"] or "")))
    return out


def _sr_review_rows(user):
    """UX-R6-G2-06 (Q5): phiếu điều chỉnh tồn nháp người lập đã gửi duyệt cho người này (mở phiếu → Ghi sổ / Từ chối)."""
    from supplycore.m9_stocktake.doctype.sc_stock_reconciliation.sc_stock_reconciliation import review_rows
    return [{"doctype": "SC Stock Reconciliation", "label": _("Phiếu điều chỉnh tồn"), "name": r.name, "owner": r.owner,
             "owner_name": eng._full_name(r.owner), "amount": r.total_difference_value, "party": None,
             "warehouse": r.warehouse, "step_no": 1, "steps_total": 1, "role": "SupplyCore Manager",
             "step_started_at": r.creation, "due_at": None, "overdue": False, "on_behalf_of": None}
            for r in review_rows(user)]


def _council_rows(user):
    """UX-V28-02: biên bản kiểm nhập đang chờ thành viên này xác nhận (Chủ tịch: khi các thành viên khác đã xác nhận đủ)."""
    from supplycore.utils.inspection_record import WAITING, CHAIR, min_members

    rows = frappe.db.sql("""SELECT r.name, r.owner, r.supplier, r.modified, m.role_in_council
        FROM `tabSC Receiving Inspection Record` r JOIN `tabSC Inspection Record Member` m ON m.parent = r.name
        WHERE r.docstatus = 0 AND r.status = %s AND m.member = %s AND IFNULL(m.confirmed, 0) = 0""", (WAITING, user), as_dict=True)
    out = []
    for r in rows:
        if r.role_in_council == CHAIR:
            done = frappe.db.count("SC Inspection Record Member", {"parent": r.name, "confirmed": 1})
            if done + 1 < min_members():
                continue
        out.append({"doctype": "SC Receiving Inspection Record", "label": _("Biên bản kiểm nhập"), "name": r.name,
                    "owner": r.owner, "owner_name": eng._full_name(r.owner), "amount": None, "party": _party_label("supplier", r.supplier),
                    "warehouse": None, "step_no": 1, "steps_total": 1, "role": "SupplyCore Council Member",
                    "step_started_at": r.modified, "due_at": None, "overdue": False, "on_behalf_of": None})
    return out


@frappe.whitelist()
def my_pending(doctype=None, warehouse=None, overdue=0):
    """Trang "Chờ tôi duyệt": chứng từ đang ở bậc mà người xem duyệt được."""
    rows = _pending_rows(frappe.session.user, doctype or None)
    if warehouse:
        rows = [r for r in rows if r["warehouse"] == warehouse]
    if cint(overdue):
        rows = [r for r in rows if r["overdue"]]
    return {"rows": rows, "doctypes": [{"doctype": dt, "label": c["label"]} for dt, c in eng.REGISTRY.items()]
            + [{"doctype": "SC Receiving Inspection Record", "label": _("Biên bản kiểm nhập")},
               {"doctype": "SC Stock Reconciliation", "label": _("Phiếu điều chỉnh tồn")}]}  # UX-R6-G2-06


@frappe.whitelist()
def my_pending_count():
    rows = _pending_rows(frappe.session.user)
    return {"count": len(rows), "overdue": sum(1 for r in rows if r["overdue"])}


_STUCK_ROLES = {"SupplyCore Manager", "SupplyCore Chief Accountant", "System Manager"}


@frappe.whitelist()
def approved_but_draft():
    """UX-V31-D9-06: chứng từ "Đã duyệt" mà vẫn nháp (docstatus 0) — duyệt bậc cuối nhưng ghi sổ không thành.
    Chỉ loại chứng từ tự ghi sổ khi duyệt xong (auto_submit); danh sách đúng phải rỗng. Cho Trưởng phòng VT / Kế toán trưởng."""
    user = frappe.session.user
    if user != "Administrator" and not (_STUCK_ROLES & set(frappe.get_roles(user))):
        frappe.throw(_("Chỉ Trưởng phòng VT / Kế toán trưởng xem báo cáo này"), frappe.PermissionError)
    out = []
    for dt, c in eng.REGISTRY.items():
        if not c.get("auto_submit") or c.get("post_submit"):
            continue
        meta = frappe.get_meta(dt)
        if not meta.has_field("approval_status") or not meta.is_submittable:
            continue
        amount_f, party_f = c.get("amount"), c.get("party")
        fields = ["name", "owner", "modified"] + [f for f in (amount_f, party_f) if f and meta.has_field(f)]
        for r in frappe.get_all(dt, filters={"approval_status": eng.APPROVED, "docstatus": 0},
                                fields=list(dict.fromkeys(fields)), order_by="modified desc", limit_page_length=500):
            # UX-R6-R6-G3-01: chứng từ đang chờ KTT ghi sổ lùi ngày nằm ở bảng riêng (backdate_queue), không coi là kẹt
            if frappe.db.exists("ToDo", {"reference_type": dt, "reference_name": r.name, "status": "Open",
                                         "description": ["like", "%[Ghi sổ lùi ngày]%"]}):
                continue
            last = frappe.get_all("SC Approval Log", filters={"parenttype": dt, "parent": r.name},
                                  fields=["user", "creation"], order_by="creation desc", limit=1) \
                if frappe.db.exists("DocType", "SC Approval Log") else []
            out.append({"doctype": dt, "label": c.get("label"), "name": r.name, "owner_name": eng._full_name(r.owner),
                        "amount": r.get(amount_f) if amount_f else None,
                        "party": _party_label(party_f, r.get(party_f)) if party_f else None,
                        "approved_by": eng._full_name(last[0].user) if last and last[0].get("user") else None,
                        "modified": r.modified})
    return {"rows": out}
