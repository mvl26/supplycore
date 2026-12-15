"""F19 — Gộp đề nghị mua thành đơn hàng, gửi đơn cho NCC và NCC xác nhận qua link có token.

- pending_lines / make_pos: dòng đề nghị đã duyệt chưa đặt (BR02) → mỗi (NCC, kho nhận) một PO (BR01), gộp cùng
  vật tư, giữ liên kết từng dòng đề nghị (SC PO Request Link — AC01)
- send_po: email PF-05 kèm link /supplycore/po-confirm/<token> (token 14 ngày; gửi lại sinh token mới — E3)
- supplier_confirm (guest, rate limit — BR03): NCC nhập SL xác nhận (≤ SL đặt — BR04), ngày giao, ghi chú → AC02
- record_ack: MH nhập thay NCC (E5); close_remaining: đóng phần NCC không giao để đặt NCC khác (E2)
- check_po_response: nhắc NCC một lần + alert (E1); email lỗi → PO quay về Đã duyệt chưa gửi (E4)
"""

import json
import secrets
from collections import OrderedDict

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, cint, flt, get_datetime, get_url, getdate, now, now_datetime, nowdate

from supplycore.utils import settings

NO_ACK, FULL, PARTIAL, REJECTED = "Chưa phản hồi", "Xác nhận đủ", "Xác nhận một phần", "Từ chối"
TOKEN_DAYS = 14
RATE_LIMIT = 20  # lần / giờ / token
CLOSED_PO = ("Received", "Closed", "Cancelled")


# ---------------------------------------------------------------------------
# Gộp đề nghị
# ---------------------------------------------------------------------------
def _linked_qty(mr_items):
    if not mr_items:
        return {}
    return dict(frappe.db.sql("""SELECT l.mr_item, SUM(l.qty - IFNULL(l.released_qty, 0)) FROM `tabSC PO Request Link` l
        JOIN `tabSC Purchase Order` po ON po.name = l.parent
        WHERE po.docstatus < 2 AND l.mr_item IN %s GROUP BY l.mr_item""", (tuple(mr_items),)))


def _suggest(item, qty, fc=None):
    """(2) gợi ý NCC: HĐ đã chọn trên đề nghị → HĐ còn hiệu lực rẻ nhất (F17) → NCC mặc định."""
    if fc:
        sup = frappe.db.get_value("Framework Contract", fc, "supplier")
        if sup:
            return sup, fc
    from supplycore.m2_planning.api.po_suggest import _find_best_fc_for_item
    m = _find_best_fc_for_item(item, flt(qty))
    if m:
        return m["supplier"], m["fc"]
    return frappe.get_cached_value("SC Item", item, "default_supplier"), None


@frappe.whitelist()
def pending_lines(warehouse=None, item_group=None, supplier=None):
    """(1) Dòng đề nghị đã duyệt chưa đặt đủ (BR02: còn lại = SL − SL đã đưa vào PO chưa hủy)."""
    from supplycore.utils.scope import warehouse_condition
    cond, params = "", {}
    if warehouse:
        cond += " AND mr.warehouse = %(wh)s"
        params["wh"] = warehouse
    if item_group:
        cond += " AND it.item_group = %(ig)s"
        params["ig"] = item_group
    rows = frappe.db.sql(f"""SELECT mri.name AS mr_item, mr.name AS material_request, mr.department, mr.warehouse,
            mri.item, it.item_name, it.item_group, mri.uom, mri.qty, mri.framework_contract, mri.estimated_unit_cost,
            COALESCE(mri.schedule_date, mr.schedule_date) AS schedule_date, mr.status
        FROM `tabSC Material Request Item` mri JOIN `tabSC Material Request` mr ON mr.name = mri.parent
        JOIN `tabSC Item` it ON it.name = mri.item
        WHERE mr.docstatus = 1 AND (mr.status = 'Approved' OR (mr.status = 'Ordered' AND EXISTS (
              SELECT 1 FROM `tabSC PO Request Link` l WHERE l.mr_item = mri.name))) {cond}{warehouse_condition('mr.warehouse')}
        ORDER BY COALESCE(mri.schedule_date, mr.schedule_date), mr.name, mri.idx""", params, as_dict=True)
    linked = _linked_qty([r.mr_item for r in rows])
    out = []
    for r in rows:
        r.ordered_qty = flt(linked.get(r.mr_item))
        r.remaining_qty = flt(r.qty) - r.ordered_qty
        if r.remaining_qty <= 1e-9:
            continue
        r.supplier, r.fc = _suggest(r.item, r.remaining_qty, r.framework_contract)
        r.supplier_name = frappe.get_cached_value("SC Supplier", r.supplier, "supplier_name") if r.supplier else None
        if supplier and r.supplier != supplier:
            continue
        out.append(r)
    return out


