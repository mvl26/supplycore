"""F38 — Phân tích ABC, ABC-VEN và báo cáo quản trị danh mục.

Giá trị sử dụng trong kỳ theo cơ sở: xuất cho khoa (chi phí khoa F32), tiêu hao HIS (F31), mua (phiếu nhận). Giá trị lấy theo
giá vốn thực từng giao dịch (E3). Sắp giảm dần, % lũy kế: A khi ≤ ngưỡng A, B khi ≤ ngưỡng B, còn lại C. Ghép VEN (F10) thành
ma trận 3 × 3 + cột Chưa phân loại (E1). Mã không phát sinh liệt kê riêng (E2). BR01 A < B < 100. BR02 chốt rồi không tính lại.
Báo cáo R-13 bảng ABC + đường Pareto, R-14 ma trận, R-15 so sánh hai kỳ; thẻ dashboard.
"""

import json

import frappe
from frappe import _
from frappe.utils import add_days, add_months, flt, getdate, now, nowdate

BASIS_ISSUE, BASIS_HIS, BASIS_PURCHASE = "Giá trị xuất cho khoa", "Giá trị tiêu hao HIS", "Giá trị mua"
VEN_ORDER = ["V", "E", "N", "Chưa phân loại"]
UNUSED = "Không phát sinh"


def _warehouses(doc):
    return [r.warehouse for r in doc.get("warehouses") or [] if r.warehouse]


def usage(basis, f, t, warehouses=None):
    """{item: (qty, value)} trong kỳ theo cơ sở."""
    whs = tuple(warehouses or ())
    out = {}
    if basis == BASIS_ISSUE:
        from supplycore.utils.dept_cost import cost_rows
        for r in cost_rows(f, t, None, group_by=("item", "warehouse")):
            if whs and r.warehouse not in whs:
                continue
            q, v = out.get(r.item, (0.0, 0.0))
            out[r.item] = (q + flt(r.get("qty")), v + flt(r.value))
    elif basis == BASIS_HIS:
        cond = " AND sle.warehouse IN %(w)s" if whs else ""
        for r in frappe.db.sql(f"""SELECT sle.item, -SUM(sle.qty_change) qty, -SUM(sle.stock_value_difference) value
                FROM `tabSC Stock Ledger Entry` sle WHERE sle.voucher_type = 'SC Consumption Record' AND sle.is_cancelled = 0
                AND sle.posting_date BETWEEN %(f)s AND %(t)s{cond} GROUP BY sle.item""", {"f": f, "t": t, "w": whs}, as_dict=True):
            out[r.item] = (flt(r.qty), flt(r.value))
    else:
        cond = " AND IFNULL(pri.warehouse, pr.to_warehouse) IN %(w)s" if whs else ""
        for r in frappe.db.sql(f"""SELECT pri.item, SUM(IF(pr.is_return, -1, 1) * IFNULL(NULLIF(pri.stock_qty, 0), pri.qty)) qty,
                SUM(IF(pr.is_return, -1, 1) * pri.amount) value
                FROM `tabSC Purchase Receipt Item` pri JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
                WHERE pr.docstatus = 1 AND pr.posting_date BETWEEN %(f)s AND %(t)s{cond} GROUP BY pri.item""",
                               {"f": f, "t": t, "w": whs}, as_dict=True):
            out[r.item] = (flt(r.qty), flt(r.value))
    return {k: v for k, v in out.items() if v[1] > 1e-9}


def classify(values, threshold_a, threshold_b):
    """values: [(item, value)] → [(rank, item, value, pct, cum_pct, cls)] (AC01: tính như bảng tính tay)."""
    rows = sorted(values, key=lambda x: (-flt(x[1]), x[0]))
    total = sum(flt(v) for _i, v in rows)
    out, cum = [], 0.0
    for i, (item, v) in enumerate(rows, 1):
        pct = flt(v) / total * 100 if total else 0
        cum += pct
        c = round(cum, 6)
        cls = "A" if c <= flt(threshold_a) + 1e-9 else ("B" if c <= flt(threshold_b) + 1e-9 else "C")
        out.append((i, item, flt(v), round(pct, 3), round(c, 3), cls))
    return out, total


