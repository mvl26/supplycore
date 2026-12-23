"""F28 — Xác nhận nhận hàng khi chuyển kho (hai bước qua kho Đang chuyển, F23)."""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt, now, nowdate, time_diff_in_hours, now_datetime

from supplycore.utils import batch_status as bs
from supplycore.utils import settings

TWO, ONE = "Hai bước", "Một bước"
WAITING, FULL, DIFF, REFUSED = "Chờ nhận", "Đã nhận đủ", "Nhận có chênh lệch", "Từ chối"


def default_mode(from_wh, to_wh):
    """Hai bước khi kho nhận khác kho chính của kho xuất; Một bước khi cùng kho cha (E5)."""
    if not from_wh or not to_wh:
        return ONE
    return ONE if bs.main_store(from_wh) == bs.main_store(to_wh) else TWO


def in_transit_for(from_wh):
    return bs.temp_warehouse(from_wh, bs.IN_TRANSIT)


# ---------------------------------------------------------------------------
# Phiếu chuyển (SC Transfer Request)
# ---------------------------------------------------------------------------
def tr_validate(doc, method=None):
    if doc.docstatus == 0:
        doc.sc_transfer_mode = doc.sc_transfer_mode or default_mode(doc.from_warehouse, doc.to_warehouse)
        doc.sc_in_transit_wh = in_transit_for(doc.from_warehouse) if doc.sc_transfer_mode == TWO else None
        if doc.sc_transfer_mode == TWO and not doc.sc_in_transit_wh:
            doc.sc_transfer_mode = ONE  # kho xuất chưa có kho Đang chuyển → một bước


def se_target(tr):
    """make_stock_entry: hai bước → hàng xuất sang kho Đang chuyển."""
    return tr.sc_in_transit_wh if tr.get("sc_transfer_mode") == TWO and tr.get("sc_in_transit_wh") else tr.to_warehouse


def on_se_submitted(tr_name):
    tr = frappe.db.get_value("SC Transfer Request", tr_name, ["sc_transfer_mode", "sc_in_transit_wh", "sc_transfer_receipt"],
                             as_dict=True)
    # UX-V34-05: đã có xác nhận nhận hàng (đã ghi sổ) thì phiếu kho phát sinh sau không đưa yêu cầu về "Chờ nhận"
    if tr and tr.sc_transfer_receipt and frappe.db.get_value("SC Transfer Receipt", tr.sc_transfer_receipt, "docstatus") == 1:
        return False
    if tr and tr.sc_transfer_mode == TWO and tr.sc_in_transit_wh:
        frappe.db.set_value("SC Transfer Request", tr_name, {"status": "In Transit", "sc_receive_status": WAITING})
        return True
    return False


# ---------------------------------------------------------------------------
# Phiếu xác nhận nhận
# ---------------------------------------------------------------------------
@frappe.whitelist()
def make_receipt(transfer):
    """(2)(3): bên nhận mở phiếu Chờ nhận → phiếu xác nhận nháp, SL thực nhận mặc định = SL gửi."""
    tr = frappe.get_doc("SC Transfer Request", transfer)
    if tr.sc_receive_status != WAITING:
        frappe.throw(_("Phiếu chuyển {0} không ở trạng thái Chờ nhận").format(transfer))
    existing = frappe.db.get_value("SC Transfer Receipt", {"transfer": transfer, "docstatus": 0})
    if existing:
        return existing
    se = frappe.get_doc("SC Stock Entry", tr.stock_entry)
    doc = frappe.get_doc({"doctype": "SC Transfer Receipt", "transfer": tr.name, "stock_entry": se.name,
                          "items": [{"item": r.item, "batch_no": r.batch, "uom": r.uom,
                                     "qty_sent": flt(r.get("stock_qty") or r.qty), "qty_received": flt(r.get("stock_qty") or r.qty)}
                                    for r in se.items]})
    doc.insert()
    return doc.name