@frappe.whitelist(methods=["POST"])
def make_pos(lines):
    """(3) Tạo PO nháp: mỗi NCC + kho nhận một PO (BR01), cộng SL cùng vật tư, giữ liên kết dòng đề nghị (AC01).

    lines: [{mr_item, qty?, supplier?}]"""
    if not frappe.has_permission("SC Purchase Order", "create"):
        frappe.throw(_("Không có quyền tạo đơn hàng"), frappe.PermissionError)
    lines = json.loads(lines) if isinstance(lines, str) else lines
    if not lines:
        frappe.throw(_("Chưa chọn dòng đề nghị"))
    linked = _linked_qty([x["mr_item"] for x in lines])
    groups = OrderedDict()
    for x in lines:
        mri = frappe.db.get_value("SC Material Request Item", x["mr_item"],
                                  ["name", "parent", "item", "uom", "qty", "framework_contract", "estimated_unit_cost",
                                   "schedule_date", "warehouse"], as_dict=True)
        if not mri:
            frappe.throw(_("Không tìm thấy dòng đề nghị {0}").format(x["mr_item"]))
        mr = frappe.db.get_value("SC Material Request", mri.parent, ["docstatus", "status", "warehouse", "schedule_date"], as_dict=True)
        if mr.docstatus != 1 or mr.status not in ("Approved", "Ordered"):
            frappe.throw(_("Đề nghị {0} chưa duyệt hoặc đã đóng").format(mri.parent))
        left = flt(mri.qty) - flt(linked.get(mri.name))
        qty = flt(x.get("qty")) or left
        if qty <= 0 or qty > left + 1e-9:  # BR02
            frappe.throw(_("Dòng {0} ({1}) chỉ còn {2:g} chưa đặt").format(mri.parent, mri.item, max(left, 0)), title=_("F19-BR02"))
        linked[mri.name] = flt(linked.get(mri.name)) + qty
        sup = x.get("supplier") or _suggest(mri.item, qty, mri.framework_contract)[0]
        if not sup:
            frappe.throw(_("Vật tư {0} chưa có NCC gợi ý — chọn NCC").format(mri.item))
        wh = mr.warehouse or mri.warehouse
        g = groups.setdefault((sup, wh), {"lines": OrderedDict(), "dates": []})
        ln = g["lines"].setdefault((mri.item, mri.uom), {"qty": 0, "rate": flt(mri.estimated_unit_cost), "links": []})
        ln["qty"] += qty
        ln["links"].append({"material_request": mri.parent, "mr_item": mri.name, "item": mri.item, "qty": qty})
        g["dates"].append(getdate(mri.schedule_date or mr.schedule_date or add_days(nowdate(), 14)))
    created = []
    for (sup, wh), g in groups.items():
        mrs = {l["material_request"] for ln in g["lines"].values() for l in ln["links"]}
        po = frappe.new_doc("SC Purchase Order")
        po.update({"supplier": sup, "to_warehouse": wh, "transaction_date": nowdate(),
                   "schedule_date": max(min(g["dates"]), getdate(nowdate())), "material_request": next(iter(mrs)) if len(mrs) == 1 else None,
                   "remarks": _("Gộp từ đề nghị: {0}").format(", ".join(sorted(mrs)))})
        for (item, uom), ln in g["lines"].items():
            po.append("items", {"item": item, "uom": uom, "qty": ln["qty"], "rate": ln["rate"], "warehouse": wh,
                                "schedule_date": po.schedule_date})
        po.insert()
        for row, ((item, uom), ln) in zip(po.items, g["lines"].items()):
            for l in ln["links"]:
                po.append("sc_mr_links", dict(l, po_item=row.name))
        po.save()
        created.append(po.name)
        for mr in mrs:
            _sync_mr_status(mr)
    return created