def validate_analysis(doc):
    s = frappe.get_cached_doc("SupplyCore Settings")
    doc.threshold_a = flt(doc.threshold_a) or flt(s.get("abc_threshold_a")) or 80
    doc.threshold_b = flt(doc.threshold_b) or flt(s.get("abc_threshold_b")) or 95
    if not (0 < flt(doc.threshold_a) < flt(doc.threshold_b) < 100):  # BR01
        frappe.throw(_("Ngưỡng phải thỏa 0 < A < B < 100%"), title=_("F38-BR01"))
    if not doc.to_date:
        doc.to_date = nowdate()
    if not doc.from_date:
        doc.from_date = add_days(add_months(doc.to_date, -12), 1)
    if getdate(doc.from_date) > getdate(doc.to_date):
        frappe.throw(_("Từ ngày phải trước đến ngày"))
    if doc.docstatus == 0 and (doc.is_new() or not doc.lines or doc.flags.recompute):
        compute(doc)


def compute(doc):
    """Tính lại (chỉ khi nháp — BR02)."""
    if doc.docstatus != 0:
        frappe.throw(_("Phân tích đã chốt không tính lại — tạo phân tích mới"), title=_("F38-BR02"))
    use = usage(doc.basis, getdate(doc.from_date), getdate(doc.to_date), _warehouses(doc))
    rows, total = classify([(k, v[1]) for k, v in use.items()], doc.threshold_a, doc.threshold_b)
    info = {r.name: r for r in frappe.get_all("SC Item", filters={"name": ["in", list(use) or [""]]},
                                              fields=["name", "item_name", "sc_ven_class"])}
    doc.set("lines", [])
    for rank, item, v, pct, cum, cls in rows:
        ven = (info.get(item) or {}).get("sc_ven_class")
        ven = ven if ven in ("V", "E", "N") else "Chưa phân loại"
        doc.append("lines", {"rank": rank, "item": item, "item_name": (info.get(item) or {}).get("item_name"), "qty": use[item][0],
                             "value": v, "pct": pct, "cum_pct": cum, "abc_class": cls, "ven_class": ven,
                             "matrix_cell": cls + (ven if ven != "Chưa phân loại" else "?")})
    # E2: mã đang dùng nhưng không phát sinh trong kỳ
    stock = dict(frappe.db.sql("""SELECT item, SUM(qty_change) FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0 GROUP BY item"""))
    doc.set("unused_items", [])
    for it in frappe.get_all("SC Item", filters={"disabled": 0, "is_stock_item": 1, "name": ["not in", list(use) or [""]]},
                             fields=["name", "item_name", "sc_ven_class"], order_by="item_name"):
        doc.append("unused_items", {"item": it.name, "item_name": it.item_name, "ven_class": it.sc_ven_class or "Chưa phân loại",
                                    "stock_qty": flt(stock.get(it.name))})
    m = matrix_of(doc.lines, total)
    doc.matrix_json = json.dumps(m, ensure_ascii=False)
    doc.item_count, doc.total_value = len(rows), total
    doc.count_a = sum(1 for r in rows if r[5] == "A")
    doc.count_b = sum(1 for r in rows if r[5] == "B")
    doc.count_c = sum(1 for r in rows if r[5] == "C")
    doc.unused_count = len(doc.unused_items)
    unc = sum(flt(l.value) for l in doc.lines if l.ven_class == "Chưa phân loại")
    doc.unclassified_ven_pct = round(unc / total * 100, 2) if total else 0
    doc.computed_on = now()