def validate(doc):
    tr = frappe.get_doc("SC Transfer Request", doc.transfer)
    if tr.sc_transfer_mode != TWO or not tr.sc_in_transit_wh:
        frappe.throw(_("Phiếu chuyển {0} là chuyển một bước, không cần xác nhận").format(tr.name))
    if doc.is_new() or doc.docstatus == 0:
        other = frappe.db.get_value("SC Transfer Receipt", {"transfer": tr.name, "docstatus": 1, "name": ["!=", doc.name]})
        if other:
            frappe.throw(_("Phiếu chuyển đã được xác nhận ở {0}").format(other))
    from supplycore.utils.scope import assert_warehouse_scope
    assert_warehouse_scope(tr.to_warehouse, _("nhận hàng vào kho này"))  # BR02
    doc.stock_entry, doc.from_warehouse, doc.to_warehouse = tr.stock_entry, tr.from_warehouse, tr.to_warehouse
    doc.in_transit_wh = tr.sc_in_transit_wh
    short = dmg = recv = 0
    for r in doc.items:
        if flt(r.qty_received) < 0 or flt(r.qty_damaged) < 0:
            frappe.throw(_("Dòng {0}: số lượng không âm").format(r.idx))
        if flt(r.qty_received) + flt(r.qty_damaged) > flt(r.qty_sent) + 1e-9:  # BR01
            frappe.throw(_("Dòng {0}: nhận + hỏng vượt SL gửi ({1:g})").format(r.idx, flt(r.qty_sent)), title=_("F28-BR01"))
        r.qty_short = flt(r.qty_sent) - flt(r.qty_received) - flt(r.qty_damaged)
        short += r.qty_short
        dmg += flt(r.qty_damaged)
        recv += flt(r.qty_received)
    doc.result = REFUSED if not recv and not dmg else (FULL if short < 1e-9 and dmg < 1e-9 else DIFF)


def _move(item, batch, uom, src, dst, qty, reason, entry_type="Material Transfer"):
    if flt(qty) <= 0:
        return None
    if batch and entry_type == "Material Transfer":
        return bs.transfer(batch, src, dst, qty, reason)
    se = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": entry_type, "posting_date": nowdate(),
                         "from_warehouse": src, "to_warehouse": dst if entry_type == "Material Transfer" else None,
                         "purpose": reason[:140], "remarks": reason[:500],
                         "items": [{"item": item, "uom": uom or frappe.db.get_value("SC Item", item, "uom"), "qty": qty, "batch": batch}]})
    se.flags.sc_status_change = True
    se.flags.ignore_permissions = True
    se.insert()
    se.submit()
    return se.name


