"""F20 — Danh mục chứng từ bắt buộc khi nhận hàng."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, getdate, now, nowdate

from supplycore.utils import settings

COMPLETE, LATER, BLOCKED = "Đủ", "Thiếu được phép bổ sung", "Thiếu chặn"
DOMESTIC = {"vietnam", "việt nam", "viet nam", "vn"}
LOCK_PREFIX = "Thiếu chứng từ nhận hàng"


def _enforce():
    return cint(settings.get("enforce_receipt_docs"))


def doc_types():
    out = []
    for d in frappe.get_all("SC Receipt Doc Type", filters={"enabled": 1},
                            fields=["name", "apply_rule", "level", "is_blocking", "allow_later_days"], order_by="creation"):
        d.groups = set(frappe.get_all("SC User Scope Item Group", filters={"parent": d.name, "parenttype": "SC Receipt Doc Type"},
                                      pluck="item_group")) if d.apply_rule == "Theo nhóm hàng" else set()
        out.append(d)
    return out


def _item_info(item):
    i = frappe.get_cached_value("SC Item", item, ["item_group", "item_type", "risk_class", "country_of_origin",
                                                   "storage_condition"], as_dict=True) or frappe._dict()
    i.cold = bool(i.storage_condition and frappe.get_cached_value("SC Storage Condition", i.storage_condition, "cold_chain"))
    return i


def applies(dt, info) -> bool:
    rule = dt.apply_rule
    if rule == "Mọi phiếu":
        return True
    if rule == "Theo nhóm hàng":
        return info.item_group in dt.groups
    if rule == "Hàng nhập khẩu":
        return bool(info.country_of_origin) and info.country_of_origin.strip().lower() not in DOMESTIC
    if rule == "Hóa chất":
        return (info.item_type or "").startswith("Hóa chất") or "hóa chất" in (info.item_group or "").lower()
    if rule == "TBYT loại B-D":
        return info.risk_class in ("B", "C", "D")
    if rule == "Hàng lạnh":
        return info.cold
    return False


def _batch_key(row):
    return row.get("batch_no") or row.get("supplier_batch_no") or ""


def required(pr):
    """[(doc_type_row, batch_key, item)] cần có theo các dòng hàng của phiếu."""
    out, seen = [], set()
    types = doc_types()
    for r in pr.items:
        if not r.item:
            continue
        info = _item_info(r.item)
        for dt in types:
            if not applies(dt, info):
                continue
            key = (dt.name, _batch_key(r) if dt.level == "Theo lô" else "", r.item if dt.level == "Theo lô" else "")
            if key not in seen:
                seen.add(key)
                out.append((dt, key[1], key[2]))
    return out


def _covers(row, doc_type, batch):
    if row.doc_type != doc_type:
        return False
    if not batch:
        return True
    return batch in [b.strip() for b in (row.batch_no or "").split(",")]


def generate(pr, method=None):
    """Luồng (1) + BR01: sinh lại khi phiếu nháp đổi dòng hàng, giữ dòng đã tích; BR02: dòng bắt buộc không xóa được
    (thiếu là sinh lại)."""
    if pr.get("is_return") or pr.docstatus != 0:
        return
    need = required(pr)
    keep = []
    for row in pr.get("receipt_docs") or []:
        still = any(_covers(row, dt.name, b) for dt, b, _i in need)
        if still or not row.auto_generated or row.received or row.attachment:
            keep.append(row)
    pr.set("receipt_docs", keep)
    for dt, batch, item in need:
        if any(_covers(r, dt.name, batch) for r in pr.receipt_docs):
            continue
        pr.append("receipt_docs", {"doc_type": dt.name, "batch_no": batch, "item": item or None, "auto_generated": 1})
    refresh_rows(pr)


def refresh_rows(pr):
    types = {d.name: d for d in doc_types()}
    for row in pr.get("receipt_docs") or []:
        dt = types.get(row.doc_type) or frappe.db.get_value("SC Receipt Doc Type", row.doc_type,
                                                            ["is_blocking", "allow_later_days"], as_dict=True) or frappe._dict()
        row.is_blocking = cint(dt.get("is_blocking"))
        row.allow_later_days = cint(dt.get("allow_later_days"))
        if row.received or row.attachment:
            row.received = 1
            row.checked_by = row.checked_by or frappe.session.user
            row.due_date = None
        else:
            row.checked_by = None
            row.due_date = add_days(pr.posting_date or nowdate(), row.allow_later_days) if row.allow_later_days else None
    pr.sc_doc_complete = status(pr)


def status(pr):
    missing = [r for r in pr.get("receipt_docs") or [] if not r.received]
    if not missing:
        return COMPLETE
    if any(r.is_blocking and not r.allow_later_days for r in missing):
        return BLOCKED
    return LATER


def missing_text(pr, blocking_only=False):
    return ", ".join(f"{r.doc_type}{' (lô ' + r.batch_no + ')' if r.batch_no else ''}"
                     for r in pr.receipt_docs if not r.received and (not blocking_only or (r.is_blocking and not r.allow_later_days)))


def before_submit(pr, method=None):
    """Luồng (4): chỉ submit khi không còn dòng Thiếu chặn."""
    if pr.get("is_return"):
        return
    refresh_rows(pr)
    if pr.sc_doc_complete == BLOCKED:
        msg = _("Thiếu chứng từ bắt buộc: {0}").format(missing_text(pr, True))
        if _enforce():
            frappe.throw(msg, title=_("Chưa đủ chứng từ nhận hàng (F20)"))
        # UX-V16-04: chỉ nhắc sau khi ghi nhập thành công — tránh hiện cùng lúc với một lỗi chặn khác (vd hóa chất thiếu SDS)
        pr.flags.sc_docs_warning = msg


def on_submit(pr, method=None):
    """Đổi số lô NCC sang mã lô hệ thống (lô sinh lúc submit); E1: alert hạn bổ sung."""
    if pr.flags.get("sc_docs_warning"):
        frappe.msgprint(pr.flags.sc_docs_warning + _(" — đã ghi nhập vì công tắc chặn đang tắt; bổ sung chứng từ sau"),
                        indicator="orange", alert=True)
    if pr.get("is_return"):
        return
    pr.reload()
    m = {(r.item, r.supplier_batch_no): r.batch_no for r in pr.items if r.batch_no and r.supplier_batch_no}
    for row in pr.receipt_docs:
        if row.batch_no and row.item:
            parts = [m.get((row.item, b.strip()), b.strip()) for b in row.batch_no.split(",")]
            if ", ".join(parts) != row.batch_no:
                row.db_set("batch_no", ", ".join(parts))
    for row in pr.receipt_docs:
        if not row.received and row.due_date:
            _alert(pr, row, "Warning", _("Bổ sung {0} cho {1} trước {2}").format(
                row.doc_type, pr.name, getdate(row.due_date).strftime("%d/%m/%Y")))


def on_update_after_submit(pr, method=None):
    """Bổ sung chứng từ sau khi nhập kho: cập nhật tình trạng, mở khóa lô đã khóa vì quá hạn (E2)."""
    if pr.get("is_return"):
        return
    refresh_rows(pr)
    for row in pr.receipt_docs:
        row.db_update()
    pr.db_set("sc_doc_complete", pr.sc_doc_complete, update_modified=False)
    if not _overdue_rows(pr):
        from supplycore.utils import batch_status as bs
        for b in {r.batch_no for r in pr.items if r.batch_no}:
            st, why = frappe.db.get_value("SC Batch", b, ["sc_batch_status", "sc_status_reason"])
            if st == bs.LOCKED and (why or "").startswith(LOCK_PREFIX):
                bs.set_status(b, bs.AVAILABLE, _("Đã bổ sung chứng từ {0}").format(pr.name))
                bs.refresh(b)
        frappe.db.set_value("SC Alert", {"alert_type": "receipt_doc_missing", "reference_name": pr.name, "resolved": 0},
                            "resolved", 1)


def _overdue_rows(pr, today=None):
    today = getdate(today or nowdate())
    return [r for r in pr.receipt_docs if not r.received and r.due_date and getdate(r.due_date) < today]


def _batches_for(pr, row):
    if row.batch_no:
        return [b.strip() for b in row.batch_no.split(",") if frappe.db.exists("SC Batch", b.strip())]
    return list({r.batch_no for r in pr.items if r.batch_no})


def _alert(pr, row, severity, message):
    users = [u for u in frappe.get_all("Has Role", filters={"role": ["in", ["SupplyCore Storekeeper", "Warehouse Officer"]],
                                                             "parenttype": "User"}, pluck="parent", distinct=True)
             if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")]
    # UX-V49-04: người lập phiếu nhập (người phải bổ sung chứng từ) luôn nhận cảnh báo, đứng đầu
    users = list(dict.fromkeys(([pr.owner] if pr.owner not in ("Administrator", "Guest") else []) + users))[:3] or [pr.owner]
    for u in users:
        frappe.get_doc({"doctype": "SC Alert", "alert_type": "receipt_doc_missing", "severity": severity, "alert_date": now(),
                        "reference_doctype": "SC Purchase Receipt", "reference_name": pr.name, "assigned_to": u,
                        "title": _("Thiếu chứng từ nhận hàng {0}").format(pr.name)[:140], "message": message}).insert(ignore_permissions=True)


def daily_check(today=None):
    """E2 / AC03: quá hạn bổ sung → lô liên quan Tạm khóa (khi bật chặn), alert Critical."""
    from supplycore.utils import batch_status as bs
    n = 0
    names = frappe.db.sql("""SELECT DISTINCT c.parent FROM `tabSC Receipt Doc Checklist` c
        JOIN `tabSC Purchase Receipt` p ON p.name = c.parent
        WHERE c.parenttype = 'SC Purchase Receipt' AND p.docstatus = 1 AND c.received = 0
          AND c.due_date IS NOT NULL AND c.due_date < %s""", getdate(today or nowdate()), pluck=True)
    for name in names:
        pr = frappe.get_doc("SC Purchase Receipt", name)
        for row in _overdue_rows(pr, today):
            if _enforce():
                for b in _batches_for(pr, row):
                    if frappe.db.get_value("SC Batch", b, "sc_batch_status") not in bs.LOCK_STATUSES:
                        bs.set_status(b, bs.LOCKED, f"{LOCK_PREFIX}: {row.doc_type} ({pr.name})")
                        n += 1
            if not frappe.db.exists("SC Alert", {"alert_type": "receipt_doc_missing", "reference_name": pr.name,
                                                 "severity": "Critical", "resolved": 0}):
                _alert(pr, row, "Critical", _("Quá hạn bổ sung {0} ({1}). Lô liên quan tạm khóa, không cấp phát.").format(
                    row.doc_type, getdate(row.due_date).strftime("%d/%m/%Y")))
    return n


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@frappe.whitelist()
def mark_received(purchase_receipt, row, doc_no=None, attachment=None, note=None, received=None, file_doc=None):
    """TK tích đã nhận, nhập số, tải tệp (desktop, mobile /m/receiving). BR03: theo quyền phiếu nhận."""
    # UX-V76-02: khóa dòng phiếu trước khi đọc — các lần lưu đến cùng lúc (gõ nhiều ô, rời trang) chạy lần lượt
    # trên bản mới nhất, không đè nhau và không lỗi "người khác đã cập nhật"
    frappe.db.sql("SELECT name FROM `tabSC Purchase Receipt` WHERE name = %s FOR UPDATE", purchase_receipt)
    pr = frappe.get_doc("SC Purchase Receipt", purchase_receipt)
    if not frappe.has_permission("SC Purchase Receipt", "write", pr):
        frappe.throw(_("Không có quyền sửa phiếu nhận {0}").format(pr.name), frappe.PermissionError)
    r = next((x for x in pr.receipt_docs if x.name == row), None)
    if not r:
        frappe.throw(_("Không thấy dòng chứng từ"))
    # UX-V73-01: received không gửi (chỉ sửa số / ghi chú) → giữ nguyên cờ đã nhận và tệp
    if received is not None and received != "":
        r.received = cint(received)
    elif attachment:
        r.received = 1
    if doc_no is not None:
        r.doc_no = doc_no
    if attachment:
        r.attachment = attachment
        # UX-V74-03: Frappe gộp tệp trùng nội dung (cùng file_url) — chỉ gắn bản ghi File vừa tải,
        # không kéo bản ghi File của phiếu khác sang phiếu này
        _flt = {"name": file_doc, "file_url": attachment} if file_doc else \
            {"file_url": attachment, "attached_to_name": ["in", ["", None]]}
        for _f in frappe.get_all("File", filters=_flt, pluck="name"):
            frappe.db.set_value("File", _f, {"is_private": 1, "attached_to_doctype": pr.doctype, "attached_to_name": pr.name})
    if note is not None:
        r.note = note
    if received is not None and received != "" and not cint(received):
        r.attachment = attachment or None
    pr.save()
    return {"sc_doc_complete": pr.sc_doc_complete, "rows": checklist(pr.name)}


@frappe.whitelist()
def mark_doc_nos(purchase_receipt, rows):
    """UX-V76-02: lưu số chứng từ / ghi chú của nhiều dòng trong một lần (khung gửi khi rời trang)."""
    import json
    rows = json.loads(rows) if isinstance(rows, str) else (rows or [])
    frappe.db.sql("SELECT name FROM `tabSC Purchase Receipt` WHERE name = %s FOR UPDATE", purchase_receipt)
    pr = frappe.get_doc("SC Purchase Receipt", purchase_receipt)
    if not frappe.has_permission("SC Purchase Receipt", "write", pr):
        frappe.throw(_("Không có quyền sửa phiếu nhận {0}").format(pr.name), frappe.PermissionError)
    by_name = {x.name: x for x in pr.receipt_docs}
    changed = False
    for it in rows:
        r = by_name.get((it or {}).get("row"))
        if not r:
            continue
        if it.get("doc_no") is not None and (r.doc_no or "") != it.get("doc_no"):
            r.doc_no = it.get("doc_no"); changed = True
        if it.get("note") is not None and (r.note or "") != it.get("note"):
            r.note = it.get("note"); changed = True
    if changed:
        pr.save()
    return {"sc_doc_complete": pr.sc_doc_complete, "rows": checklist(pr.name)}


@frappe.whitelist()
def checklist(purchase_receipt):
    pr = frappe.get_doc("SC Purchase Receipt", purchase_receipt)
    pr.check_permission("read")
    return [{k: r.get(k) for k in ("name", "doc_type", "batch_no", "item", "is_blocking", "allow_later_days", "received",
                                   "doc_no", "attachment", "note", "checked_by", "due_date", "qc_confirmed")}
            for r in pr.receipt_docs]


@frappe.whitelist()
def missing_report(warehouse=None, supplier=None, only_overdue=0):
    """Báo cáo "Chứng từ nhận hàng còn thiếu"."""
    frappe.has_permission("SC Purchase Receipt", "read", throw=True)
    cond, params = ["p.docstatus = 1", "c.received = 0", "c.parenttype = 'SC Purchase Receipt'"], {}
    if warehouse:
        cond.append("p.to_warehouse = %(wh)s"); params["wh"] = warehouse
    if supplier:
        cond.append("p.supplier = %(sup)s"); params["sup"] = supplier
    if cint(only_overdue):
        cond.append("c.due_date < CURDATE()")
    from supplycore.utils.scope import warehouse_condition
    return frappe.db.sql(f"""SELECT p.name purchase_receipt, p.posting_date, p.supplier, p.supplier_name, p.to_warehouse,
            c.name row, c.doc_type, c.batch_no, c.item, c.is_blocking, c.due_date,
            DATEDIFF(CURDATE(), c.due_date) overdue_days
        FROM `tabSC Receipt Doc Checklist` c JOIN `tabSC Purchase Receipt` p ON p.name = c.parent
        WHERE {' AND '.join(cond)}{warehouse_condition('p.to_warehouse')}
        ORDER BY c.due_date IS NULL, c.due_date, p.posting_date DESC LIMIT 1000""", params, as_dict=True)