def matrix_of(lines, total):
    cells = {}
    for c in "ABC":
        for v in VEN_ORDER:
            cells[f"{c}|{v}"] = {"abc": c, "ven": v, "count": 0, "value": 0.0, "pct": 0.0}
    for l in lines:
        k = f"{l.abc_class}|{l.ven_class}"
        cells[k]["count"] += 1
        cells[k]["value"] += flt(l.value)
    for k in cells:
        cells[k]["pct"] = round(cells[k]["value"] / total * 100, 2) if total else 0
        cells[k]["value"] = round(cells[k]["value"])
    return {"total": round(total), "cells": list(cells.values())}


def on_submit(doc):
    """(4) Chốt → cập nhật sc_abc_class cho mọi mã phát sinh và mã không phát sinh."""
    for l in doc.lines:
        frappe.db.set_value("SC Item", l.item, {"sc_abc_class": l.abc_class, "sc_abc_analysis": doc.name}, update_modified=False)
    for u in doc.unused_items:
        frappe.db.set_value("SC Item", u.item, {"sc_abc_class": UNUSED, "sc_abc_analysis": doc.name}, update_modified=False)
    doc.db_set("status", "Đã chốt")
    if doc.unclassified_ven_pct:
        frappe.msgprint(_("{0}% giá trị thuộc vật tư chưa phân loại VEN — đề nghị Hội đồng rà soát VEN (F10)").format(doc.unclassified_ven_pct),
                        indicator="orange", alert=True)


def on_cancel(doc):
    """Hủy chốt → trả về phân tích đã chốt trước đó (nếu có) cho các mã do phân tích này cập nhật."""
    prev = frappe.get_all("SC ABC Analysis", filters={"docstatus": 1, "name": ["!=", doc.name]}, pluck="name", order_by="to_date desc, creation desc",
                          limit=1)
    items = [l.item for l in doc.lines] + [u.item for u in doc.unused_items]
    cur = {i for i in items if frappe.db.get_value("SC Item", i, "sc_abc_analysis") == doc.name}
    back = {}
    if prev:
        p = prev[0]
        back = dict(frappe.get_all("SC ABC Analysis Line", filters={"parent": p}, fields=["item", "abc_class"], as_list=True))
        back.update({u: UNUSED for u in frappe.get_all("SC ABC Unused Item", filters={"parent": p}, pluck="item")})
    for i in cur:
        frappe.db.set_value("SC Item", i, {"sc_abc_class": back.get(i), "sc_abc_analysis": prev[0] if prev and i in back else None},
                            update_modified=False)
    doc.db_set("status", "Đã hủy")


# ---------------------------------------------------------------------------
# Báo cáo
# ---------------------------------------------------------------------------
def _doc(name):
    d = frappe.get_doc("SC ABC Analysis", name)
    d.check_permission("read")
    return d


@frappe.whitelist()
def r13(name):
    """R-13 Bảng ABC + điểm đường Pareto (% số mã → % giá trị lũy kế)."""
    d = _doc(name)
    n = len(d.lines) or 1
    curve = [{"x": round(l.rank / n * 100, 3), "y": flt(l.cum_pct), "item": l.item_name or l.item, "abc": l.abc_class} for l in d.lines]
    return {"name": d.name, "basis": d.basis, "from_date": str(d.from_date), "to_date": str(d.to_date), "status": d.status,
            "threshold_a": flt(d.threshold_a), "threshold_b": flt(d.threshold_b), "total_value": flt(d.total_value),
            "counts": {"A": d.count_a, "B": d.count_b, "C": d.count_c, UNUSED: d.unused_count},
            "unclassified_ven_pct": flt(d.unclassified_ven_pct),
            "lines": [l.as_dict() for l in d.lines], "unused": [u.as_dict() for u in d.unused_items], "curve": curve}