def on_submit(doc):
    """(3)(4): thực nhận → kho nhận; hỏng → Biệt trữ của kho nhận (E2); thiếu ở lại Đang chuyển + alert (E1)."""
    reason = _("Xác nhận nhận {0} ({1})").format(doc.name, doc.transfer)
    # F28-E2 / UX-V07: hàng hỏng vào Biệt trữ CỦA KHO NHẬN — trước đây kho khoa không có kho con nên rơi về Kho Cách ly QC dùng chung
    quarantine = bs.ensure_temp_warehouse(doc.to_warehouse, bs.QUARANTINE) or doc.to_warehouse
    entries = []
    for r in doc.items:
        entries.append(_move(r.item, r.batch_no, r.uom, doc.in_transit_wh, doc.to_warehouse, r.qty_received, reason))
        entries.append(_move(r.item, r.batch_no, r.uom, doc.in_transit_wh, quarantine, r.qty_damaged, reason + _(" — hỏng")))
        if flt(r.qty_damaged) and r.batch_no:
            bs.refresh(r.batch_no, reason)
    doc.db_set({"stock_entries": json.dumps([e for e in entries if e]), "received_by": frappe.session.user, "received_on": now()})
    frappe.db.set_value("SC Transfer Request", doc.transfer, {"sc_receive_status": doc.result, "sc_transfer_receipt": doc.name,
                                                              "status": "Received"})
    from supplycore.utils.urgent_request import sync_flags
    sync_flags("SC Transfer Request", doc.transfer)  # UX-R7-G1-05
    frappe.db.set_value("SC Alert", {"alert_type": "transfer_unconfirmed", "reference_name": doc.transfer, "resolved": 0},
                        "resolved", 1)
    from supplycore.utils.ward_cabinet import on_transfer_progress
    on_transfer_progress(doc.transfer)  # F29: phiếu bù tủ → Đã nhận
    if doc.result != FULL:
        lines = "; ".join(f"{r.item} lô {r.batch_no or '—'}: thiếu {flt(r.qty_short):g}, hỏng {flt(r.qty_damaged):g}"
                          for r in doc.items if flt(r.qty_short) or flt(r.qty_damaged))
        # UX-V88-01: nói rõ hàng hỏng đang ở đâu và việc tiếp theo
        if any(flt(r.qty_damaged) for r in doc.items):
            note = _("Hàng hỏng đã vào {0} — Trưởng phòng bấm Xử lý hàng hỏng (trả về Biệt trữ của kho xuất hoặc ghi giảm).").format(quarantine)
            lines = lines + ". " + note
            doc.db_set("remarks", ((doc.remarks or "").strip() + "\n" + note).strip())
        for u in _managers(doc.from_warehouse, doc.to_warehouse):  # HDND-C-04
            frappe.get_doc({"doctype": "SC Alert", "alert_type": "transfer_discrepancy", "severity": "Warning", "alert_date": now(),
                            "reference_doctype": "SC Transfer Receipt", "reference_name": doc.name, "assigned_to": u,
                            "title": _("Chênh lệch chuyển kho {0} → {1}").format(doc.from_warehouse, doc.to_warehouse)[:140],
                            "message": lines[:1000]}).insert(ignore_permissions=True)


def _managers(*warehouses):
    """HDND-C-04: Quản lý phụ trách kho xuất / kho nhận (phạm vi kho), không còn lấy 3 Quản lý đầu danh sách."""
    return bs.managers_of(*warehouses)


def resolve_shortage(doc, action):
    """E1: QL kho trả phần thiếu về kho xuất hoặc ghi giảm (xuất khỏi kho Đang chuyển)."""
    if "SupplyCore Manager" not in frappe.get_roles() and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ Trưởng phòng VT / Trưởng khoa Dược xử lý chênh lệch nhận hàng"), frappe.PermissionError)
    if doc.docstatus != 1 or doc.shortage_action:
        frappe.throw(_("Phiếu chưa xác nhận hoặc đã xử lý phần thiếu"))
    if action not in ("Trả về kho xuất", "Ghi giảm"):
        frappe.throw(_("Chọn Trả về kho xuất hoặc Ghi giảm"))
    reason = _("Xử lý thiếu chuyển kho {0}: {1}").format(doc.name, action)
    entries = json.loads(doc.stock_entries or "[]")
    for r in doc.items:
        if flt(r.qty_short) <= 0:
            continue
        if action == "Trả về kho xuất":
            entries.append(_move(r.item, r.batch_no, r.uom, doc.in_transit_wh, doc.from_warehouse, r.qty_short, reason))
        else:
            entries.append(_move(r.item, r.batch_no, r.uom, doc.in_transit_wh, None, r.qty_short, reason, "Material Issue"))
    doc.db_set({"shortage_action": action, "shortage_resolved_by": frappe.session.user,
                "stock_entries": json.dumps([e for e in entries if e])})
    _close_alert_if_done(doc)
    return action