def _sync_mr_status(mr):
    """Đề nghị đặt đủ → Ordered; bị trả lại / PO hủy → Approved."""
    items = frappe.get_all("SC Material Request Item", filters={"parent": mr}, fields=["name", "qty"])
    linked = _linked_qty([i.name for i in items])
    status = frappe.db.get_value("SC Material Request", mr, "status")
    full = all(flt(linked.get(i.name)) >= flt(i.qty) - 1e-9 for i in items)
    if full and status == "Approved":
        frappe.db.set_value("SC Material Request", mr, "status", "Ordered")
    elif not full and status == "Ordered" and frappe.db.exists("SC PO Request Link", {"material_request": mr}):
        frappe.db.set_value("SC Material Request", mr, "status", "Approved")


def on_po_cancel(doc, method=None):
    for mr in {l.material_request for l in doc.get("sc_mr_links") or []}:
        _sync_mr_status(mr)


def on_po_trash(doc, method=None):
    mrs = {l.material_request for l in doc.get("sc_mr_links") or []}
    frappe.db.delete("SC PO Request Link", {"parent": doc.name})
    for mr in mrs:
        _sync_mr_status(mr)


# ---------------------------------------------------------------------------
# Gửi đơn
# ---------------------------------------------------------------------------
def recipients(supplier):
    s = frappe.db.get_value("SC Supplier", supplier, ["sc_order_email", "email_id"], as_dict=True) or {}
    raw = s.get("sc_order_email") or s.get("email_id") or ""
    return [e.strip() for e in raw.replace(";", ",").split(",") if e.strip()]


def confirm_url(token):
    return get_url(f"/supplycore/po-confirm/{token}")


def send_po(po, resend=False):
    """(5) Email PF-05 + link xác nhận. Token mới mỗi lần gửi — token cũ vô hiệu (E3)."""
    to = recipients(po.supplier)
    if not to:
        frappe.throw(_("NCC {0} chưa có email nhận đơn").format(po.supplier))
    token = secrets.token_urlsafe(24)
    expires = add_to_date(now_datetime(), days=TOKEN_DAYS)
    po.db_set({"sc_ack_token": token, "sc_ack_token_expires": expires, "sc_sent_to": ", ".join(to),
               "sc_supplier_ack": po.get("sc_supplier_ack") or NO_ACK})
    rows = "".join(f"<tr><td>{r.item}</td><td>{frappe.utils.escape_html(r.item_name or '')}</td><td align='right'>{flt(r.qty):g}</td>"
                   f"<td>{r.uom or ''}</td><td align='right'>{frappe.format(r.rate, {'fieldtype': 'Currency'})}</td></tr>"
                   for r in po.items)
    msg = f"""<p>Kính gửi {frappe.utils.escape_html(po.supplier_name or po.supplier)},</p>
        <p>Bệnh viện gửi đơn đặt hàng <b>{po.name}</b> (ngày giao yêu cầu {getdate(po.schedule_date).strftime('%d/%m/%Y') if po.schedule_date else '—'}):</p>
        <table border="1" cellpadding="6" cellspacing="0"><tr><th>Mã</th><th>Tên</th><th>SL</th><th>ĐVT</th><th>Đơn giá</th></tr>{rows}</table>
        <p><b>Tổng:</b> {frappe.format(po.grand_total, {'fieldtype': 'Currency'})}</p>
        <p>Vui lòng xác nhận số lượng và ngày giao tại: <a href="{confirm_url(token)}">{confirm_url(token)}</a>
        (link hiệu lực đến {expires.strftime('%d/%m/%Y')}, không cần tài khoản).</p>"""
    # PDF PF-05 tạo lúc hàng đợi gửi (attach_print trực tiếp sẽ ghi Access Log và commit giữa giao dịch submit)
    attachments = [{"print_format_attachment": 1, "doctype": po.doctype, "name": po.name,
                    "print_format": "PF-05 Đơn đặt hàng", "print_letterhead": 0}]
    frappe.sendmail(recipients=to, subject=_("[Đơn đặt hàng] {0}{1}").format(po.name, _(" (gửi lại)") if resend else ""),
                    message=msg, attachments=attachments, reference_doctype=po.doctype, reference_name=po.name, delayed=True)
    po.db_set({"status": "Sent to Supplier", "sent_to_supplier_at": now(), "last_reminder_sent_at": None})
    return token


