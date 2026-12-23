"""F29 — Tủ trực, cơ số tại khoa và bù tủ.

Tủ trực = SC Warehouse có sc_is_ward_cabinet. Cơ số (SC Cabinet Par Level) duyệt qua F03, có phiên bản theo
effective_from (BR03). Phiếu bù (SC Cabinet Replenishment): SL bù = cơ số − tồn tủ, kẹp trong [0, tối đa − tồn] (BR02);
submit → sinh SC Transfer Request loại Replenishment (đã duyệt) từ kho cấp; kho cấp xuất FEFO → hai bước qua kho
Đang chuyển (F28) → khoa xác nhận nhận.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, getdate, now, now_datetime, nowdate

ACTIVE, PENDING, EXPIRED = "Hiệu lực", "Chờ hiệu lực", "Hết hiệu lực"
NEAR_EXPIRY_DAYS = 60
HIS_DIFF_PCT = 10


def is_cabinet(wh):
    return bool(wh) and bool(cint(frappe.get_cached_value("SC Warehouse", wh, "sc_is_ward_cabinet")))


# ---------------------------------------------------------------------------
# Cơ số
# ---------------------------------------------------------------------------
def active_par(cabinet, on=None):
    """BR03: cơ số đã submit có effective_from ≤ ngày, mới nhất."""
    r = frappe.get_all("SC Cabinet Par Level", filters={"cabinet": cabinet, "docstatus": 1,
                                                       "effective_from": ["<=", getdate(on or nowdate())]},
                       order_by="effective_from desc, creation desc", pluck="name", limit=1)
    return r[0] if r else None


def par_map(cabinet, on=None):
    name = active_par(cabinet, on)
    if not name:
        return None, {}
    rows = frappe.get_all("SC Cabinet Par Item", filters={"parent": name, "parenttype": "SC Cabinet Par Level"},
                          fields=["item", "item_name", "uom", "par_qty", "min_qty", "max_qty"])
    return name, {r.item: r for r in rows}


def validate_par(doc):
    if not is_cabinet(doc.cabinet):
        frappe.throw(_("{0} chưa được đánh dấu là tủ trực").format(doc.cabinet))
    seen = set()
    for r in doc.items:
        if r.item in seen:
            frappe.throw(_("Vật tư {0} lặp lại").format(r.item))
        seen.add(r.item)
        if flt(r.par_qty) <= 0:
            frappe.throw(_("Dòng {0}: cơ số phải lớn hơn 0").format(r.idx))
        if not flt(r.max_qty):
            r.max_qty = r.par_qty
        if flt(r.min_qty) < 0 or flt(r.min_qty) > flt(r.par_qty) or flt(r.par_qty) > flt(r.max_qty):
            frappe.throw(_("Dòng {0} {1}: cần 0 ≤ tối thiểu ≤ cơ số ≤ tối đa").format(r.idx, r.item))
    if doc.docstatus == 0:
        doc.status = "Nháp"


def activate_par(doc):
    if getdate(doc.effective_from) > getdate(nowdate()):
        doc.db_set("status", PENDING)
        return
    _switch_to(doc.name)


def _switch_to(name):
    doc = frappe.get_doc("SC Cabinet Par Level", name)
    for old in frappe.get_all("SC Cabinet Par Level", filters={"cabinet": doc.cabinet, "docstatus": 1, "status": ACTIVE,
                                                               "name": ["!=", name]}, pluck="name"):
        frappe.db.set_value("SC Cabinet Par Level", old, {"status": EXPIRED, "replaced_by": name})
    doc.db_set("status", ACTIVE)


def cancel_par(doc):
    doc.db_set("status", "Nháp")
    prev = frappe.get_all("SC Cabinet Par Level", filters={"replaced_by": doc.name, "docstatus": 1},
                          order_by="effective_from desc", pluck="name", limit=1)
    if prev and doc.status in (ACTIVE, "Nháp"):
        frappe.db.set_value("SC Cabinet Par Level", prev[0], {"status": ACTIVE, "replaced_by": None})


# ---------------------------------------------------------------------------
# Tồn tủ
# ---------------------------------------------------------------------------
def cabinet_stock(cabinet):
    return {r[0]: flt(r[1]) for r in frappe.db.sql("""SELECT item, SUM(qty_change) FROM `tabSC Stock Ledger Entry`
        WHERE warehouse = %s AND is_cancelled = 0 GROUP BY item""", cabinet)}


def near_expiry(cabinet, days=NEAR_EXPIRY_DAYS):
    """E3: {item: [(batch, qty, expiry)]} lô trong tủ hết hạn trong ≤ days ngày."""
    out = {}
    for item, batch, qty, exp in frappe.db.sql("""SELECT sle.item, sle.batch, SUM(sle.qty_change), b.expiry_date
            FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Batch` b ON b.name = sle.batch
            WHERE sle.warehouse = %s AND sle.is_cancelled = 0 AND b.expiry_date IS NOT NULL AND b.expiry_date <= %s
            GROUP BY sle.item, sle.batch HAVING SUM(sle.qty_change) > 0""", (cabinet, add_days(nowdate(), days))):
        out.setdefault(item, []).append((batch, flt(qty), exp))
    return out


def consumed_since(cabinet, since):
    """Lượng ra khỏi tủ (dùng cho người bệnh, trả kho…) từ lần bù trước."""
    cond, args = "", [cabinet]
    if since:
        cond, args = " AND TIMESTAMP(posting_date, IFNULL(posting_time, '00:00:00')) > %s", [cabinet, get_datetime(since)]
    return {r[0]: -flt(r[1]) for r in frappe.db.sql(f"""SELECT item, SUM(qty_change) FROM `tabSC Stock Ledger Entry`
        WHERE warehouse = %s AND is_cancelled = 0 AND qty_change < 0 {cond} GROUP BY item""", args)}


def his_consumed(cabinet, since):
    """E4: tiêu hao theo HIS (F31). Trả None khi chưa có nguồn HIS."""
    if not frappe.db.table_exists("SC Consumption Record") or not frappe.db.exists("SC Consumption Record", {"warehouse": cabinet, "docstatus": 1}):
        return None
    try:
        return {r[0]: flt(r[1]) for r in frappe.db.sql("""SELECT item, SUM(qty) FROM `tabSC Consumption Record`
            WHERE warehouse = %s AND docstatus = 1 AND status = 'Đã trừ kho' AND consumed_on > %s GROUP BY item""",
                                                         (cabinet, get_datetime(since) if since else "2000-01-01"))}
    except Exception:
        return None


def cap(par_row, current, near=0):
    """BR02: 0 ≤ bù ≤ tối đa − (tồn − SL đổi lô)."""
    usable = flt(current) - flt(near)
    want = max(0.0, flt(par_row.par_qty) - usable)
    room = max(0.0, flt(par_row.max_qty or par_row.par_qty) - usable)
    return min(want, room), room


# ---------------------------------------------------------------------------
# Phiếu bù
# ---------------------------------------------------------------------------
def fill_lines(doc):
    """(2) SL bù = cơ số − tồn hiện tại (AC01); E3 cộng thêm SL đổi lô; E4 ghi tiêu hao HIS."""
    par, pm = par_map(doc.cabinet, doc.posting_date)
    if not par:
        frappe.throw(_("Tủ {0} chưa có cơ số hiệu lực").format(doc.cabinet))
    doc.par_level = par
    stock = cabinet_stock(doc.cabinet)
    near = near_expiry(doc.cabinet) if cint(doc.swap_near_expiry) else {}
    since = frappe.get_cached_value("SC Warehouse", doc.cabinet, "sc_last_replenished")
    used = consumed_since(doc.cabinet, since)
    his = his_consumed(doc.cabinet, since)
    doc.set("items", [])
    for item, p in pm.items():
        cur = stock.get(item, 0)
        nq = sum(q for _b, q, _e in near.get(item, []))
        qty, _room = cap(p, cur, nq)
        if flt(qty) <= 0 and not nq:  # UX-V8-04: vật tư đủ cơ số, không đổi lô → không đưa vào phiếu
            continue
        note = []
        if nq:
            note.append(_("Đổi lô: {0}").format(", ".join(f"{b} ({q:g}, HSD {frappe.format(e, {'fieldtype': 'Date'})})"
                                                         for b, q, e in near[item])))
        h = his.get(item, 0) if his is not None else None
        if h is not None and qty and abs(h - qty) / qty * 100 > HIS_DIFF_PCT:
            note.append(_("Tiêu hao HIS {0:g} lệch SL bù {1:g} > {2}%").format(h, qty, HIS_DIFF_PCT))
        doc.append("items", {"item": item, "item_name": p.item_name, "uom": p.uom, "par_qty": p.par_qty, "min_qty": p.min_qty,
                             "max_qty": p.max_qty, "current_qty": cur, "consumed_qty_since_last": used.get(item, 0),
                             "his_consumed_qty": h or 0, "replenish_qty": qty, "near_expiry_qty": nq,
                             "note": "; ".join(note)[:140]})


def validate_replenishment(doc):
    # UX-V59-11: tủ đã có phiếu bù đang mở (nháp / chờ) → cảnh báo, tránh bù đôi khi ghi sổ cả hai
    if doc.cabinet and doc.docstatus == 0:
        other = frappe.db.get_value("SC Cabinet Replenishment",
                                    {"cabinet": doc.cabinet, "docstatus": 0, "name": ["!=", doc.name or ""]}, "name")
        if other:  # UX-V60-04: nhắc mỗi lần lưu, không chỉ lần đầu
            frappe.msgprint(_("Tủ {0} đang có phiếu bù chưa ghi sổ {1} — kiểm tra tránh bù hai lần (xóa phiếu thừa).").format(
                doc.cabinet, other), indicator="orange", alert=True)
    _validate_replenishment(doc)


def _validate_replenishment(doc):
    if not is_cabinet(doc.cabinet):
        frappe.throw(_("{0} không phải tủ trực").format(doc.cabinet))
    doc.supplying_store = doc.supplying_store or frappe.get_cached_value("SC Warehouse", doc.cabinet, "sc_supplying_store")
    if not doc.items and doc.docstatus == 0:
        fill_lines(doc)
    par, pm = par_map(doc.cabinet, doc.posting_date)
    if not par:
        frappe.throw(_("Tủ {0} chưa có cơ số hiệu lực").format(doc.cabinet))
    doc.par_level = par
    stock = cabinet_stock(doc.cabinet)
    for r in doc.items:
        p = pm.get(r.item)
        if not p:  # BR01
            frappe.throw(_("Dòng {0}: {1} không có trong cơ số đang hiệu lực của {2}").format(
                r.idx, frappe.get_cached_value("SC Item", r.item, "item_name") or r.item, doc.cabinet), title=_("F29-BR01"))
        r.current_qty = stock.get(r.item, 0)
        r.par_qty, r.min_qty, r.max_qty = p.par_qty, p.min_qty, p.max_qty
        _q, room = cap(p, r.current_qty, r.near_expiry_qty if cint(doc.swap_near_expiry) else 0)
        if flt(r.replenish_qty) < 0 or flt(r.replenish_qty) > room + 1e-9:  # BR02
            frappe.throw(_("{0}: SL bù {1:g} phải trong khoảng 0 – {2:g} (tối đa − tồn)").format(r.item, flt(r.replenish_qty), room),
                         title=_("F29-BR02"))
    doc.items = [r for r in doc.items if flt(r.replenish_qty) > 0 or doc.docstatus == 0]
    for i, r in enumerate(doc.items, 1):
        r.idx = i
    doc.total_replenish_qty = sum(flt(r.replenish_qty) for r in doc.items)
    if doc.docstatus == 0:
        doc.status = "Nháp"


def submit_replenishment(doc):
    """(3)(4): phiếu chuyển Replenishment đã duyệt từ kho cấp → tủ; đổi lô → phiếu trả kho nháp."""
    lines = [r for r in doc.items if flt(r.replenish_qty) > 0]
    if not lines:
        frappe.throw(_("Không có dòng nào cần bù"))
    tr = frappe.get_doc({"doctype": "SC Transfer Request", "request_date": doc.posting_date, "required_by": doc.posting_date,
                         "transfer_type": "Replenishment",
                         "from_warehouse": doc.supplying_store, "to_warehouse": doc.cabinet,
                         "requested_by": frappe.session.user, "requested_for_department": doc.department,
                         "remarks": _("Bù tủ trực {0} ({1})").format(doc.name, doc.mode),
                         "items": [{"item": r.item, "uom": r.uom, "requested_qty": r.replenish_qty,
                                    "approved_qty": r.replenish_qty, "batch": r.batch} for r in lines]})
    tr.flags.ignore_permissions = True
    tr.flags.from_cabinet = True  # cơ số đã được khoa Dược duyệt (F03) → không cần duyệt lại từng lần bù
    tr.requires_manager_approval = 0  # UX-V33-02: bù trong cơ số đã duyệt — hiển thị đúng, không ghi "Cần Trưởng phòng VT duyệt"
    tr.insert()
    tr.submit()
    from supplycore.utils import approval as eng
    eng._log(tr, eng.LOG_APPROVE, _("Bù tủ trực trong cơ số đã duyệt ({0}) — không duyệt lại từng lần bù").format(
        doc.par_level or doc.name), step={})
    tr.db_set({"approval_status": eng.APPROVED, "requires_manager_approval": 0}, update_modified=False)
    doc.db_set({"linked_transfer": tr.name, "status": "Chờ cấp"})
    swaps = [(r, b, q) for r in doc.items if flt(r.near_expiry_qty) > 0
             for b, q, _e in near_expiry(doc.cabinet).get(r.item, [])]
    if swaps and cint(doc.swap_near_expiry):
        ret = frappe.get_doc({"doctype": "SC Transfer Request", "request_date": doc.posting_date, "required_by": doc.posting_date,
                              "transfer_type": "Return to Main",
                              "from_warehouse": doc.cabinet, "to_warehouse": doc.supplying_store,
                              "requested_by": frappe.session.user, "requested_for_department": doc.department,
                              "remarks": _("Trả lô sắp hết hạn khi bù tủ {0}").format(doc.name),
                              "items": [{"item": r.item, "uom": r.uom, "requested_qty": q, "approved_qty": q, "batch": b}
                                        for r, b, q in swaps]})
        ret.flags.ignore_permissions = True
        ret.insert()
    frappe.db.set_value("SC Warehouse", doc.cabinet, "sc_last_replenished", now())
    frappe.clear_document_cache("SC Warehouse", doc.cabinet)


def cancel_replenishment(doc):
    if doc.linked_transfer:
        tr = frappe.get_doc("SC Transfer Request", doc.linked_transfer)
        if tr.stock_entry and frappe.db.get_value("SC Stock Entry", tr.stock_entry, "docstatus") == 1:
            frappe.throw(_("Kho đã xuất hàng ({0}) — không hủy được phiếu bù").format(tr.stock_entry))
        if tr.docstatus == 1:
            tr.flags.ignore_permissions = True
            tr.cancel()
    doc.db_set("status", "Đã hủy")


def on_transfer_progress(tr_name):
    """Đồng bộ trạng thái phiếu bù theo phiếu chuyển (SE submit → Đang chuyển; khoa xác nhận → Đã nhận)."""
    rep = frappe.db.get_value("SC Cabinet Replenishment", {"linked_transfer": tr_name, "docstatus": 1}, "name")
    if not rep:
        return
    tr = frappe.db.get_value("SC Transfer Request", tr_name, ["status", "sc_receive_status"], as_dict=True)
    st = "Đã nhận" if tr.status == "Received" else ("Đang chuyển" if tr.status == "In Transit" else None)
    if tr.sc_receive_status in ("Nhận có chênh lệch", "Từ chối"):
        st = "Nhận có chênh lệch"  # UX-V33-08: không ghi "Đã nhận" khi khoa nhận thiếu / hỏng
    if st:
        frappe.db.set_value("SC Cabinet Replenishment", rep, "status", st)
    for r in frappe.get_all("SC Transfer Request Item", filters={"parent": tr_name}, fields=["item", "transferred_qty"]):
        frappe.db.sql("""UPDATE `tabSC Cabinet Replenishment Item` SET issued_qty = %s WHERE parent = %s AND item = %s""",
                      (flt(r.transferred_qty), rep, r.item))


# ---------------------------------------------------------------------------
# AC02: chặn cấp item ngoài cơ số vào tủ
# ---------------------------------------------------------------------------
def _guard(cabinet, items, on=None):
    if not is_cabinet(cabinet):
        return
    par, pm = par_map(cabinet, on)
    bad = sorted({r.item for r in items if r.item and r.item not in pm})
    if bad:
        frappe.throw(_("{0}: {1} không có trong cơ số tủ trực đang hiệu lực{2}").format(
            cabinet, ", ".join(bad[:10]), "" if par else _(" (tủ chưa có cơ số)")), title=_("F29-BR01"))


def guard_transfer(doc, method=None):
    if doc.docstatus < 2 and doc.get("transfer_type") != "Return to Main":
        _guard(doc.to_warehouse, doc.items, doc.request_date)


def guard_stock_entry(doc, method=None):
    if doc.docstatus < 2 and doc.get("to_warehouse") and doc.get("entry_type") in ("Material Transfer", "Material Receipt", None, ""):
        _guard(doc.to_warehouse, doc.items, doc.posting_date)


# ---------------------------------------------------------------------------
# Job, màn hình
# ---------------------------------------------------------------------------
def _open_draft(cabinet):
    return frappe.db.get_value("SC Cabinet Replenishment", {"cabinet": cabinet, "docstatus": 0}, "name")


def _alert(cabinet, kind, title, msg, severity="Warning"):
    if frappe.db.exists("SC Alert", {"alert_type": kind, "reference_name": cabinet, "title": title}):
        return
    users = [u for u in [frappe.get_cached_value("SC Warehouse", cabinet, "sc_cabinet_owner")] if u] or \
        frappe.get_all("Has Role", filters={"role": "SupplyCore Manager", "parenttype": "User"}, pluck="parent")[:3]
    for u in users:
        frappe.get_doc({"doctype": "SC Alert", "alert_type": kind, "severity": severity, "alert_date": now(),
                        "reference_doctype": "SC Warehouse", "reference_name": cabinet, "assigned_to": u,
                        "title": title[:140], "message": msg[:1000]}).insert(ignore_permissions=True)


def daily_replenish(on=None):
    """(2) Theo chu kỳ tạo nháp phiếu bù; E1 dư tồn → alert; cơ số đến ngày hiệu lực → bật."""
    d = getdate(on or nowdate())
    for name in frappe.get_all("SC Cabinet Par Level", filters={"docstatus": 1, "status": PENDING, "effective_from": ["<=", d]},
                               order_by="effective_from", pluck="name"):
        _switch_to(name)
    made = []
    for cab in frappe.get_all("SC Warehouse", filters={"sc_is_ward_cabinet": 1, "disabled": 0},
                              fields=["name", "sc_replenish_cycle", "sc_supplying_store"]):
        par, pm = par_map(cab.name, d)
        if not par or not cab.sc_supplying_store:
            continue
        stock = cabinet_stock(cab.name)
        over = [f"{i} ({stock.get(i, 0):g}/{flt(p.max_qty):g})" for i, p in pm.items() if flt(p.max_qty) and stock.get(i, 0) > flt(p.max_qty)]
        if over:  # E1
            _alert(cab.name, "cabinet_over_par", _("Tủ {0} dư tồn so với tối đa — đề xuất trả kho ({1})").format(cab.name, d),
                   ", ".join(over))
        below = any(stock.get(i, 0) < flt(p.min_qty) for i, p in pm.items())
        due = {"Hằng ngày": True, "Hằng tuần": d.weekday() == 0, "Khi dưới mức": below}.get(cab.sc_replenish_cycle or "Hằng ngày")
        if not due:
            continue
        if any(flt(p.par_qty) - stock.get(i, 0) > 0 for i, p in pm.items()):
            existing = _open_draft(cab.name)
            doc = frappe.get_doc("SC Cabinet Replenishment", existing) if existing else frappe.get_doc(
                {"doctype": "SC Cabinet Replenishment", "cabinet": cab.name, "mode": "Tự động", "posting_date": d})
            fill_lines(doc)
            doc.flags.ignore_permissions = True
            doc.save()
            made.append(doc.name)
    return made


@frappe.whitelist()
def make_manual(cabinet):
    """E2: bù đột xuất (Tay) khi tồn dưới mức giữa chu kỳ."""
    if not frappe.has_permission("SC Cabinet Replenishment", "create"):
        frappe.throw(_("Không có quyền lập phiếu bù"), frappe.PermissionError)
    existing = _open_draft(cabinet)
    if existing:
        # UX-V33-01: nháp cũ được tính lại theo tồn tủ hiện tại trước khi mở (trước đây giữ số của ngày lập)
        d = frappe.get_doc("SC Cabinet Replenishment", existing)
        old_date = d.posting_date
        d.posting_date = nowdate()
        fill_lines(d)
        d.flags.ignore_permissions = True
        d.save()
        if str(old_date) != str(d.posting_date):
            d.add_comment("Comment", _("Tính lại theo tồn tủ ngày {0} (nháp lập ngày {1})").format(
                frappe.format(d.posting_date, {"fieldtype": "Date"}), frappe.format(old_date, {"fieldtype": "Date"})))
        return existing
    doc = frappe.get_doc({"doctype": "SC Cabinet Replenishment", "cabinet": cabinet, "mode": "Tay", "posting_date": nowdate()})
    fill_lines(doc)
    doc.insert()
    return doc.name


@frappe.whitelist()
def overview(department=None):
    """Màn hình Tủ trực: tồn so với cơ số từng tủ."""
    from supplycore.utils.scope import allowed_warehouses
    allowed = allowed_warehouses()
    out = []
    filters = {"sc_is_ward_cabinet": 1, "disabled": 0}
    if department:
        filters["department"] = department
    for cab in frappe.get_all("SC Warehouse", filters=filters, fields=["name", "department", "sc_supplying_store",
                                                                       "sc_replenish_cycle", "sc_cabinet_owner", "sc_last_replenished"],
                              order_by="department, name"):
        if allowed is not None and cab.name not in allowed:
            continue
        par, pm = par_map(cab.name)
        stock = cabinet_stock(cab.name)
        near = near_expiry(cab.name)
        lines = []
        for i, p in pm.items():
            cur = stock.get(i, 0)
            lines.append({"item": i, "item_name": p.item_name, "uom": p.uom, "par": flt(p.par_qty), "min": flt(p.min_qty),
                          "max": flt(p.max_qty), "current": cur, "pct": round(cur / flt(p.par_qty) * 100) if flt(p.par_qty) else 0,
                          "state": "over" if flt(p.max_qty) and cur > flt(p.max_qty) else ("low" if cur < flt(p.min_qty) else
                                                                                         ("ok" if cur >= flt(p.par_qty) else "mid")),
                          "near_expiry": sum(q for _b, q, _e in near.get(i, []))})
        open_rep = frappe.get_all("SC Cabinet Replenishment", filters={"cabinet": cab.name, "status": ["in", ["Nháp", "Chờ cấp", "Đang chuyển"]],
                                                                       "docstatus": ["<", 2]},
                                  fields=["name", "status", "mode"], order_by="creation desc", limit=3)
        out.append(dict(cab, par_level=par, lines=lines, open=open_rep,
                        low=sum(1 for x in lines if x["state"] == "low"), over=sum(1 for x in lines if x["state"] == "over")))
    return out
