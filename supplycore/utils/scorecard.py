"""F13 — Đánh giá nhà cung cấp.

Phiếu đánh giá (SC Supplier Scorecard) theo kỳ 6 hoặc 12 tháng, theo mẫu tiêu chí (SC Supplier Scorecard Template).
Tiêu chí tự động tính từ dữ liệu; tiêu chí tay chấm thang 1–5 (= 20 điểm mỗi mức). Hạng A ≥ 85, B 70–84, C 50–69, D < 50.
E1: < 3 phiếu nhận trong kỳ → Không đủ dữ liệu, không xếp hạng. E2: loại trừ đơn hàng / phiếu nhận có lý do.
Duyệt (F03, Trưởng phòng VT) → cập nhật SC Supplier: rating (0–5), hạng, phiếu gần nhất. Hạng D → đề xuất Tạm ngừng (F12-E2).
"""

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cint, flt, get_first_day, getdate, now, nowdate

MIN_RECEIPTS = 3
NO_DATA = "Không đủ dữ liệu"
DEFAULT_CRITERIA = [
    ("Giao đúng hẹn", "Tự động", "on_time", 30, "% dòng PO nhận đủ không muộn hơn ngày NCC hẹn (F19)"),
    ("Giao đủ số lượng", "Tự động", "fill_rate", 20, "Σ SL nhận / Σ SL đặt"),
    ("Chất lượng", "Tự động", "quality", 25, "1 − SL không đạt kiểm nhập (F21) / SL nhận"),
    ("Chứng từ đầy đủ", "Tự động", "docs_complete", 10, "% phiếu nhận đủ chứng từ ngay khi nhận (F20)"),
    ("Phối hợp, hậu mãi", "Tay", None, 15, "Thang 1–5"),
]


def grade_of(score):
    return "A" if score >= 85 else "B" if score >= 70 else "C" if score >= 50 else "D"


def default_template():
    return frappe.db.get_value("SC Supplier Scorecard Template", {"is_default": 1}, "name") or \
        frappe.db.get_value("SC Supplier Scorecard Template", {}, "name")


# ---------------------------------------------------------------------------
# Chỉ số tự động
# ---------------------------------------------------------------------------
def _excluded(doc):
    pos = {r.purchase_order for r in doc.exclusions if r.purchase_order}
    prs = {r.purchase_receipt for r in doc.exclusions if r.purchase_receipt}
    return pos, prs


def _po_lines(doc):
    """Dòng PO đến hạn giao trong kỳ (hẹn của NCC, hoặc ngày cần hàng)."""
    pos, _prs = _excluded(doc)
    rows = frappe.db.sql("""SELECT poi.name, poi.parent, poi.item, poi.qty, IFNULL(poi.sc_closed_qty, 0) closed,
            COALESCE(poi.sc_promised_date, po.sc_promised_date, poi.schedule_date, po.schedule_date) due
        FROM `tabSC Purchase Order Item` poi JOIN `tabSC Purchase Order` po ON po.name = poi.parent
        WHERE po.supplier = %s AND po.docstatus = 1 AND po.status != 'Cancelled'
          AND COALESCE(poi.sc_promised_date, po.sc_promised_date, poi.schedule_date, po.schedule_date) BETWEEN %s AND %s""",
                         (doc.supplier, doc.period_from, doc.period_to), as_dict=True)
    rows = [r for r in rows if r.parent not in pos]
    for r in rows:
        rec = frappe.db.sql("""SELECT COALESCE(SUM(pri.qty), 0) q, MAX(pr.posting_date) last FROM `tabSC Purchase Receipt Item` pri
            JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
            WHERE (pri.po_item_ref = %s
                   -- UX-V11-05: phiếu nhận cũ không gắn dòng PO → khớp theo PO + vật tư (trước đây bị bỏ sót, giao đủ bị thấp)
                   OR (IFNULL(pri.po_item_ref, '') = '' AND pr.purchase_order = %s AND pri.item = %s))
              AND pr.docstatus = 1 AND IFNULL(pr.is_return, 0) = 0 AND pr.posting_date <= %s""",
                            (r.name, r.parent, r.item, doc.period_to), as_dict=True)[0]
        r.received, r.last = flt(rec.q), rec.last
    return rows


def _receipts(doc):
    _pos, prs = _excluded(doc)
    names = frappe.get_all("SC Purchase Receipt", filters={"supplier": doc.supplier, "docstatus": 1, "is_return": 0,
                                                           "posting_date": ["between", [doc.period_from, doc.period_to]]}, pluck="name")
    return [n for n in names if n not in prs]