@frappe.whitelist()
def r14(name, abc=None, ven=None):
    """R-14 Ma trận ABC-VEN; abc+ven → danh sách vật tư của ô (AC02)."""
    d = _doc(name)
    m = json.loads(d.matrix_json or "{}") or matrix_of(d.lines, flt(d.total_value))
    out = {"name": d.name, "matrix": m, "unclassified_ven_pct": flt(d.unclassified_ven_pct)}
    if abc and ven:
        out["items"] = [l.as_dict() for l in d.lines if l.abc_class == abc and l.ven_class == ven]
    return out


@frappe.whitelist()
def r15(name_a, name_b):
    """R-15 So sánh hai kỳ: vật tư đổi nhóm ABC (hoặc mới phát sinh / thôi phát sinh)."""
    a, b = _doc(name_a), _doc(name_b)
    ca = {l.item: l for l in a.lines}
    cb = {l.item: l for l in b.lines}
    ua = {u.item for u in a.unused_items}
    ub = {u.item for u in b.unused_items}
    names = {}
    rows = []
    for item in sorted(set(ca) | set(cb)):
        old = ca[item].abc_class if item in ca else (UNUSED if item in ua else "—")
        new = cb[item].abc_class if item in cb else (UNUSED if item in ub else "—")
        if old == new:
            continue
        names[item] = (cb.get(item) or ca.get(item)).item_name
        rows.append({"item": item, "item_name": names[item], "old": old, "new": new,
                     "old_value": flt(ca[item].value) if item in ca else 0, "new_value": flt(cb[item].value) if item in cb else 0,
                     "ven_class": (cb.get(item) or ca.get(item)).ven_class})
    moves = {}
    for r in rows:
        k = f"{r['old']} → {r['new']}"
        moves[k] = moves.get(k, 0) + 1
    return {"a": {"name": a.name, "from_date": str(a.from_date), "to_date": str(a.to_date)},
            "b": {"name": b.name, "from_date": str(b.from_date), "to_date": str(b.to_date)}, "rows": rows, "moves": moves}


@frappe.whitelist()
def dashboard_card():
    """Thẻ dashboard cho GĐ: phân tích đã chốt gần nhất."""
    from supplycore.api.kpi import allowed_widgets
    allowed = allowed_widgets()
    if allowed is not None and "monthly_cost" not in allowed:  # UX-V32-02: vai không xem chi phí (vd Khoa) → không có thẻ
        return None
    last = frappe.get_all("SC ABC Analysis", filters={"docstatus": 1}, fields=["name", "from_date", "to_date", "basis", "total_value",
                                                                                "count_a", "count_b", "count_c", "unused_count",
                                                                                "unclassified_ven_pct", "matrix_json"],
                          order_by="to_date desc, creation desc", limit=1)
    if not last:
        return None
    r = last[0]
    m = json.loads(r.matrix_json or "{}")
    cell = {f"{c['abc']}{c['ven'][0] if c['ven'] != 'Chưa phân loại' else '?'}": c for c in m.get("cells", [])}
    a_value = sum(c["value"] for c in m.get("cells", []) if c["abc"] == "A")
    return {"name": r.name, "from_date": str(r.from_date), "to_date": str(r.to_date), "basis": r.basis, "total_value": flt(r.total_value),
            "count_a": r.count_a, "a_pct": round(a_value / flt(r.total_value) * 100, 1) if r.total_value else 0,
            "an": cell.get("AN", {}), "unused_count": r.unused_count, "unclassified_ven_pct": flt(r.unclassified_ven_pct)}


@frappe.whitelist()
def create(from_date=None, to_date=None, basis=BASIS_ISSUE, warehouses=None):
    """(1) Tạo phân tích nháp (mặc định 12 tháng gần nhất)."""
    whs = frappe.parse_json(warehouses) if isinstance(warehouses, str) else (warehouses or [])
    d = frappe.get_doc({"doctype": "SC ABC Analysis", "from_date": from_date, "to_date": to_date, "basis": basis,
                        "warehouses": [{"warehouse": w} for w in whs]})
    d.insert()
    return {"name": d.name, "item_count": d.item_count}
