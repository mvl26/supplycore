"""F32 — Chi phí vật tư theo khoa (R-05, R-06, R-07), ngân sách khoa, alert dept_budget.

Nguồn chi phí (BR01 giá vốn = stock_value_difference của sổ kho):
- Kho khoa thường và tủ trực ghi chi phí "Khi bù cơ số": giá trị hàng vào kho khoa từ ngoài (chuyển kho, nhận thẳng)
  trừ hàng trả về (BR02, trừ vào tháng trả).
- Tủ trực ghi chi phí "Theo tiêu hao HIS": giá trị xuất dùng (cấp cho người bệnh, xuất dùng) — hàng còn trong tủ chưa
  tính (AC01).
Ngân sách tháng dùng trường sẵn có SC Department.monthly_dispensing_quota.
"""

import frappe
from frappe import _
from frappe.utils import add_months, flt, get_first_day, get_last_day, getdate, now, nowdate

CONSUMPTION_MODE = "Theo tiêu hao HIS"
ALERT = "dept_budget"


def _norm_month(m):
    """HDND-C-10: nhận cả "mm/yyyy" (12/2026, 1/2027) lẫn "yyyy-mm" → "yyyy-mm"."""
    import re
    v = str(m or "").strip()
    hit = re.fullmatch(r"(0?[1-9]|1[0-2])[/.-](\d{4})", v)
    return f"{hit.group(2)}-{int(hit.group(1)):02d}" if hit else v


def _months(from_month, to_month):
    import re
    from_month, to_month = _norm_month(from_month), (_norm_month(to_month) if to_month else to_month)  # HDND-C-10
    for m in (from_month, to_month or from_month):  # UX-V31-D20-05: tháng sai định dạng → báo lỗi, không trả 0
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", str(m or "").strip()):
            frappe.throw(_("Tháng không hợp lệ: \"{0}\" — chọn tháng dạng mm/yyyy (vd 12/2026)").format(str(m or "")[:20]),
                         title=_("Tháng không hợp lệ"))
    f = getdate(f"{str(from_month).strip()}-01")
    t = get_last_day(getdate(f"{str(to_month or from_month).strip()}-01"))
    if f > t:
        frappe.throw(_("Tháng bắt đầu sau tháng kết thúc"), title=_("Kỳ báo cáo không hợp lệ"))
    return f, t


_DEPT_ROLES = {"Department Requester", "SupplyCore Ward Staff"}


def _require_access(soft=False):
    """UX-V31-D20-04: R-05/06/07 chỉ cho Kế toán / KTT / Quản lý / Giám đốc / Kiểm soát (toàn viện) và Trưởng khoa / khoa
    phòng đã được gán khoa (chỉ khoa mình). Thủ kho, mua hàng, BHYT… → 403. Trả danh sách khoa được xem (None = toàn viện)."""
    from supplycore.utils.guards import FINANCE
    from supplycore.utils.scope import allowed_departments
    if frappe.session.user == "Administrator":
        return allowed_departments()
    roles = set(frappe.get_roles())
    if roles & FINANCE:
        return allowed_departments()
    if roles & _DEPT_ROLES:
        allowed = allowed_departments()
        if allowed:  # khoa phòng chỉ xem khi đã gán khoa cụ thể (không mặc định toàn viện)
            return allowed
    if soft:
        return False
    frappe.throw(_("Báo cáo chi phí vật tư theo khoa không nằm trong phạm vi quyền của anh/chị"), frappe.PermissionError)


def _dept_filter(department=None):
    """F02/AC02: Trưởng khoa chỉ thấy khoa mình."""
    allowed = _require_access()  # UX-V31-D20-04
    if department:
        if allowed is not None and department not in allowed:
            frappe.throw(_("Không có quyền xem khoa {0}").format(department), frappe.PermissionError)
        return [department]
    return allowed  # None = toàn viện


def cost_rows(f, t, departments=None, item_group=None, group_by=("department", "month", "item_group")):
    """Chi phí theo khoa: hàng (department, month, item_group, item, value). departments=None → mọi khoa.
    HDND-C-06: cộng thêm phiếu xuất cấp phát trực tiếp cho khoa (yêu cầu cấp phát) từ kho không thuộc khoa nào."""
    rows = _ledger_cost_rows(f, t, departments, item_group, group_by)
    if "department" not in group_by:
        return rows
    direct = _direct_issue_rows(f, t, departments, item_group, group_by)
    if not direct:
        return rows
    merged = {}
    for r in list(rows) + list(direct):
        k = tuple(r.get(x) for x in group_by)
        if k in merged:
            merged[k].value = flt(merged[k].value) + flt(r.value)
            merged[k].qty = flt(merged[k].qty) + flt(r.qty)
        else:
            merged[k] = frappe._dict(r)
    return [merged[k] for k in sorted(merged, key=lambda k: tuple(str(x or "") for x in k))]


