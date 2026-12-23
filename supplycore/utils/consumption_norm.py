"""F30 — Định mức tiêu hao vật tư theo dịch vụ.

SC Medical Service (danh mục dịch vụ theo mã HIS/BHYT) + SC Consumption Norm (định mức có phiên bản, duyệt F03:
Phòng VT → KT → Hội đồng). BR01: mỗi dịch vụ một phiên bản hiệu lực tại mỗi ngày (phiên bản mới tự đóng phiên bản trước).
BR02: dòng định mức theo nhóm hàng nhận bất kỳ vật tư nào trong nhóm.
Dùng cho: (1) F18 dự trù theo số ca dự kiến, (2) R-10 so tiêu hao thực (F31) với định mức, cảnh báo norm_exceeded gộp theo tháng,
(3) chi phí dịch vụ (F32).
"""

import statistics

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cint, flt, get_first_day, get_last_day, getdate, now, nowdate

CONSUMPTION_DT = "SC Consumption Record"  # F31


# ---------------------------------------------------------------------------
# Phiên bản
# ---------------------------------------------------------------------------
def norm_at(service, on=None):
    """BR01: phiên bản hiệu lực của dịch vụ tại ngày on."""
    on = on or nowdate()
    return frappe.db.get_value("SC Consumption Norm", {"service": service, "docstatus": 1, "effective_from": ["<=", on]},
                               "name", order_by="effective_from desc, version desc")


def _latest(service, exclude=None):
    return frappe.db.get_value("SC Consumption Norm", {"service": service, "docstatus": 1, "name": ["!=", exclude or ""]},
                               ["name", "effective_from", "version"], as_dict=True, order_by="effective_from desc, version desc")


def validate_norm(doc):
    seen = set()
    for r in doc.items:
        if bool(r.item) == bool(r.item_group):
            frappe.throw(_("Dòng {0}: chọn vật tư hoặc nhóm hàng (một trong hai)").format(r.idx))
        key = r.item or f"G:{r.item_group}"
        if key in seen:
            frappe.throw(_("Dòng {0}: trùng vật tư / nhóm hàng").format(r.idx))
        seen.add(key)
        if flt(r.qty_per_service) <= 0:
            frappe.throw(_("Dòng {0}: số lượng / ca phải lớn hơn 0").format(r.idx))
        if r.item and not r.uom:
            r.uom = frappe.db.get_value("SC Item", r.item, "uom")
    if flt(doc.tolerance_pct) < 0:
        frappe.throw(_("Dung sai không âm"))
    if doc.docstatus == 0:
        last = _latest(doc.service, doc.name)
        doc.previous_version = last.name if last else None
        doc.version = (cint(last.version) if last else 0) + 1
        if last and getdate(doc.effective_from) <= getdate(last.effective_from):
            frappe.throw(_("Phiên bản mới phải có hiệu lực sau {0} (phiên bản {1})").format(
                getdate(last.effective_from).strftime("%d/%m/%Y"), last.name), title=_("Trùng ngày hiệu lực"))
        if doc.get("approval_status") in (None, "", "Nháp"):
            doc.status = "Nháp"


def on_submit(doc):
    last = _latest(doc.service, doc.name)
    if last and getdate(doc.effective_from) <= getdate(last.effective_from):
        frappe.throw(_("Đã có phiên bản {0} hiệu lực từ {1}").format(last.name, last.effective_from), title=_("F30-BR01"))
    if last:
        frappe.db.set_value("SC Consumption Norm", last.name, "effective_to", add_days(doc.effective_from, -1), update_modified=False)
    doc.db_set("status", "Hiệu lực" if getdate(doc.effective_from) <= getdate(nowdate()) else "Chờ hiệu lực")
    refresh_status(doc.service)


def on_cancel(doc):
    later = frappe.db.get_value("SC Consumption Norm", {"service": doc.service, "docstatus": 1, "effective_from": [">", doc.effective_from]})
    if later:
        frappe.throw(_("Đã có phiên bản sau ({0}) — hủy phiên bản sau trước").format(later))
    if doc.previous_version:
        frappe.db.set_value("SC Consumption Norm", doc.previous_version, "effective_to", None, update_modified=False)
    doc.db_set("status", "Đã hủy")
    refresh_status(doc.service)


def refresh_status(service=None, on=None):
    """Đồng bộ trạng thái Chờ hiệu lực / Hiệu lực / Hết hiệu lực và định mức hiện hành của dịch vụ (job hằng ngày)."""
    on = getdate(on or nowdate())
    services = [service] if service else frappe.get_all("SC Consumption Norm", filters={"docstatus": 1}, pluck="service", distinct=True)
    for s in services:
        active = norm_at(s, on)
        for n in frappe.get_all("SC Consumption Norm", filters={"service": s, "docstatus": 1}, fields=["name", "effective_from", "status"]):
            st = "Hiệu lực" if n.name == active else ("Chờ hiệu lực" if getdate(n.effective_from) > on else "Hết hiệu lực")
            if st != n.status:
                frappe.db.set_value("SC Consumption Norm", n.name, "status", st, update_modified=False)
        frappe.db.set_value("SC Medical Service", s, "active_norm", active, update_modified=False)