def metric(doc, key, cache):
    """Trả (điểm 0–100 hoặc None, chuỗi số liệu)."""
    if key in ("on_time", "fill_rate"):
        lines = cache.setdefault("lines", _po_lines(doc))
        if not lines:
            return None, _("Không có dòng đơn hàng đến hạn")
        if key == "on_time":
            ok = sum(1 for r in lines if r.received >= flt(r.qty) - flt(r.closed) - 1e-9 and r.last and getdate(r.last) <= getdate(r.due))
            return 100.0 * ok / len(lines), _("{0}/{1} dòng đúng hẹn").format(ok, len(lines))
        ordered = sum(flt(r.qty) - flt(r.closed) for r in lines)
        got = sum(min(r.received, flt(r.qty)) for r in lines)
        return (min(100.0, 100.0 * got / ordered) if ordered > 0 else None), _("nhận {0:g} / đặt {1:g}").format(got, ordered)
    prs = cache.setdefault("prs", _receipts(doc))
    if not prs:
        return None, _("Không có phiếu nhận")
    if key == "quality":
        rec = flt(frappe.db.sql("""SELECT COALESCE(SUM(qty), 0) FROM `tabSC Purchase Receipt Item`
            WHERE parent IN %s""", (tuple(prs),))[0][0])
        rej = flt(frappe.db.sql("""SELECT COALESCE(SUM(i.qty_rejected), 0) FROM `tabSC Inspection Record Item` i
            JOIN `tabSC Receiving Inspection Record` r ON r.name = i.parent AND r.docstatus = 1
            WHERE i.purchase_receipt IN %s""", (tuple(prs),))[0][0])
        if rec <= 0:
            return None, _("Không có số lượng nhận")
        return max(0.0, 100.0 * (1 - rej / rec)), _("không đạt {0:g} / nhận {1:g} ({2} phiếu nhận trong kỳ)").format(rej, rec, len(prs))
    if key == "docs_complete":
        # Đủ ngay khi nhận: không có chứng từ nào phải bổ sung sau (đặt hạn bổ sung) hoặc còn thiếu
        late = set(frappe.db.sql_list("""SELECT DISTINCT parent FROM `tabSC Receipt Doc Checklist` WHERE parent IN %s
            AND parenttype = 'SC Purchase Receipt' AND (received = 0 OR due_date IS NOT NULL)""", (tuple(prs),)))
        ok = len(prs) - len(late)
        return 100.0 * ok / len(prs), _("{0}/{1} phiếu đủ chứng từ khi nhận").format(ok, len(prs))
    return None, ""


# ---------------------------------------------------------------------------
# Phiếu đánh giá
# ---------------------------------------------------------------------------
def fill_lines(doc):
    tpl = frappe.get_doc("SC Supplier Scorecard Template", doc.template)
    old = {r.criterion: r for r in doc.lines}
    doc.set("lines", [])
    for c in tpl.criteria:
        o = old.get(c.criterion)
        doc.append("lines", {"criterion": c.criterion, "source": c.source, "metric_key": c.metric_key, "weight": c.weight,
                             "manual_rating": o.manual_rating if o else None, "scored_by": o.scored_by if o else None,
                             "note": o.note if o else None})


def validate_scorecard(doc):
    if getdate(doc.period_from) > getdate(doc.period_to):
        frappe.throw(_("Từ ngày phải trước đến ngày"))
    doc.template = doc.template or default_template()
    if not doc.template:
        frappe.throw(_("Chưa có mẫu đánh giá NCC"))
    for r in doc.exclusions:
        if not (r.purchase_order or r.purchase_receipt):
            frappe.throw(_("Dòng loại trừ phải chọn đơn hàng hoặc phiếu nhận"))
    if doc.docstatus != 0:
        return
    if not doc.lines or doc.flags.recompute or doc.has_value_changed("template"):
        fill_lines(doc)
    before = doc.get_doc_before_save()
    prev = {r.name: r.manual_rating for r in (before.lines if before else [])}
    cache = {}
    prs = _receipts(doc)
    cache["prs"] = prs
    doc.receipt_count = len(prs)
    doc.insufficient_data = 1 if len(prs) < MIN_RECEIPTS else 0
    total, wsum = 0.0, 0.0
    for r in doc.lines:
        if r.source == "Tay":
            if r.manual_rating and prev.get(r.name) != r.manual_rating:
                r.scored_by = frappe.session.user
            r.score = cint(r.manual_rating) * 20 if r.manual_rating else None
            r.raw_value = _("Mức {0}/5").format(r.manual_rating) if r.manual_rating else _("Chưa chấm")
        else:
            s, raw = metric(doc, r.metric_key, cache)
            r.score, r.raw_value = (round(s, 1) if s is not None else None), raw
        r.weighted = round(flt(r.score) * flt(r.weight) / 100, 2) if r.score is not None else 0
        if r.score is not None:
            total += flt(r.score) * flt(r.weight)
            wsum += flt(r.weight)
    # Tiêu chí không có số liệu: chia lại trọng số cho các tiêu chí còn lại
    doc.total_score = round(total / wsum, 1) if wsum else 0
    if doc.insufficient_data:
        doc.grade = NO_DATA
        doc.recommendation = "Không xếp hạng"
    else:
        doc.grade = grade_of(doc.total_score)
        if not doc.recommendation or doc.recommendation == "Không xếp hạng":
            doc.recommendation = {"A": "Tiếp tục hợp tác", "B": "Tiếp tục hợp tác", "C": "Tiếp tục, yêu cầu khắc phục",
                                  "D": "Đề xuất tạm ngừng"}[doc.grade]
    if doc.get("approval_status") in (None, "", "Nháp"):
        doc.status = "Nháp"