def resend(po):
    if po.docstatus != 1 or po.status in CLOSED_PO:
        frappe.throw(_("Đơn hàng đã đóng"))
    send_po(po, resend=True)
    return po.sc_sent_to


# ---------------------------------------------------------------------------
# Phản hồi NCC
# ---------------------------------------------------------------------------
def po_by_token(token):
    """BR03: token đúng, chưa thay, chưa hết hạn, PO chưa đóng."""
    if not token or len(token) < 20:
        return None
    name = frappe.db.get_value("SC Purchase Order", {"sc_ack_token": token, "docstatus": 1}, "name")
    if not name:
        return None
    po = frappe.get_doc("SC Purchase Order", name)
    if po.status in CLOSED_PO or (po.sc_ack_token_expires and get_datetime(po.sc_ack_token_expires) < now_datetime()):
        return None
    return po


def rate_limited(token):
    r = frappe.cache()
    key = r.make_key(f"supplycore:po_confirm:{token[:40]}")
    n = r.incr(key)
    if n == 1:
        r.expire(key, 3600)
    return n > RATE_LIMIT


def apply_ack(po, lines, note=None, source="NCC qua link"):
    """lines: {po_item: {confirmed_qty, promised_date, note}}. BR04: confirmed ≤ qty."""
    by = {r.name: r for r in po.items}
    for name, v in (lines or {}).items():
        r = by.get(name)
        if not r:
            frappe.throw(_("Dòng không thuộc đơn hàng"))
        q = flt(v.get("confirmed_qty"))
        if q < 0 or q > flt(r.qty) + 1e-9:
            frappe.throw(_("{0}: SL xác nhận phải từ 0 đến {1:g}").format(r.item, flt(r.qty)), title=_("F19-BR04"))
        d = v.get("promised_date") or None
        if d and getdate(d) < getdate(po.transaction_date):
            frappe.throw(_("{0}: ngày giao không hợp lệ").format(r.item))
        r.db_set({"sc_confirmed_qty": q, "sc_promised_date": d, "sc_supplier_note": (v.get("note") or "")[:140]},
                 update_modified=False)
    total, conf = sum(flt(r.qty) for r in po.items), sum(flt(r.sc_confirmed_qty) for r in po.items)
    ack = REJECTED if conf <= 0 else FULL if conf >= total - 1e-9 else PARTIAL
    dates = [getdate(r.sc_promised_date) for r in po.items if r.sc_promised_date and flt(r.sc_confirmed_qty) > 0]
    po.db_set({"sc_supplier_ack": ack, "sc_ack_on": now(), "sc_ack_source": source, "supplier_confirmation_received": 1,
               "sc_promised_date": min(dates) if dates else None, "sc_ack_note": (note or "")[:1000]})
    # (7) MH nhận thông báo
    owner = po.owner if po.owner not in ("Administrator", "Guest") else None
    frappe.get_doc({"doctype": "SC Alert", "alert_type": "po_supplier_ack", "severity": "Info" if ack == FULL else "Warning",
                    "alert_date": now(), "reference_doctype": po.doctype, "reference_name": po.name, "assigned_to": owner,
                    "title": _("NCC {0} phản hồi đơn {1}: {2}").format(po.supplier_name or po.supplier, po.name, ack)
                    }).insert(ignore_permissions=True)
    frappe.db.set_value("SC Alert", {"alert_type": "po_no_response", "reference_name": po.name, "resolved": 0}, "resolved", 1)
    return ack