def copy_from(doc, norm):
    """(1) Sao chép từ dịch vụ tương tự."""
    src = frappe.get_doc("SC Consumption Norm", norm)
    doc.copied_from = src.name
    doc.tolerance_pct = src.tolerance_pct
    doc.set("items", [{k: r.get(k) for k in ("item", "item_group", "qty_per_service", "uom", "is_optional", "note")} for r in src.items])


# ---------------------------------------------------------------------------
# Tiêu hao thực (F31)
# ---------------------------------------------------------------------------
def has_actuals():
    return frappe.db.table_exists(CONSUMPTION_DT)


def _actuals(f, t, service=None, department=None):
    """Bản ghi tiêu hao theo lượt khám (F31): encounter_id, service, department, item, item_group, qty."""
    if not has_actuals():
        return []
    cond, args = "", {"f": f, "t": t}
    if service:
        cond += " AND c.service = %(s)s"
        args["s"] = service
    if department:
        cond += " AND c.department = %(d)s"
        args["d"] = department
    return frappe.db.sql(f"""SELECT c.encounter_id, c.service, c.department, c.item, i.item_group, c.qty
        FROM `tab{CONSUMPTION_DT}` c JOIN `tabSC Item` i ON i.name = c.item
        WHERE c.docstatus = 1 AND c.status = 'Đã trừ kho' AND IFNULL(c.service, '') != ''
          AND DATE(c.consumed_on) BETWEEN %(f)s AND %(t)s{cond}""", args, as_dict=True)


def _group_items(group):
    rows = frappe.db.sql("""SELECT name, lft, rgt FROM `tabSC Item Group` WHERE name = %s""", group, as_dict=True) \
        if frappe.db.has_column("SC Item Group", "lft") else []
    groups = {group}
    if rows and rows[0].lft is not None:
        groups |= set(frappe.db.sql_list("SELECT name FROM `tabSC Item Group` WHERE lft >= %s AND rgt <= %s", (rows[0].lft, rows[0].rgt)))
    return groups


def _matches(row, line, group_cache):
    if line.item:
        return row.item == line.item
    g = group_cache.setdefault(line.item_group, _group_items(line.item_group))
    return row.item_group in g


def suggest_from_actual(doc, months=6):
    """(2) Gợi ý: trung vị số lượng / ca của 6 tháng gần nhất."""
    t = nowdate()
    rows = _actuals(add_months(t, -months), t, service=doc.service)
    if not rows:
        frappe.msgprint(_("Chưa có dữ liệu tiêu hao theo lượt khám (F31) cho dịch vụ này"), indicator="orange")
        return 0
    encounters = sorted({r.encounter_id for r in rows})
    per = {}
    for r in rows:
        per.setdefault(r.item, {}).setdefault(r.encounter_id, 0)
        per[r.item][r.encounter_id] += flt(r.qty)
    med = {it: statistics.median([d.get(e, 0) for e in encounters]) for it, d in per.items()}
    have = {r.item: r for r in doc.items if r.item}
    n = 0
    for it, m in med.items():
        if it in have:
            have[it].suggested_qty = m
        elif m > 0:
            doc.append("items", {"item": it, "qty_per_service": m, "suggested_qty": m, "uom": frappe.db.get_value("SC Item", it, "uom"),
                                 "note": _("Gợi ý từ {0} ca thực tế").format(len(encounters))})
        n += 1
    return n


# ---------------------------------------------------------------------------
# F18: dự trù theo số ca dự kiến (AC02)
# ---------------------------------------------------------------------------
def forecast_norm_map(forecast):
    """{item: norm_qty} = Σ số ca × định mức. Dòng theo nhóm hàng gán cho vật tư cùng nhóm dùng nhiều nhất kỳ trước."""
    out = {}
    group_cache = {}
    on = getdate(nowdate())
    for c in forecast.get("service_cases") or []:
        norm = norm_at(c.service, on)
        if not norm or cint(c.expected_cases) <= 0:
            continue
        for line in frappe.get_doc("SC Consumption Norm", norm).items:
            qty = cint(c.expected_cases) * flt(line.qty_per_service)
            if line.item:
                out[line.item] = out.get(line.item, 0) + qty
                continue
            groups = group_cache.setdefault(line.item_group, _group_items(line.item_group))
            cands = [r for r in forecast.items if r.item and frappe.db.get_value("SC Item", r.item, "item_group") in groups]
            if cands:
                best = max(cands, key=lambda r: flt(r.used_last_period))
                out[best.item] = out.get(best.item, 0) + qty
    return out