def _manual_missing(doc):
    return [r.criterion for r in doc.lines if r.source == "Tay" and not r.manual_rating]


def before_approval_start(doc):
    miss = _manual_missing(doc)
    if miss and not doc.insufficient_data:
        frappe.throw(_("Chưa chấm tiêu chí: {0}").format(", ".join(miss)))


def on_submit(doc):
    if _manual_missing(doc) and not doc.insufficient_data:
        frappe.throw(_("Chưa chấm tiêu chí: {0}").format(", ".join(_manual_missing(doc))))
    doc.db_set("status", "Đã duyệt")
    sup = frappe.db.get_value("SC Supplier", doc.supplier, ["rating_history_count", "sc_scorecard_on"], as_dict=True)
    newer = sup.sc_scorecard_on and getdate(sup.sc_scorecard_on) > getdate(doc.period_to)
    if newer:
        return
    vals = {"sc_scorecard_grade": doc.grade, "sc_last_scorecard": doc.name, "sc_scorecard_on": doc.period_to}
    if not doc.insufficient_data:
        vals["rating"] = round(flt(doc.total_score) / 20, 2)
        vals["rating_history_count"] = cint(sup.rating_history_count) + 1
        vals["sc_suspension_proposed"] = 1 if doc.grade == "D" else 0
    frappe.db.set_value("SC Supplier", doc.supplier, vals)
    if doc.grade == "D":  # AC02 / F12-E2
        _propose_suspension(doc)


def _propose_suspension(doc):
    from supplycore.utils.ven import _managers
    for u in _managers():
        frappe.get_doc({"doctype": "SC Alert", "alert_type": "supplier_suspend_proposed", "severity": "Warning", "alert_date": now(),
                        "reference_doctype": "SC Supplier", "reference_name": doc.supplier, "assigned_to": u,
                        "action_doctype": "SC Supplier Scorecard",
                        "title": _("Đề xuất tạm ngừng NCC {0}: đánh giá hạng D ({1} điểm)").format(
                            doc.supplier_name or doc.supplier, doc.total_score)[:140],
                        "message": _("Phiếu {0}, kỳ {1} – {2}. Trưởng phòng VT xem xét tạm ngừng NCC (F12).").format(
                            doc.name, frappe.format(doc.period_from, {"fieldtype": "Date"}), frappe.format(doc.period_to, {"fieldtype": "Date"}))
                        }).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Tạo phiếu cuối kỳ
# ---------------------------------------------------------------------------
@frappe.whitelist(methods=["POST"])
def generate(period_from, period_to):
    """(1) Phiếu nháp cho NCC có giao dịch trong kỳ, tính sẵn tiêu chí tự động."""
    if not frappe.has_permission("SC Supplier Scorecard", "create"):
        frappe.throw(_("Không có quyền"), frappe.PermissionError)
    sups = frappe.db.sql_list("""SELECT DISTINCT supplier FROM `tabSC Purchase Order` WHERE docstatus = 1 AND
        transaction_date <= %(t)s AND (transaction_date >= %(f)s OR schedule_date >= %(f)s)
        UNION SELECT DISTINCT supplier FROM `tabSC Purchase Receipt` WHERE docstatus = 1 AND posting_date BETWEEN %(f)s AND %(t)s""",
                              {"f": period_from, "t": period_to})
    made, skipped = [], []
    for s in sups:
        if not s or frappe.db.exists("SC Supplier Scorecard", {"supplier": s, "docstatus": ["<", 2], "period_from": period_from,
                                                               "period_to": period_to}):
            skipped.append(s)
            continue
        d = frappe.get_doc({"doctype": "SC Supplier Scorecard", "supplier": s, "period_from": period_from, "period_to": period_to,
                            "template": default_template()})
        d.insert(ignore_permissions=True)
        made.append(d.name)
    return {"created": made, "skipped": skipped}


def monthly_job(on=None):
    """Đầu kỳ mới (tháng 1, 7 khi chu kỳ 6 tháng; tháng 1 khi 12 tháng) → tạo phiếu cho kỳ vừa kết thúc."""
    d = getdate(on or nowdate())
    months = cint(frappe.db.get_single_value("SupplyCore Settings", "scorecard_period_months") or 6)
    if d.day != 1 or (months == 12 and d.month != 1) or (months == 6 and d.month not in (1, 7)):
        return None
    start = get_first_day(add_months(d, -months))
    return generate(start, add_days(d, -1))


@frappe.whitelist()
def supplier_grades():
    from supplycore.utils.guards import require as _guard, PROCUREMENT as _G
    _guard(_G, _("xếp hạng NCC"))  # UX-D11-03
    return {r.name: r for r in frappe.get_all("SC Supplier", filters={"sc_scorecard_grade": ["is", "set"]},
                                             fields=["name", "sc_scorecard_grade", "rating", "sc_last_scorecard"])}