def _direct_issue_rows(f, t, departments=None, item_group=None, group_by=("department",)):
    """HDND-C-06 / CP-15: phiếu xuất (Material Issue) theo yêu cầu cấp phát — purpose "Dispensing Request <số>" — tính cho
    khoa trên yêu cầu. Chỉ phiếu xuất từ kho KHÔNG gắn khoa (kho chính / kho cấp): xuất từ kho khoa đã tính lúc hàng vào
    kho khoa (bù cơ số) hoặc theo tiêu hao (tủ trực) nên không đếm trùng."""
    params = {"f": f, "t": t}
    cond = ""
    if departments is not None:
        if not departments:
            return []
        cond += " AND dr.department IN %(ds)s"
        params["ds"] = tuple(departments)
    if item_group:
        cond += " AND i.item_group = %(g)s"
        params["g"] = item_group
    cols = {"department": "dr.department", "month": "DATE_FORMAT(sle.posting_date, '%%Y-%%m')", "item_group": "i.item_group",
            "item": "sle.item", "warehouse": "w.name"}
    sel = ", ".join(f"{cols[k]} AS {k}" for k in group_by)
    grp = ", ".join(cols[k] for k in group_by)
    return frappe.db.sql(f"""SELECT {sel}, {"MAX(i.item_name) AS item_name, MAX(i.uom) AS uom," if "item" in group_by else ""}
            -SUM(sle.stock_value_difference) AS value, -SUM(sle.qty_change) AS qty
        FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Stock Entry` se ON sle.voucher_type = 'SC Stock Entry' AND se.name = sle.voucher_no
        JOIN `tabSC Dispensing Request` dr ON dr.name = TRIM(SUBSTRING(se.purpose, 20))
        JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        JOIN `tabSC Item` i ON i.name = sle.item
        WHERE sle.is_cancelled = 0 AND sle.posting_date BETWEEN %(f)s AND %(t)s
          AND se.entry_type = 'Material Issue' AND se.purpose LIKE 'Dispensing Request %%'
          AND IFNULL(w.department, '') = '' AND IFNULL(dr.department, '') != ''{cond}
        GROUP BY {grp} HAVING ABS(value) > 0.005 OR ABS(qty) > 0.0001
        ORDER BY {grp}""", params, as_dict=True)