@frappe.whitelist(allow_guest=True, methods=["POST"])
def supplier_confirm(token, lines, note=None):
    """(6) NCC xác nhận qua link (không cần tài khoản)."""
    if rate_limited(token or ""):
        frappe.throw(_("Quá số lần truy cập, thử lại sau"), frappe.RateLimitExceededError)
    po = po_by_token(token)
    if not po:
        frappe.throw(_("Link xác nhận đã hết hiệu lực. Vui lòng liên hệ bệnh viện để được gửi lại."), title=_("F19-AC03"))
    lines = json.loads(lines) if isinstance(lines, str) else lines
    frappe.flags.ignore_permissions = True
    ack = apply_ack(po, lines, note, "NCC qua link")
    return ack


def record_ack(po, lines, source="Điện thoại", note=None):
    """E5: MH nhập thay NCC, ghi nguồn."""
    if po.docstatus != 1:
        frappe.throw(_("Đơn hàng chưa duyệt"))
    lines = json.loads(lines) if isinstance(lines, str) else lines
    if isinstance(lines, list):
        lines = {x["po_item"]: x for x in lines}
    return apply_ack(po, lines, note, source or "Điện thoại")


def close_remaining(po, reason=None):
    """E2: đóng phần NCC không xác nhận; phần đó quay lại danh sách gộp để đặt NCC khác."""
    if po.sc_supplier_ack not in (PARTIAL, REJECTED):
        frappe.throw(_("Chỉ áp dụng khi NCC xác nhận một phần hoặc từ chối"))
    released = 0
    for r in po.items:
        close = max(0.0, flt(r.qty) - flt(r.sc_confirmed_qty) - flt(r.sc_closed_qty))
        if close <= 0:
            continue
        r.db_set("sc_closed_qty", flt(r.sc_closed_qty) + close, update_modified=False)
        released += close
        for l in reversed([l for l in po.sc_mr_links if l.po_item == r.name]):
            take = min(close, flt(l.qty) - flt(l.released_qty))
            if take > 0:
                l.db_set("released_qty", flt(l.released_qty) + take, update_modified=False)
                close -= take
    for mr in {l.material_request for l in po.sc_mr_links}:
        _sync_mr_status(mr)
    fcs = {r.sc_framework_contract for r in po.items if r.sc_framework_contract} | ({po.framework_contract} - {None, ""})
    from supplycore.utils.po_source import recalc_fc
    for fc in fcs:
        recalc_fc(fc)
    po.add_comment("Comment", _("Đóng phần NCC không giao ({0:g}): {1}").format(released, reason or ""))
    if all(flt(r.sc_confirmed_qty) <= 0 for r in po.items):
        po.db_set("status", "Closed")
    return released