# ---------------------------------------------------------------------------
# R-10 So sánh tiêu hao thực với định mức
# ---------------------------------------------------------------------------
@frappe.whitelist()
def r10(month=None, department=None):
    """month = 'YYYY-MM'. Dòng: khoa, dịch vụ, vật tư/nhóm, số ca, tiêu hao/ca, định mức, % chênh, vượt dung sai."""
    if not frappe.has_permission("SC Consumption Norm", "read"):
        frappe.throw(_("Không có quyền"), frappe.PermissionError)
    first = get_first_day(f"{month}-01" if month else nowdate())
    last = get_last_day(first)
    rows = _actuals(first, last, department=department)
    by_service = {}
    for r in rows:
        by_service.setdefault(r.service, []).append(r)
    out, group_cache = [], {}
    for svc, recs in by_service.items():
        # E2: định mức theo phiên bản hiệu lực tại thời điểm (giữa tháng nếu nhiều phiên bản)
        norm = norm_at(svc, last)
        cases = len({r.encounter_id for r in recs})
        dept = recs[0].department
        if not norm:
            out.append(frappe._dict(department=dept, service=svc, service_name=frappe.db.get_value("SC Medical Service", svc, "service_name"),
                                    norm=None, line=_("(chưa có định mức)"), cases=cases, actual=sum(flt(r.qty) for r in recs),
                                    expected=0, per_case=0, norm_per_case=0, diff_pct=None, exceeded=0))
            continue
        nd = frappe.get_doc("SC Consumption Norm", norm)
        used = set()
        for line in nd.items:
            act = 0.0
            for i, r in enumerate(recs):
                if i not in used and _matches(r, line, group_cache):
                    act += flt(r.qty)
                    used.add(i)
            act = round(act, 3)
            exp = round(cases * flt(line.qty_per_service), 3)
            diff = round(100 * (act - exp) / exp, 1) if exp else None
            out.append(frappe._dict(department=dept, service=svc, service_name=nd.service_name, norm=norm, version=nd.version,
                                    line=line.item or _("Nhóm {0}").format(line.item_group), item=line.item, item_group=line.item_group,
                                    cases=cases, actual=act, expected=exp, per_case=round(act / cases, 3) if cases else 0,
                                    norm_per_case=flt(line.qty_per_service), diff_pct=diff, tolerance=flt(nd.tolerance_pct),
                                    exceeded=1 if diff is not None and diff > flt(nd.tolerance_pct) and not line.is_optional else 0))
        extra = {}
        for i, r in enumerate(recs):
            if i not in used:
                extra[r.item] = extra.get(r.item, 0) + flt(r.qty)
        for it, q in extra.items():
            out.append(frappe._dict(department=dept, service=svc, service_name=nd.service_name, norm=norm, version=nd.version,
                                    line=_("{0} (ngoài định mức)").format(it), item=it, cases=cases, actual=q, expected=0,
                                    per_case=round(q / cases, 3) if cases else 0, norm_per_case=0, diff_pct=None, exceeded=0,
                                    outside=1))
    out.sort(key=lambda r: (r.department or "", r.service or "", -(r.diff_pct or -999)))
    return {"month": str(first)[:7], "available": has_actuals(), "rows": out}


def monthly_norm_check(on=None):
    """E1: đầu tháng — tiêu hao tháng trước vượt định mức + dung sai → 1 alert / khoa / tháng cho Trưởng khoa."""
    d = getdate(on or nowdate())
    if d.day != 1:
        return 0
    month = str(add_months(d, -1))[:7]
    label = f"{month[5:7]}/{month[:4]}"  # UX-V14-09: tháng hiển thị MM/YYYY
    rows = [r for r in r10(month)["rows"] if r.exceeded]
    by_dept = {}
    for r in rows:
        by_dept.setdefault(r.department, []).append(r)
    n = 0
    for dept, rs in by_dept.items():
        if frappe.db.exists("SC Alert", {"alert_type": "norm_exceeded", "reference_doctype": "SC Department", "reference_name": dept,
                                         "title": ["like", f"%{label}%"]}):
            continue
        head = frappe.db.get_value("SC Department", dept, "head_user") or "Administrator"
        lines = "; ".join(f"{r.service_name}: {r.line} +{str(r.diff_pct).replace('.', ',')}%" for r in rs[:10])
        frappe.get_doc({"doctype": "SC Alert", "alert_type": "norm_exceeded", "severity": "Warning", "alert_date": now(),
                        "reference_doctype": "SC Department", "reference_name": dept, "assigned_to": head,
                        "title": _("Khoa {0}: {1} dòng tiêu hao vượt định mức tháng {2}").format(dept, len(rs), label)[:140],
                        "message": lines}).insert(ignore_permissions=True)
        n += 1
    return n