def _ledger_cost_rows(f, t, departments=None, item_group=None, group_by=("department", "month", "item_group")):
    """Chi phí theo sổ kho của kho gắn khoa (kho khoa, tủ trực)."""
    default_mode = frappe.db.get_single_value("SupplyCore Settings", "ward_cabinet_deduct_mode") or "Khi bù cơ số"
    params = {"f": f, "t": t, "cm": CONSUMPTION_MODE, "dm": default_mode, "g": item_group}
    cond = ""
    if departments is not None:
        if not departments:
            return []
        cond += " AND w.department IN %(ds)s"
        params["ds"] = tuple(departments)
    if item_group:
        cond += " AND i.item_group = %(g)s"
    cols = {"department": "w.department", "month": "DATE_FORMAT(sle.posting_date, '%%Y-%%m')", "item_group": "i.item_group",
            "item": "sle.item", "warehouse": "w.name"}
    sel = ", ".join(f"{cols[k]} AS {k}" for k in group_by)
    grp = ", ".join(cols[k] for k in group_by)
    return frappe.db.sql(f"""SELECT {sel}, {"MAX(i.item_name) AS item_name, MAX(i.uom) AS uom," if "item" in group_by else ""}
            SUM(CASE WHEN (w.sc_is_ward_cabinet = 1 AND IFNULL(NULLIF(w.sc_cabinet_deduct_mode, ''), %(dm)s) = %(cm)s)
                     THEN (CASE WHEN sle.qty_change < 0 AND (sle.voucher_type = 'SC Patient Dispensing'
                                     OR (sle.voucher_type = 'SC Stock Entry' AND se.entry_type = 'Material Issue'))
                                THEN -sle.stock_value_difference ELSE 0 END)
                     ELSE (CASE WHEN sle.voucher_type = 'SC Purchase Receipt'
                                     OR (sle.voucher_type = 'SC Stock Entry' AND se.entry_type IN ('Material Transfer', 'Material Receipt')
                                         AND IFNULL(sw.department, '') != w.department)
                                THEN sle.stock_value_difference ELSE 0 END) END) AS value,
            SUM(CASE WHEN (w.sc_is_ward_cabinet = 1 AND IFNULL(NULLIF(w.sc_cabinet_deduct_mode, ''), %(dm)s) = %(cm)s)
                     THEN (CASE WHEN sle.qty_change < 0 AND (sle.voucher_type = 'SC Patient Dispensing'
                                     OR (sle.voucher_type = 'SC Stock Entry' AND se.entry_type = 'Material Issue'))
                                THEN -sle.qty_change ELSE 0 END)
                     ELSE (CASE WHEN sle.voucher_type = 'SC Purchase Receipt'
                                     OR (sle.voucher_type = 'SC Stock Entry' AND se.entry_type IN ('Material Transfer', 'Material Receipt')
                                         AND IFNULL(sw.department, '') != w.department)
                                THEN sle.qty_change ELSE 0 END) END) AS qty
        FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        JOIN `tabSC Item` i ON i.name = sle.item
        LEFT JOIN `tabSC Stock Entry` se ON sle.voucher_type = 'SC Stock Entry' AND se.name = sle.voucher_no
        LEFT JOIN `tabSC Warehouse` sw ON sw.name = (CASE WHEN sle.qty_change > 0 THEN se.from_warehouse ELSE se.to_warehouse END)
        WHERE sle.is_cancelled = 0 AND sle.posting_date BETWEEN %(f)s AND %(t)s AND IFNULL(w.department, '') != ''{cond}
        GROUP BY {grp} HAVING ABS(value) > 0.005 OR ABS(qty) > 0.0001
        ORDER BY {grp}""", params, as_dict=True)


def _budgets(depts=None):
    filters = {} if depts is None else {"name": ["in", depts or [""]]}
    return {d.name: d for d in frappe.get_all("SC Department", filters=filters,
                                             fields=["name", "head_user", "monthly_dispensing_quota as budget", "sc_budget_basis",
                                                     "sc_budget_revenue_pct", "sc_cost_center_code"])}


@frappe.whitelist()
def r05(from_month, to_month=None, department=None, item_group=None):
    """R-05: khoa × tháng × nhóm: giá trị, % ngân sách, % cùng kỳ năm trước."""
    f, t = _months(from_month, to_month)
    depts = _dept_filter(department)
    cur = cost_rows(f, t, depts, item_group)
    prev = cost_rows(add_months(f, -12), add_months(t, -12), depts, item_group, group_by=("department", "month"))
    prev_map = {(r.department, r.month): flt(r.value) for r in prev}
    budgets = _budgets(depts)
    agg = {}
    for r in cur:
        k = (r.department, r.month)
        a = agg.setdefault(k, {"department": r.department, "month": r.month, "value": 0.0, "groups": []})
        a["value"] += flt(r.value)
        a["groups"].append({"item_group": r.item_group, "value": flt(r.value)})
    out = []
    for (d, m), a in sorted(agg.items()):
        b = budgets.get(d) or frappe._dict()
        budget = flt(b.budget) if (b.sc_budget_basis or "Cố định") == "Cố định" else None
        ly_month = f"{int(m[:4]) - 1}{m[4:]}"
        ly = prev_map.get((d, ly_month))
        out.append(dict(a, budget=budget, pct_budget=round(a["value"] / budget * 100, 1) if budget else None,
                        last_year=ly, pct_yoy=round((a["value"] - ly) / ly * 100, 1) if ly else None,
                        cost_center=b.sc_cost_center_code))
    return {"rows": out, "total": sum(r["value"] for r in out), "departments": depts}


@frappe.whitelist()
def r06(department, from_month, to_month=None, limit=20):
    """R-06: top vật tư chi phí cao của khoa."""
    f, t = _months(from_month, to_month)
    depts = _dept_filter(department)
    rows = cost_rows(f, t, depts, group_by=("department", "item"))
    rows.sort(key=lambda r: -flt(r.value))
    total = sum(flt(r.value) for r in rows) or 1
    return [dict(r, share=round(flt(r.value) / total * 100, 1)) for r in rows[:int(limit or 20)]]


