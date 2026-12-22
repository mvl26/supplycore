"""F11 — Hồ sơ năng lực và giấy tờ nhà cung cấp.

- validate_supplier: chuẩn hóa dòng giấy tờ, tệp riêng tư (BR04), thay thế bản cũ (BR01), tính sc_doc_status,
  đổi tài khoản ngân hàng → chờ KT xác nhận (BR03)
- verify_document: xác minh / từ chối (BR02, E2)
- check_po / warn_pr / check_payment: chặn đặt hàng (E1, E4), cảnh báo nhận hàng, chặn thanh toán (AC04)
- daily_check: cảnh báo supplier_doc_expiry, cập nhật trạng thái
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, getdate, nowdate, now, now_datetime

from supplycore.utils import settings

VERIFIED, PENDING, REJECTED = "Đã xác minh", "Chờ xác minh", "Từ chối"
APPROVER_ROLES = {"SupplyCore Manager", "System Manager"}
ACCOUNTANT_ROLES = {"SupplyCore Accountant", "SupplyCore Chief Accountant", "System Manager"}  # UX-RT-G4-02: KTT xác nhận được TK ngân hàng
ALERT = "supplier_doc_expiry"


def _doc_types():
    return {d.name: d for d in frappe.get_all("SC Supplier Doc Type",
                                               fields=["name", "applies_to", "is_mandatory", "has_expiry", "warn_days"])}


def applicable(sup, dtype) -> bool:
    a = dtype.applies_to or "Tất cả"
    return (a == "Tất cả" or (a == "NCC TBYT" and cint(sup.get("sc_supplies_device")))
            or (a == "NCC hóa chất" and cint(sup.get("sc_supplies_chemical")))
            or (a == "Hãng nước ngoài" and sup.get("sc_supplier_type") in ("Hãng", "Nhập khẩu")))


def compute_status(sup, on_date=None):
    """→ (status, blocked, missing_labels). Đủ khi mọi giấy tờ bắt buộc áp dụng đều Đã xác minh và còn hạn."""
    d = getdate(on_date or nowdate())
    types = _doc_types()
    rows = sup.get("supplier_documents") or []
    missing, expired, expiring = [], [], []
    for name, t in types.items():
        if not t.is_mandatory or not applicable(sup, t):
            continue
        ok = [r for r in rows if r.doc_type == name and r.verify_status == VERIFIED
              and (not t.has_expiry or (r.expiry_date and getdate(r.expiry_date) >= d))]
        if not ok:
            had = [r for r in rows if r.doc_type == name and r.verify_status == VERIFIED]
            (expired if had else missing).append(name)
            continue
        latest = max(getdate(r.expiry_date) for r in ok) if t.has_expiry else None
        if latest and (latest - d).days <= cint(t.warn_days or settings.get("supplier_doc_warning_days") or 60):
            expiring.append(name)
    if expired:
        status = "Hết hạn"
    elif missing:
        status = "Thiếu"
    elif expiring:
        status = "Sắp hết hạn"
    else:
        status = "Đủ"
    labels = [*(_("{0} (hết hạn)").format(x) for x in expired), *missing]
    return status, 1 if (missing or expired) else 0, labels


def _same(f, a, b):
    """UX-V64-01: so sánh theo giá trị — ngày từ giao diện là chuỗi, trong CSDL là date."""
    if f in ("issue_date", "expiry_date"):
        return (getdate(a) if a else None) == (getdate(b) if b else None)
    return (str(a).strip() if a not in (None, "") else None) == (str(b).strip() if b not in (None, "") else None)


def validate_supplier(doc, method=None):
    me = frappe.session.user
    today = getdate(nowdate())
    types = _doc_types()
    before = None if doc.is_new() else doc.get_doc_before_save()
    old_rows = {r.name: r for r in (before.get("supplier_documents") if before else [])}
    for r in doc.get("supplier_documents") or []:
        t = types.get(r.doc_type)
        if r.issue_date and getdate(r.issue_date) > today:
            frappe.throw(_("Dòng {0}: ngày cấp không được sau hôm nay").format(r.idx))
        if t and t.has_expiry and not r.expiry_date:
            frappe.throw(_("Dòng {0}: {1} phải có ngày hết hạn").format(r.idx, r.doc_type))
        if r.expiry_date and r.issue_date and getdate(r.expiry_date) <= getdate(r.issue_date):
            frappe.throw(_("Dòng {0}: ngày hết hạn phải sau ngày cấp").format(r.idx))
        old = old_rows.get(r.name)
        # UX-V10-08: giấy tờ thêm mới hoặc sửa nội dung phải kèm tệp (dòng chuyển từ hồ sơ cũ chưa có tệp vẫn giữ nguyên)
        changed = not old or any(not _same(f, old.get(f), r.get(f)) for f in ("doc_type", "doc_no", "issue_date", "expiry_date"))
        if changed and not r.attachment and not doc.flags.ignore_mandatory:
            frappe.throw(_("Dòng {0}: {1} phải đính kèm tệp (bản chụp giấy tờ)").format(r.idx, r.doc_type or ""), title=_("Thiếu tệp giấy tờ"))
        if not old:
            r.uploaded_by = r.uploaded_by or me
            r.verify_status = PENDING
            r.verified_by = r.verified_on = r.reject_reason = None
        else:
            # BR02: trạng thái xác minh chỉ đổi qua verify_document; sửa nội dung → xác minh lại
            r.verify_status, r.verified_by, r.verified_on = old.verify_status, old.verified_by, old.verified_on
            # UX-V65-10: cơ quan cấp và phạm vi ủy quyền cũng là nội dung pháp lý của giấy tờ → xác minh lại
            if any(not _same(f, old.get(f), r.get(f)) for f in ("doc_type", "doc_no", "issued_by", "issue_date", "expiry_date",
                                                                  "scope_note", "attachment")):
                r.verify_status, r.verified_by, r.verified_on, r.uploaded_by = PENDING, None, None, me
        r.attachment = _make_private(r.attachment, doc)
    _notify_new_rows(doc, [r for r in doc.get("supplier_documents") or [] if r.name not in old_rows])
    # BR03: đổi tài khoản ngân hàng → chờ KT xác nhận
    if before and any((before.get(f) or "") != (doc.get(f) or "") for f in ("bank_name", "bank_account_no", "bank_account_holder")):
        doc.bank_verified, doc.bank_verified_by, doc.bank_verified_on = 0, None, None
        doc.add_comment("Info", _("Đổi tài khoản ngân hàng: {0} / {1} → {2} / {3}. Chờ kế toán xác nhận.").format(
            before.get("bank_name") or "", before.get("bank_account_no") or "", doc.bank_name or "", doc.bank_account_no or ""))
    elif not before:
        doc.bank_verified, doc.bank_verified_by, doc.bank_verified_on = 0, None, None
    else:  # UX-D10-08: xác nhận tài khoản chỉ qua nút Xác nhận của kế toán (confirm_bank), không sửa tay khi lưu
        doc.bank_verified, doc.bank_verified_by, doc.bank_verified_on = (before.get("bank_verified"), before.get("bank_verified_by"),
                                                                        before.get("bank_verified_on"))
    _refresh(doc)


def _refresh(doc):
    status, blocked, missing = compute_status(doc)
    doc.sc_doc_status, doc.sc_is_blocked, doc.sc_doc_missing = status, blocked, ", ".join(missing)


def _make_private(url, doc=None):
    """BR04: tệp giấy tờ NCC là riêng tư. UX-V19-01/02: trả đường dẫn riêng tư để cập nhật dòng giấy tờ."""
    from supplycore.utils.private_files import make_private
    return make_private(url, doc, "supplier_documents")


def _notify_new_rows(doc, rows):
    """Luồng chính (2): ToDo cho người duyệt khi có giấy tờ mới."""
    if not rows or doc.is_new() and not doc.name:
        return
    approvers = [u for u in frappe.get_all("Has Role", filters={"role": ["in", list(APPROVER_ROLES - {"System Manager"})],
                                                                 "parenttype": "User"}, pluck="parent", distinct=True)
                 if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")]
    desc = _("Xác minh giấy tờ NCC {0}: {1}").format(doc.supplier_name, ", ".join(f"{r.doc_type} {r.doc_no}" for r in rows))
    targets = [u for u in approvers[:10] if u != frappe.session.user]
    if doc.is_new() or not frappe.db.exists("SC Supplier", doc.name):
        # UX-RT-G1-M1-3: NCC mới tạo kèm giấy tờ — ToDo.on_update gọi get_doc NCC chưa lưu → tạo ToDo sau khi lưu xong
        name, user = doc.name, frappe.session.user
        def _later():
            try:
                _make_todos(name, desc, targets, user)
            except Exception:
                frappe.log_error(title="SupplyCore: ToDo giấy tờ NCC")
        frappe.db.after_commit.add(_later)
        return
    _make_todos(doc.name, desc, targets, frappe.session.user, commit=False)


def _make_todos(name, desc, targets, assigned_by, commit=True):
    for u in targets:
        frappe.get_doc({"doctype": "ToDo", "allocated_to": u, "reference_type": "SC Supplier", "reference_name": name,
                        "description": desc, "priority": "Medium", "assigned_by": assigned_by}).insert(ignore_permissions=True)
    if commit and targets:
        frappe.db.commit()


@frappe.whitelist(methods=["POST"])
def verify_document(supplier, row, status, reason=None):
    """BR02: chỉ người có quyền duyệt; người tải lên không tự xác minh. E2: từ chối bắt buộc lý do."""
    if status not in (VERIFIED, REJECTED):
        frappe.throw(_("Trạng thái không hợp lệ"))
    if not (APPROVER_ROLES & set(frappe.get_roles())) and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ Quản lý kho / Trưởng phòng Vật tư được xác minh giấy tờ"), frappe.PermissionError)
    doc = frappe.get_doc("SC Supplier", supplier)
    r = next((x for x in doc.supplier_documents if x.name == row), None)
    if not r:
        frappe.throw(_("Không tìm thấy giấy tờ"))
    # UX-V11-02: kể cả Administrator — người tải lên không tự xác minh (BA không có ngoại lệ)
    if r.uploaded_by == frappe.session.user:
        frappe.throw(_("Người tải giấy tờ lên không được tự xác minh"), frappe.PermissionError)
    if status == VERIFIED and not r.attachment:  # UX-V11-07: không có bản chụp thì không xác minh được
        frappe.throw(_("Giấy tờ chưa có tệp đính kèm — yêu cầu NCC bổ sung bản chụp trước khi xác minh"))
    if status == REJECTED and not (reason or "").strip():
        frappe.throw(_("Nhập lý do từ chối"))
    frappe.db.set_value("SC Supplier Document", r.name, {
        "verify_status": status, "verified_by": frappe.session.user, "verified_on": nowdate(),
        "reject_reason": reason if status == REJECTED else None})
    if status == VERIFIED:  # BR01: bản cũ cùng loại → Thay thế
        for o in doc.supplier_documents:
            if o.name != r.name and o.doc_type == r.doc_type and o.verify_status == VERIFIED and not o.replaced:
                frappe.db.set_value("SC Supplier Document", o.name, "replaced", 1)
    doc.reload()
    _refresh(doc)
    frappe.db.set_value("SC Supplier", doc.name, {"sc_doc_status": doc.sc_doc_status, "sc_is_blocked": doc.sc_is_blocked,
                                                  "sc_doc_missing": doc.sc_doc_missing})
    doc.add_comment("Info", _("{0} {1} {2}{3}").format(status, r.doc_type, r.doc_no, f": {reason}" if reason else ""))
    for t in frappe.get_all("ToDo", filters={"reference_type": "SC Supplier", "reference_name": doc.name, "status": "Open",
                                             "allocated_to": frappe.session.user}, pluck="name"):
        frappe.db.set_value("ToDo", t, "status", "Closed")
    if status == REJECTED and r.uploaded_by:
        _notify(r.uploaded_by, doc, _("Giấy tờ {0} {1} của {2} bị từ chối: {3}").format(r.doc_type, r.doc_no, doc.supplier_name, reason))
    return {"sc_doc_status": doc.sc_doc_status, "sc_is_blocked": doc.sc_is_blocked}


def _notify(user, doc, subject):
    try:
        frappe.get_doc({"doctype": "Notification Log", "for_user": user, "type": "Alert", "subject": subject,
                        "document_type": "SC Supplier", "document_name": doc.name}).insert(ignore_permissions=True)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "F11 notify")


def bank_last_editor(supplier):
    """UX-R2-G3-06: người nhập / đổi tài khoản ngân hàng gần nhất (bình luận "Đổi tài khoản ngân hàng", không có thì người
    tạo NCC nếu tài khoản có từ lúc tạo)."""
    c = frappe.db.sql("""SELECT owner FROM `tabComment` WHERE reference_doctype = 'SC Supplier' AND reference_name = %s
        AND comment_type = 'Info' AND content LIKE %s ORDER BY creation DESC LIMIT 1""", (supplier, "Đổi tài khoản ngân hàng%"))
    if c:
        return c[0][0]
    return frappe.db.get_value("SC Supplier", supplier, "owner")


@frappe.whitelist(methods=["POST"])
def confirm_bank(supplier):
    """BR03: KT xác nhận tài khoản ngân hàng."""
    if not (ACCOUNTANT_ROLES & set(frappe.get_roles())) and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ kế toán được xác nhận tài khoản ngân hàng"), frappe.PermissionError)
    editor = bank_last_editor(supplier)
    if editor and editor == frappe.session.user and frappe.session.user != "Administrator":
        # UX-R2-G3-06: tách người — người nhập / đổi tài khoản không tự xác nhận (chống đổi TK nhận tiền)
        frappe.throw(_("Bạn vừa nhập / đổi tài khoản ngân hàng của NCC này — cần kế toán khác hoặc Kế toán trưởng xác nhận."),
                     frappe.PermissionError, title=_("Cần người thứ hai xác nhận"))
    frappe.db.set_value("SC Supplier", supplier, {"bank_verified": 1, "bank_verified_by": frappe.session.user,
                                                  "bank_verified_on": now()})
    frappe.get_doc("SC Supplier", supplier).add_comment("Info", _("Kế toán xác nhận tài khoản ngân hàng"))
    return True


# ---------------------------------------------------------------------------
# Chặn / cảnh báo trên chứng từ
# ---------------------------------------------------------------------------
def supplier_problem(supplier):
    sup = frappe.get_doc("SC Supplier", supplier)
    status, blocked, missing = compute_status(sup)
    return blocked, missing


def _sname(supplier):
    return frappe.get_cached_value("SC Supplier", supplier, "supplier_name") or supplier


def po_doc_warning(doc):
    """UX-V10-01: (chặn?, câu cảnh báo) — dùng khi lưu, trình duyệt và trong khung Phê duyệt."""
    if not doc.get("supplier"):
        return False, None
    blocked, missing = supplier_problem(doc.supplier)
    if not blocked:
        return False, None
    hard = cint(settings.get("require_supplier_docs"))
    msg = _("NCC {0} thiếu hoặc hết hạn giấy tờ bắt buộc: {1}").format(_sname(doc.supplier), ", ".join(missing))
    msg += _(" — đơn sẽ không phát hành được cho tới khi NCC bổ sung giấy tờ") if hard else _(" — vẫn phát hành được (cấu hình chỉ cảnh báo)")
    return bool(hard), msg


def check_po_before_approval(doc):
    """UX-V10-01: cấu hình chặn → không cho trình duyệt đơn của NCC thiếu giấy tờ (trước đây chỉ chặn khi phát hành, sau khi đã duyệt)."""
    hard, msg = po_doc_warning(doc)
    if hard:
        frappe.throw(msg, title=_("Hồ sơ NCC chưa đủ (F11)"))


def check_po(doc, method=None):
    """E1/E4 + AC01: submit PO cho NCC thiếu/hết hạn giấy tờ bắt buộc."""
    if not doc.get("supplier"):
        return
    blocked, missing = supplier_problem(doc.supplier)
    if not blocked:
        return
    msg = _("NCC {0} thiếu hoặc hết hạn giấy tờ bắt buộc: {1}").format(_sname(doc.supplier), ", ".join(missing))
    if cint(settings.get("require_supplier_docs")):
        frappe.throw(msg, title=_("Hồ sơ NCC chưa đủ (F11)"))
    frappe.msgprint(msg, indicator="orange", alert=True)


def warn_on_draft_po(doc, method=None):
    if doc.docstatus == 0 and doc.get("supplier") and not doc.flags.in_submit:
        blocked, missing = supplier_problem(doc.supplier)
        if blocked:
            frappe.msgprint(_("NCC {0} thiếu hoặc hết hạn: {1}").format(_sname(doc.supplier), ", ".join(missing)),
                            indicator="orange", alert=True)


def warn_pr(doc, method=None):
    """E1: PO đã gửi vẫn nhận hàng, có cảnh báo trên phiếu nhận."""
    if doc.docstatus == 0 and doc.get("supplier"):
        blocked, missing = supplier_problem(doc.supplier)
        if blocked:
            frappe.msgprint(_("Lưu ý: NCC {0} đang thiếu hoặc hết hạn giấy tờ: {1}").format(_sname(doc.supplier), ", ".join(missing)),
                            indicator="orange", alert=True)


def check_payment(doc, method=None):
    """AC04: tài khoản ngân hàng đổi mà KT chưa xác nhận → chặn đề nghị thanh toán mới."""
    sup = doc.get("supplier") or doc.get("party")
    if not sup or doc.docstatus != 0 or not frappe.db.exists("SC Supplier", sup):
        return
    acct, ok = frappe.db.get_value("SC Supplier", sup, ["bank_account_no", "bank_verified"])
    if acct and not cint(ok):
        frappe.throw(_("Tài khoản ngân hàng của NCC {0} vừa thay đổi, chờ kế toán xác nhận trước khi thanh toán").format(sup),
                     title=_("F11-BR03"))


# ---------------------------------------------------------------------------
# Job hằng ngày + báo cáo
# ---------------------------------------------------------------------------
def daily_check():
    created = 0
    today = getdate(nowdate())
    types = _doc_types()
    default_days = cint(settings.get("supplier_doc_warning_days")) or 60
    for name in frappe.get_all("SC Supplier", filters={"disabled": 0}, pluck="name"):
        sup = frappe.get_doc("SC Supplier", name)
        status, blocked, missing = compute_status(sup)
        if (status, blocked, ", ".join(missing)) != (sup.sc_doc_status, cint(sup.sc_is_blocked), sup.sc_doc_missing or ""):
            frappe.db.set_value("SC Supplier", name, {"sc_doc_status": status, "sc_is_blocked": blocked,
                                                      "sc_doc_missing": ", ".join(missing)}, update_modified=False)
        for r in sup.supplier_documents:
            t = types.get(r.doc_type)
            # UX-V11-04: loại giấy không bắt buộc có hạn (vd Công bố đủ điều kiện) mà dòng có ghi ngày hết hạn vẫn phải cảnh báo
            if r.replaced or r.verify_status == REJECTED or not r.expiry_date:
                continue
            left = (getdate(r.expiry_date) - today).days
            if left > cint((t.warn_days if t else 0) or default_days):
                continue
            title = _("{0} {1} của {2} {3}").format(r.doc_type, r.doc_no, sup.supplier_name,
                                                    _("đã hết hạn") if left < 0 else _("còn {0} ngày").format(left))
            key = {"alert_type": ALERT, "resolved": 0, "reference_doctype": "SC Supplier", "reference_name": name,
                   "message": ["like", f"%[{r.name}]%"]}
            if frappe.db.exists("SC Alert", key):
                continue
            owner = r.uploaded_by or sup.owner
            frappe.get_doc({"doctype": "SC Alert", "alert_type": ALERT, "severity": "Critical" if left < 0 else "Warning",
                            "alert_date": now(), "title": title, "reference_doctype": "SC Supplier", "reference_name": name,
                            "due_date": r.expiry_date, "assigned_to": owner if owner != "Administrator" else None,
                            "message": _("Hạn {0}. Bổ sung bản mới trên tab Hồ sơ pháp lý. [{1}]").format(
                                getdate(r.expiry_date).strftime("%d/%m/%Y"), r.name)}).insert(ignore_permissions=True)
            created += 1
    return created


@frappe.whitelist()
def expiring_report(days=60, doc_type=None, include_pending=1, include_all=0):
    """Báo cáo "Hồ sơ NCC sắp hết hạn" + hàng chờ xác minh."""
    if not frappe.has_permission("SC Supplier", "read"):
        frappe.throw(_("Không có quyền"), frappe.PermissionError)
    today = getdate(nowdate())
    cond = {"parenttype": "SC Supplier", "replaced": 0}
    if doc_type:
        cond["doc_type"] = doc_type
    rows = frappe.get_all("SC Supplier Document", filters=cond, fields=[
        "name", "parent", "doc_type", "doc_no", "issue_date", "expiry_date", "verify_status", "uploaded_by",
        "attachment", "reject_reason"], order_by="expiry_date asc", limit_page_length=0)
    names = {r.parent for r in rows}
    sup = {s.name: s for s in frappe.get_all("SC Supplier", filters={"name": ["in", list(names) or [""]]},
                                             fields=["name", "supplier_name", "sc_doc_status"])}
    admin = frappe.session.user == "Administrator"
    is_approver = bool(APPROVER_ROLES & set(frappe.get_roles()))
    out = []
    for r in rows:
        left = (getdate(r.expiry_date) - today).days if r.expiry_date else None
        pending = r.verify_status == PENDING
        if not (cint(include_all) or (left is not None and left <= cint(days) and r.verify_status != REJECTED)
                or (cint(include_pending) and pending)):  # UX-V11-07: "Tất cả" là tất cả giấy tờ còn hiệu lực
            continue
        s = sup.get(r.parent) or {}
        out.append({**r, "supplier_name": s.get("supplier_name"), "sc_doc_status": s.get("sc_doc_status"),
                    # UX-V11-02/07: người tải lên (kể cả quản trị) không tự xác minh; chưa có tệp thì không xác minh
                    "days_left": left, "can_verify": (admin or is_approver) and r.uploaded_by != frappe.session.user,
                    # UX-V19 (V11-02): nói rõ vì sao không có nút Xác minh
                    "verify_block": (_("Bạn đã tải lên — người khác xác minh") if r.uploaded_by == frappe.session.user
                                     else None if (admin or is_approver) else _("Cần vai trò Quản lý kho"))})
    return out