def _close_alert_if_done(doc):
    """UX-V88-01: cảnh báo chênh lệch chỉ đóng khi cả phần thiếu và phần hỏng đã xử lý."""
    short_left = any(flt(r.qty_short) > 0 for r in doc.items) and not doc.get("shortage_action")
    dmg_left = any(flt(r.qty_damaged) > 0 for r in doc.items) and not doc.get("damaged_action")
    if not short_left and not dmg_left:
        # UX-V89-03: ghi ai / lúc nào / cách xử lý
        how = "; ".join(x for x in [_("Phần thiếu: {0}").format(doc.shortage_action) if doc.get("shortage_action") else "",
                                    _("Hàng hỏng: {0}").format(doc.damaged_action) if doc.get("damaged_action") else ""] if x)
        for a in frappe.get_all("SC Alert", filters={"alert_type": "transfer_discrepancy", "reference_name": doc.name, "resolved": 0}, pluck="name"):
            frappe.db.set_value("SC Alert", a, {"resolved": 1, "resolved_by": frappe.session.user, "resolved_at": now(),
                                                "resolution_action": "Acted Upon",
                                                "remarks": _("Đã xử lý chênh lệch nhận chuyển kho — {0}").format(how)}, update_modified=False)
        # UX-V89-04: bỏ câu nhắc "Trưởng phòng bấm Xử lý hàng hỏng" sau khi đã xử lý
        if doc.get("remarks") and "Xử lý hàng hỏng" in doc.remarks and doc.get("damaged_action"):
            doc.db_set("remarks", "\n".join(l for l in doc.remarks.split("\n") if "Xử lý hàng hỏng" not in l)
                       + "\n" + _("Đã xử lý: {0}").format(how))


def resolve_damaged(doc, action):
    """UX-V88-01: hàng hỏng ở Biệt trữ của kho nhận → trả về Biệt trữ của kho xuất, hoặc ghi giảm (xuất hủy)."""
    if "SupplyCore Manager" not in frappe.get_roles() and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ Trưởng phòng VT / Trưởng khoa Dược xử lý hàng hỏng khi nhận chuyển kho"), frappe.PermissionError)
    if doc.docstatus != 1 or doc.get("damaged_action"):
        frappe.throw(_("Phiếu chưa xác nhận hoặc đã xử lý hàng hỏng"))
    if not any(flt(r.qty_damaged) > 0 for r in doc.items):
        frappe.throw(_("Phiếu không có hàng hỏng"))
    if action not in ("Trả về kho xuất", "Ghi giảm"):
        frappe.throw(_("Chọn Trả về kho xuất hoặc Ghi giảm"))
    src = bs.ensure_temp_warehouse(doc.to_warehouse, bs.QUARANTINE) or doc.to_warehouse
    dst = (bs.ensure_temp_warehouse(doc.from_warehouse, bs.QUARANTINE) or doc.from_warehouse) if action == "Trả về kho xuất" else None
    reason = _("Xử lý hàng hỏng chuyển kho {0}: {1}").format(doc.name, action)
    entries = json.loads(doc.stock_entries or "[]")
    for r in doc.items:
        if flt(r.qty_damaged) <= 0:
            continue
        if action == "Trả về kho xuất":
            entries.append(_move(r.item, r.batch_no, r.uom, src, dst, r.qty_damaged, reason))
        else:
            entries.append(_move(r.item, r.batch_no, r.uom, src, None, r.qty_damaged, reason, "Material Issue"))
        if r.batch_no:
            bs.refresh(r.batch_no, reason)
    doc.db_set({"damaged_action": action, "damaged_resolved_by": frappe.session.user,
                "stock_entries": json.dumps([e for e in entries if e])})
    doc.reload()
    _close_alert_if_done(doc)
    return action