@frappe.whitelist()
def r07(from_month, to_month=None, department=None):
    """R-07: chi phí so doanh thu BHYT — cần dữ liệu tiêu hao HIS (F31)."""
    f, t = _months(from_month, to_month)
    depts = _dept_filter(department)
    if not frappe.db.table_exists("SC Consumption Record") or not frappe.db.exists("SC Consumption Record", {"docstatus": 1}):
        return {"available": False, "message": _("Chưa có dữ liệu tiêu hao từ HIS (F31) — R-07 hiển thị khi tích hợp HIS bật.")}
    cost = {r.department: flt(r.value) for r in cost_rows(f, t, depts, group_by=("department",))}
    try:
        rev = {r[0]: flt(r[1]) for r in frappe.db.sql("""SELECT department, SUM(bhyt_amount) FROM `tabSC Consumption Record`
            WHERE docstatus = 1 AND status = 'Đã trừ kho' AND DATE(consumed_on) BETWEEN %s AND %s GROUP BY department""", (f, t))}
    except Exception:
        return {"available": False, "message": _("Dữ liệu HIS chưa có giá trị BHYT thanh toán")}
    # UX-R6-R6-G4-01: bản ghi HIS / chi phí không có khoa (department NULL) → gộp vào "(Chưa xác định khoa)", không lỗi sort với None
    unknown = _("(Chưa xác định khoa)")
    for m in (cost, rev):
        if None in m or "" in m:
            m[unknown] = flt(m.get(unknown)) + flt(m.pop(None, 0)) + flt(m.pop("", 0))
    keys = sorted((set(cost) | set(rev)) - {unknown}, key=lambda x: str(x)) + ([unknown] if unknown in cost or unknown in rev else [])
    rows = [{"department": d, "cost": cost.get(d, 0), "bhyt": rev.get(d, 0), "diff": rev.get(d, 0) - cost.get(d, 0)}
            for d in keys if depts is None or d in depts]
    return {"available": True, "rows": rows}


def _mmyyyy(m):
    return f"{m[5:7]}/{m[:4]}" if m and len(m) >= 7 else (m or "")


@frappe.whitelist()
def export_xlsx(report, from_month, to_month=None, department=None, item_group=None):
    """UX-R9-G4-05: xuất Excel R-05 / R-06 / R-07 như R-01..R-04 (cùng kiểm quyền của báo cáo; chặn công thức safe_export).
    Tháng ghi mm/yyyy, số là ô số (Excel tự hiển thị theo máy), ngân sách chưa đặt để trống."""
    import io
    from openpyxl import Workbook
    from supplycore.utils.safe_export import harden_wb
    wb = Workbook()
    ws = wb.active
    if report == "r05":
        d = r05(from_month, to_month, department, item_group)
        ws.title = "R-05 Chi phi theo khoa"
        ws.append(["Khoa", "Tháng", "Nhóm vật tư", "Chi phí", "Ngân sách", "% ngân sách", "Cùng kỳ năm trước", "% so cùng kỳ"])
        for r in d["rows"]:
            for g in r["groups"]:
                ws.append([r["department"], _mmyyyy(r["month"]), g["item_group"] or _("(chưa phân nhóm)"), round(flt(g["value"])),
                           r["budget"] or None, r["pct_budget"], r["last_year"], r["pct_yoy"]])
        ws.append([_("Tổng"), "", "", round(flt(d["total"]))])
    elif report == "r06":
        if not department:
            frappe.throw(_("Chọn khoa trước khi xuất R-06"), title=_("Thiếu khoa"))
        ws.title = "R-06 Top vat tu"
        ws.append(["#", "Khoa", "Mã vật tư", "Tên vật tư", "Số lượng", "ĐVT", "Chi phí", "Tỷ trọng (%)"])
        for i, r in enumerate(r06(department, from_month, to_month), 1):
            ws.append([i, r.get("department"), r.get("item"), r.get("item_name"), flt(r.get("qty")), r.get("uom"),
                       round(flt(r.get("value"))), r.get("share")])
    elif report == "r07":
        d = r07(from_month, to_month, department)
        ws.title = "R-07 So doanh thu BHYT"
        if not d.get("available"):
            ws.append([d.get("message")])
        else:
            ws.append(["Khoa", "Chi phí thực", "BHYT thanh toán", "Chênh"])
            for r in d["rows"]:
                ws.append([r["department"], round(flt(r["cost"])), round(flt(r["bhyt"])), round(flt(r["diff"]))])
    else:
        frappe.throw(_("Báo cáo không hỗ trợ xuất Excel"))
    for row in ws.iter_rows(min_row=2):
        for c in row:
            if isinstance(c.value, (int, float)) and not isinstance(c.value, bool):
                c.number_format = "#,##0.0" if isinstance(c.value, float) and c.value != int(c.value) else "#,##0"
    harden_wb(wb)
    buf = io.BytesIO()
    wb.save(buf)
    period = _mmyyyy(str(from_month)).replace("/", "-") + ("_" + _mmyyyy(str(to_month)).replace("/", "-") if to_month else "")
    frappe.response["filename"] = f"{report.upper().replace('R0', 'R-0')}_chi_phi_theo_khoa_{period}.xlsx"
    frappe.response["filecontent"] = buf.getvalue()
    frappe.response["type"] = "binary"