# ---------------------------------------------------------------------------
# Job, báo cáo
# ---------------------------------------------------------------------------
def check_po_response():
    """E1: chưa phản hồi sau po_response_reminder_days → nhắc NCC MỘT lần + alert cho MH.
    E4: email gửi lỗi → PO quay về Đã duyệt (chưa gửi) + alert."""
    days = cint(settings.get("po_response_reminder_days") or 2)
    n = 0
    for po in frappe.db.sql("""SELECT name, supplier, supplier_name, owner, sc_ack_token FROM `tabSC Purchase Order`
            WHERE docstatus = 1 AND status = 'Sent to Supplier' AND IFNULL(sc_supplier_ack, 'Chưa phản hồi') = 'Chưa phản hồi'
              AND COALESCE(supplier_confirmation_received, 0) = 0 AND sent_to_supplier_at IS NOT NULL
              AND sent_to_supplier_at <= %s AND last_reminder_sent_at IS NULL LIMIT 200""",
                          add_to_date(now_datetime(), days=-days), as_dict=True):
        to = recipients(po.supplier)
        try:
            if to and po.sc_ack_token:
                frappe.sendmail(recipients=to, subject=_("[Nhắc] Đơn đặt hàng {0} chờ xác nhận").format(po.name),
                                message=_("<p>Đơn hàng <b>{0}</b> chưa được xác nhận. Vui lòng xác nhận tại: "
                                          "<a href='{1}'>{1}</a></p>").format(po.name, confirm_url(po.sc_ack_token)),
                                reference_doctype="SC Purchase Order", reference_name=po.name, delayed=True)
        except Exception:
            frappe.log_error(title="F19 nhắc NCC", message=frappe.get_traceback())
        frappe.db.set_value("SC Purchase Order", po.name, "last_reminder_sent_at", now(), update_modified=False)
        _alert("po_no_response", po, _("NCC {0} chưa phản hồi đơn {1} sau {2} ngày — đã nhắc tự động").format(
            po.supplier_name or po.supplier, po.name, days))
        n += 1
    # E4
    for q in frappe.db.sql("""SELECT DISTINCT eq.reference_name FROM `tabEmail Queue` eq
            JOIN `tabSC Purchase Order` po ON po.name = eq.reference_name
            WHERE eq.reference_doctype = 'SC Purchase Order' AND eq.status = 'Error' AND po.status = 'Sent to Supplier'
              AND IFNULL(po.sc_supplier_ack, 'Chưa phản hồi') = 'Chưa phản hồi' AND eq.creation >= po.sent_to_supplier_at""", as_dict=True):
        po = frappe.db.get_value("SC Purchase Order", q.reference_name, ["name", "supplier", "supplier_name", "owner"], as_dict=True)
        frappe.db.set_value("SC Purchase Order", po.name, {"status": "Approved", "sent_to_supplier_at": None}, update_modified=False)
        _alert("po_send_failed", po, _("Gửi email đơn {0} cho NCC thất bại — kiểm tra email rồi bấm Gửi lại").format(po.name),
               "Critical")
        n += 1
    return n


def _alert(kind, po, title, severity="Warning"):
    if frappe.db.exists("SC Alert", {"alert_type": kind, "reference_name": po.name, "resolved": 0}):
        return
    frappe.get_doc({"doctype": "SC Alert", "alert_type": kind, "severity": severity, "alert_date": now(),
                    "reference_doctype": "SC Purchase Order", "reference_name": po.name,
                    "assigned_to": po.owner if po.owner not in ("Administrator", "Guest") else None,
                    "title": title}).insert(ignore_permissions=True)


@frappe.whitelist()
def late_deliveries(supplier=None):
    """Báo cáo "Đơn hàng chưa giao đúng hẹn": dòng PO quá ngày hẹn (NCC hẹn, hoặc ngày giao yêu cầu) còn thiếu."""
    from supplycore.utils.scope import warehouse_condition
    cond = " AND po.supplier = %(s)s" if supplier else ""
    return frappe.db.sql(f"""SELECT po.name AS po, po.supplier, po.supplier_name, poi.item, poi.item_name, poi.uom, poi.qty,
            poi.sc_confirmed_qty AS confirmed_qty, IFNULL(poi.received_qty, 0) AS received_qty,
            COALESCE(poi.sc_promised_date, poi.schedule_date, po.schedule_date) AS due_date,
            DATEDIFF(CURDATE(), COALESCE(poi.sc_promised_date, poi.schedule_date, po.schedule_date)) AS days_late,
            po.sc_supplier_ack AS supplier_ack
        FROM `tabSC Purchase Order Item` poi JOIN `tabSC Purchase Order` po ON po.name = poi.parent
        WHERE po.docstatus = 1 AND po.status NOT IN ('Received', 'Closed', 'Cancelled')
          AND COALESCE(poi.sc_promised_date, poi.schedule_date, po.schedule_date) < CURDATE()
          AND IFNULL(poi.received_qty, 0) < IF(IFNULL(poi.sc_confirmed_qty, 0) > 0, poi.sc_confirmed_qty,
                                               poi.qty - IFNULL(poi.sc_closed_qty, 0)) {cond}{warehouse_condition('po.to_warehouse')}
        ORDER BY days_late DESC, po.name""", {"s": supplier}, as_dict=True)