@frappe.whitelist()
def waiting_list():
    """Danh sách Chờ nhận trong phạm vi kho nhận của người dùng (F02)."""
    from supplycore.utils.scope import warehouse_condition
    return frappe.db.sql(f"""SELECT tr.name, tr.from_warehouse, tr.to_warehouse, tr.stock_entry, tr.total_qty, se.modified sent_on,
            TIMESTAMPDIFF(HOUR, se.modified, NOW()) hours, tr.requested_for_department
        FROM `tabSC Transfer Request` tr JOIN `tabSC Stock Entry` se ON se.name = tr.stock_entry AND se.docstatus = 1
        WHERE tr.sc_receive_status = 'Chờ nhận'{warehouse_condition('tr.to_warehouse')}
          AND NOT EXISTS (SELECT 1 FROM `tabSC Transfer Receipt` r WHERE r.transfer = tr.name AND r.docstatus = 1)
        ORDER BY se.modified""", as_dict=True)


def hourly_check():
    """E3: quá 24 giờ chưa xác nhận → alert bên nhận và kho xuất; quá hạn F01 (transfer_receive_overdue_days) → QL kho."""
    warn = 24
    overdue = max((cint(settings.get("transfer_receive_overdue_days")) or 3) * 24, warn)
    n = 0
    for r in frappe.db.sql("""SELECT tr.name, tr.owner, tr.requested_by, tr.from_warehouse, tr.to_warehouse, se.modified sent_on, se.owner se_owner
            FROM `tabSC Transfer Request` tr JOIN `tabSC Stock Entry` se ON se.name = tr.stock_entry AND se.docstatus = 1
            WHERE tr.sc_receive_status = 'Chờ nhận'""", as_dict=True):
        hours = time_diff_in_hours(now_datetime(), r.sent_on)
        if hours < warn:
            continue
        level = "Critical" if hours >= overdue else "Warning"
        if frappe.db.exists("SC Alert", {"alert_type": "transfer_unconfirmed", "reference_name": r.name, "severity": level, "resolved": 0}):
            continue
        users = {r.requested_by or r.owner, r.se_owner} | (set(_managers(r.from_warehouse, r.to_warehouse)) if level == "Critical" else set())
        for u in [u for u in users if u and u != "Administrator"] or [None]:
            frappe.get_doc({"doctype": "SC Alert", "alert_type": "transfer_unconfirmed", "severity": level, "alert_date": now(),
                            "reference_doctype": "SC Transfer Request", "reference_name": r.name, "assigned_to": u,
                            "title": _("Phiếu chuyển {0} chưa xác nhận nhận sau {1:.0f} giờ").format(r.name, hours)[:140],
                            "message": _("Kho nhận {0}").format(r.to_warehouse)}).insert(ignore_permissions=True)
            n += 1
    return n


@frappe.whitelist(methods=["POST"])
def confirm_on_mobile(transfer, rows=None, remarks=None):
    """UX-V06 (mục 0.3 điểm 7): xác nhận nhận chuyển kho trên app di động trong một lần gọi.

    rows: [{idx, qty_received, qty_damaged, note}] theo thứ tự dòng của phiếu xác nhận. Cùng kiểm tra như web
    (F28-BR01, phạm vi kho F02) vì đi qua chính phiếu SC Transfer Receipt.
    """
    import json

    if not frappe.has_permission("SC Transfer Receipt", "create"):
        frappe.throw(_("Không có quyền xác nhận nhận hàng"), frappe.PermissionError)
    rows = json.loads(rows) if isinstance(rows, str) else (rows or [])
    doc = frappe.get_doc("SC Transfer Receipt", make_receipt(transfer))
    by_idx = {cint(r.get("idx")): r for r in rows}
    for it in doc.items:
        r = by_idx.get(cint(it.idx))
        if r:
            it.qty_received = flt(r.get("qty_received"))
            it.qty_damaged = flt(r.get("qty_damaged"))
            it.note = (r.get("note") or "").strip() or None
    if remarks:
        doc.remarks = remarks
    doc.save()
    doc.submit()
    return {"name": doc.name, "result": doc.get("result")}