@frappe.whitelist()
def dashboard_card():
    """Thẻ dashboard: chi phí tháng này so ngân sách của các khoa người dùng phụ trách."""
    from supplycore.api.kpi import allowed_widgets
    allowed = allowed_widgets()
    if allowed is not None and "monthly_cost" not in allowed:  # UX-V32-02: vai không xem chi phí (vd Khoa) → không có thẻ
        return None
    if _require_access(soft=True) is False:  # UX-V31-D20-04
        return None
    depts = _dept_filter()
    f = get_first_day(nowdate())
    rows = cost_rows(f, getdate(nowdate()), depts, group_by=("department",))
    budgets = _budgets(depts)
    out = []
    for r in rows:
        b = flt((budgets.get(r.department) or {}).get("budget"))
        out.append({"department": r.department, "value": flt(r.value), "budget": b,
                    "pct": round(flt(r.value) / b * 100, 1) if b else None})
    out.sort(key=lambda x: -(x["pct"] or 0) if x["pct"] is not None else -x["value"] / 1e12)
    return {"month": str(f)[:7], "rows": out[:8], "restricted": depts is not None}


def daily_budget_check(on=None):
    """BR03: vượt 90% / 100% ngân sách tháng → alert dept_budget cho Trưởng khoa và Giám đốc."""
    d = getdate(on or nowdate())
    f = get_first_day(d)
    rows = cost_rows(f, d, None, group_by=("department",))
    budgets = _budgets()
    execs = frappe.get_all("Has Role", filters={"role": "SupplyCore Executive", "parenttype": "User"}, pluck="parent")
    n = 0
    for r in rows:
        b = budgets.get(r.department)
        if not b or (b.sc_budget_basis or "Cố định") != "Cố định" or flt(b.budget) <= 0:
            continue
        pct = flt(r.value) / flt(b.budget) * 100
        level = 100 if pct >= 100 else (90 if pct >= 90 else None)
        if not level:
            continue
        # UX-V13-02: tên khoa đã có chữ "Khoa"; tháng dạng 12/2026; tiêu đề theo ngưỡng (khóa chống trùng), số thật ở nội dung
        dept = r.department if str(r.department).lower().startswith(("khoa", "phòng")) else _("Khoa {0}").format(r.department)
        title = _("{0} đã vượt {1}% ngân sách vật tư tháng {2} ({3}%)").format(
            dept, level, getdate(f).strftime("%m/%Y"), f"{pct:.1f}".replace(".", ","))
        if frappe.db.exists("SC Alert", {"alert_type": ALERT, "reference_name": r.department,
                                         "title": ["like", title.rsplit(" (", 1)[0] + "%"]}):
            continue
        for u in dict.fromkeys(x for x in [b.head_user, *execs] if x):  # Trưởng khoa là người phụ trách
            frappe.get_doc({"doctype": "SC Alert", "alert_type": ALERT, "severity": "Critical" if level == 100 else "Warning",
                            "alert_date": now(), "reference_doctype": "SC Department", "reference_name": r.department,
                            "assigned_to": u, "title": title[:140],
                            "message": _("Chi phí từ đầu tháng {0} / ngân sách {1} ({2}%)").format(
                                frappe.format(flt(r.value), {"fieldtype": "Currency"}),
                                frappe.format(flt(b.budget), {"fieldtype": "Currency"}), f"{pct:.1f}".replace(".", ","))}).insert(ignore_permissions=True)
        n += 1
    return n
