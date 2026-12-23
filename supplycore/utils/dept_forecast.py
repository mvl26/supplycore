"""F18 — Dự trù của khoa (SC Department Forecast) và tổng hợp dự trù (SC Forecast Consolidation)."""

from collections import OrderedDict

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cint, date_diff, flt, getdate, now, nowdate

from supplycore.utils import settings

SENT, ADJUSTED, APPROVED = "Đã gửi phòng VT", "Đã điều chỉnh", "Đã duyệt"
SUPPLY_ROLES = {"SupplyCore Manager", "SupplyCore Purchaser", "Purchase Officer", "System Manager"}


def _roles():
    return set(frappe.get_roles())


def ref_window(period_type, on=None):
    """Kỳ tham chiếu "sử dụng kỳ trước": 12 tháng gần nhất (Năm) / 3 tháng (Quý, Bổ sung)."""
    to = getdate(on or nowdate())
    months = 12 if period_type == "Năm" else 3
    return add_days(add_months(to, -months), 1), to


def _usage(department, f, t):
    from supplycore.utils.stock_reports import usage_rows
    return {r.item: r for r in usage_rows(f, t, department, scoped=False)}


def _usable_sum(rows):
    """UX-V73-07/08: chỉ cộng tồn DÙNG ĐƯỢC — cùng định nghĩa với cấp phát (batch_usable theo từng kho);
    dòng không lô giữ nguyên (vật tư không quản lý lô)."""
    from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import batch_usable
    out = {}
    for item, wh, batch, qty in rows:
        if flt(qty) <= 0:
            continue
        if batch:
            if not batch_usable(batch, wh):
                continue
        else:
            # UX-V74-02: dòng không lô — vật tư quản lý lô là tồn "Chưa gắn lô" (không xuất cấp phát được);
            # vật tư không quản lý lô chỉ tính ở kho vai Bình thường (cùng định nghĩa màn Tồn kho)
            if frappe.get_cached_value("SC Item", item, "has_batch_no"):
                continue
            if (frappe.get_cached_value("SC Warehouse", wh, "sc_warehouse_role") or "Bình thường") != "Bình thường":
                continue
        out[item] = out.get(item, 0) + flt(qty)
    return out


def _dept_stock(department):
    return _usable_sum(frappe.db.sql("""SELECT sle.item, sle.warehouse, sle.batch, SUM(sle.qty_change) FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        WHERE sle.is_cancelled = 0 AND w.department = %s GROUP BY sle.item, sle.warehouse, sle.batch""", department))


def _main_stock(items, warehouse=None):
    """Tồn dùng được ở kho chính. HDND-XS-07: có `warehouse` (kho mua hàng của đợt) → chỉ kho đó và các kho con của nó,
    không cộng tồn toàn viện (kho của nhóm / kho chính khác)."""
    if not items:
        return {}
    cond, args = "", {"items": tuple(items)}
    if warehouse:
        lft, rgt = frappe.db.get_value("SC Warehouse", warehouse, ["lft", "rgt"]) or (None, None)
        if lft and rgt:
            cond = " AND w.lft >= %(lft)s AND w.rgt <= %(rgt)s"
            args.update(lft=lft, rgt=rgt)
        else:
            cond = " AND w.name = %(wh)s"
            args["wh"] = warehouse
    return _usable_sum(frappe.db.sql(f"""SELECT sle.item, sle.warehouse, sle.batch, SUM(sle.qty_change) FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        WHERE sle.is_cancelled = 0 AND IFNULL(w.department, '') = '' AND IFNULL(w.sc_is_usable, 1) = 1
          AND IFNULL(w.sc_warehouse_role, 'Bình thường') = 'Bình thường' AND sle.item IN %(items)s{cond}
        GROUP BY sle.item, sle.warehouse, sle.batch""", args))


def _purchase_warehouse(cons, warehouse=None):
    """HDND-XS-06: kho mua hàng của đợt dự trù — chọn trên đợt / truyền vào / kho mặc định cấu hình; KHÔNG tự lấy kho đầu
    tiên tìm được. Không có → báo chọn kho."""
    wh = warehouse or cons.get("warehouse") or settings.get("default_warehouse")
    if not wh:
        frappe.throw(_("Chọn \"Kho mua hàng (trừ tồn)\" trên đợt dự trù {0} (kho nhận hàng của kế hoạch mua sắm) rồi thực hiện lại. "
                       "Đề xuất mua chỉ trừ tồn của kho này.").format(cons.name), title=_("Chưa chọn kho mua hàng"))
    from supplycore.m2_planning.reorder import purchase_warehouse_issue
    why = purchase_warehouse_issue(wh)
    if why:
        frappe.throw(_("Kho {0} không dùng làm kho mua hàng được: {1}").format(wh, why), title=_("Kho mua hàng không hợp lệ"))
    return wh


def est_rate(item):
    """Giá HĐ hiện hành, hoặc giá nhập gần nhất."""
    from supplycore.utils.contract_rows import contract_rows_for_item  # F39: mã cỡ lấy giá của dòng hợp đồng
    r = contract_rows_for_item(item, order_by="fc.valid_to ASC")
    if r:
        return flt(r[0].unit_price)
    r = frappe.db.sql("""SELECT i.rate FROM `tabSC Purchase Order Item` i JOIN `tabSC Purchase Order` p ON p.name = i.parent
        WHERE p.docstatus = 1 AND i.item = %s ORDER BY p.transaction_date DESC LIMIT 1""", item)
    return flt(r[0][0]) if r else 0.0


def _norm_qty(department, item):
    """Định mức khi chưa có số ca dự kiến (phiếu tự lập): 0 — xem apply_norms (F30)."""
    return 0


def apply_norms(doc):
    """F30-AC02: norm_qty = Σ số ca dự kiến × định mức của dịch vụ; vật tư có trong định mức mà chưa có dòng thì thêm."""
    if not doc.get("service_cases"):
        return
    from supplycore.utils.consumption_norm import forecast_norm_map
    nm = forecast_norm_map(doc)
    have = {r.item for r in doc.items}
    for r in doc.items:
        r.norm_qty = flt(nm.get(r.item))
    for it, q in nm.items():
        if it not in have and q > 0:
            doc.append("items", {"item": it, "norm_qty": q, "requested_qty": q, "used_last_period": 0,
                                 "justification": _("Theo định mức dịch vụ")})


# ---------------------------------------------------------------------------
# Phiếu dự trù khoa
# ---------------------------------------------------------------------------
def _row_reference(department, period_type, item, f=None, t=None):
    if not (f and t):
        f, t = ref_window(period_type)
    u = _usage(department, f, t).get(item)
    return {"used_last_period": flt(u.consumed_qty) if u else 0, "stock_on_hand": flt(_dept_stock(department).get(item)),
            "norm_qty": _norm_qty(department, item), "est_rate": est_rate(item),
            "uom": frappe.get_cached_value("SC Item", item, "use_uom") or frappe.get_cached_value("SC Item", item, "uom")}


@frappe.whitelist()
def row_reference(item, department=None, period_type=None):
    """UX-Q06: số tham chiếu của một dòng ngay khi chọn vật tư (SD kỳ trước, tồn khoa, định mức, giá)."""
    if not (item and department):
        return {}
    frappe.has_permission("SC Department Forecast", "read", throw=True)
    return _row_reference(department, period_type or "Năm", item)


def _fill_new_rows(doc):
    """UX-Q06: dòng mới / đổi vật tư lấy luôn số tham chiếu khi lưu (không phải bấm "Cập nhật số liệu tham chiếu")."""
    before = doc.get_doc_before_save()
    old = {r.name: r.item for r in (before.items if before else [])}
    for r in doc.items:
        if r.item and old.get(r.name) != r.item:
            ref = _row_reference(doc.department, doc.period_type, r.item, doc.ref_from, doc.ref_to)
            r.used_last_period = r.used_last_period or ref["used_last_period"]  # giữ số đã có (nhập tay / import)
            r.stock_on_hand = r.stock_on_hand or ref["stock_on_hand"]
            r.norm_qty = r.norm_qty or ref["norm_qty"]
            r.est_rate = r.est_rate or ref["est_rate"]


def validate_forecast(doc):
    # BR01: mỗi khoa một dự trù Năm cho một năm
    if doc.period_type == "Năm":
        dup = frappe.db.get_value("SC Department Forecast", {"department": doc.department, "fiscal_year": doc.fiscal_year,
                                                             "period_type": "Năm", "docstatus": ["<", 2], "name": ["!=", doc.name]})
        if dup:
            frappe.throw(_("{0} đã có dự trù năm {1}: {2}").format(doc.department, doc.fiscal_year, dup), title=_("F18-BR01"))
    # UX-V76-04: loại Quý phải chọn Quý 1–4 (để trống / "Cả năm" từng lọt qua chặn trùng)
    if doc.period_type == "Quý" and doc.period not in ("Quý 1", "Quý 2", "Quý 3", "Quý 4"):
        frappe.throw(_("Dự trù loại Quý phải chọn Kỳ là Quý 1, Quý 2, Quý 3 hoặc Quý 4."), title=_("Thiếu kỳ dự trù"))
    if doc.period_type == "Năm" and not doc.period:
        doc.period = "Cả năm"
    # UX-V75-05: dự trù Quý — mỗi khoa một phiếu cho một quý (loại "Bổ sung" thì lập thêm được)
    if doc.period_type == "Quý" and doc.period:
        dup = frappe.db.get_value("SC Department Forecast", {"department": doc.department, "fiscal_year": doc.fiscal_year,
                                                             "period_type": "Quý", "period": doc.period,
                                                             "docstatus": ["<", 2], "name": ["!=", doc.name]})
        if dup:
            frappe.throw(_("{0} đã có dự trù {1} năm {2}: {3}. Cần thêm thì lập phiếu loại Bổ sung.").format(
                doc.department, doc.period, doc.fiscal_year, dup), title=_("Trùng dự trù quý"))
    if not doc.ref_from:
        doc.ref_from, doc.ref_to = ref_window(doc.period_type)
    if doc.docstatus == 0 and doc.status == "Nháp" and doc.department:
        _fill_new_rows(doc)
    if doc.docstatus == 0:
        apply_norms(doc)
    seen = set()
    for r in doc.items:
        if r.item in seen:
            frappe.throw(_("Trùng vật tư {0}").format(r.item))
        seen.add(r.item)
        if flt(r.requested_qty) < 0 or flt(r.approved_qty) < 0:
            frappe.throw(_("Dòng {0}: số lượng không âm").format(r.idx))
        r.uom = r.uom or frappe.get_cached_value("SC Item", r.item, "use_uom") or frappe.get_cached_value("SC Item", r.item, "uom")
        if not r.est_rate:
            r.est_rate = est_rate(r.item)
        used = flt(r.used_last_period)
        r.variance_pct = round((flt(r.requested_qty) - used) / used * 100, 1) if used else (100 if flt(r.requested_qty) else 0)
        r.est_amount = flt(r.requested_qty) * flt(r.est_rate)
    doc.total_amount = sum(flt(r.est_amount) for r in doc.items)
    doc.approved_amount = sum(flt(r.approved_qty) * flt(r.est_rate) for r in doc.items)
    if doc.status in (SENT, ADJUSTED) and not doc.is_new() and not (SUPPLY_ROLES & _roles()) \
            and frappe.session.user != "Administrator" and not doc.flags.sc_status_change:
        frappe.throw(_("Phiếu đã gửi phòng Vật tư — khoa không sửa"))


def _need_justification(doc):
    lim = flt(settings.get("forecast_variance_pct") or 30)
    return [r for r in doc.items if flt(r.requested_qty) > 0 and flt(r.variance_pct) > lim and not (r.justification or "").strip()]


def head_approve(doc):
    """(2) Trưởng khoa duyệt và gửi phòng VT. AC02: vượt kỳ trước quá ngưỡng phải giải trình."""
    if doc.status != "Nháp":
        frappe.throw(_("Phiếu đang ở {0}").format(doc.status))
    head = frappe.db.get_value("SC Department", doc.department, "head_user")
    if frappe.session.user not in (head, "Administrator") and not ({"SupplyCore Manager", "System Manager"} & _roles()):
        frappe.throw(_("Chỉ Trưởng khoa {0} duyệt phiếu dự trù").format(doc.department), frappe.PermissionError)
    doc.run_method("validate")
    miss = _need_justification(doc)
    if miss:
        frappe.throw(_("Vượt kỳ trước trên {0}% phải giải trình: {1}").format(
            flt(settings.get("forecast_variance_pct") or 30), ", ".join(f"{r.item} ({flt(r.variance_pct):g}%)" for r in miss[:10])),
            title=_("F18-AC02"))
    if not any(flt(r.requested_qty) for r in doc.items):
        frappe.throw(_("Chưa nhập số lượng dự trù"))
    # UX-V73-02: điền sẵn SL duyệt = SL dự trù để phòng VT chỉ sửa dòng cần giảm
    # UX-V78-04: cột Duyệt là của phòng VT — khoa có gõ gì cũng đặt lại bằng Dự trù khi Trưởng khoa duyệt
    for r in doc.items:
        r.approved_qty = r.requested_qty
        if hasattr(r, "adjust_reason"):
            r.adjust_reason = None
    doc.head_approved_by, doc.head_approved_on, doc.status = frappe.session.user, now(), SENT
    doc.flags.sc_status_change = True
    doc.save(ignore_permissions=True)
    return doc.status


def mark_adjusted(doc):
    """(3) Phòng VT điều chỉnh SL duyệt (giảm phải ghi lý do), gửi lại khoa xem. BR02: SL duyệt không để trống."""
    if not (SUPPLY_ROLES & _roles()) and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ phòng Vật tư điều chỉnh"), frappe.PermissionError)
    if doc.status not in (SENT, ADJUSTED):
        frappe.throw(_("Phiếu chưa gửi phòng Vật tư"))
    for r in doc.items:
        # UX-V73-02: cột Duyệt mặc định 0 (chưa nhập) và không có lý do → coi như không điều chỉnh: Duyệt = Dự trù
        if r.approved_qty in (None, "") or (flt(r.approved_qty) == 0 and flt(r.requested_qty) and not (r.adjust_reason or "").strip()):
            r.approved_qty = r.requested_qty
        if flt(r.approved_qty) < flt(r.requested_qty) and not (r.adjust_reason or "").strip():
            frappe.throw(_("Dòng {0} ({1}): giảm số lượng phải ghi lý do").format(r.idx, r.item))
    doc.status = ADJUSTED
    doc.flags.sc_status_change = True
    doc.save(ignore_permissions=True)
    if doc.owner and doc.owner != frappe.session.user:
        frappe.get_doc({"doctype": "ToDo", "allocated_to": doc.owner, "reference_type": doc.doctype, "reference_name": doc.name,
                        "description": _("Phòng Vật tư đã điều chỉnh dự trù {0}").format(doc.name)}).insert(ignore_permissions=True)
    return doc.status


def autofill(doc):
    """E1: khoa không nộp → phòng VT lấy số liệu sử dụng kỳ trước thay khoa."""
    if not (SUPPLY_ROLES & _roles()) and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ phòng Vật tư lấy số tự động"), frappe.PermissionError)
    for r in doc.items:
        if not flt(r.requested_qty):
            r.requested_qty = r.used_last_period
            r.justification = r.justification or _("Phòng VT lấy theo sử dụng kỳ trước")
    doc.auto_filled = 1
    doc.status = SENT
    doc.flags.sc_status_change = True
    doc.save(ignore_permissions=True)
    return doc.status


def refresh_reference(doc):
    """Cập nhật lại số liệu tham chiếu (sử dụng kỳ trước, tồn khoa, định mức, giá)."""
    f, t = ref_window(doc.period_type)
    doc.ref_from, doc.ref_to = f, t
    use, stock = _usage(doc.department, f, t), _dept_stock(doc.department)
    for r in doc.items:
        u = use.get(r.item)
        r.used_last_period = flt(u.consumed_qty) if u else 0
        r.stock_on_hand = flt(stock.get(r.item))
        r.norm_qty = _norm_qty(doc.department, r.item)
        r.est_rate = est_rate(r.item)
    doc.save()  # validate → apply_norms (F30)
    return len(doc.items)


def approve_supplement(doc):
    """E3: dự trù bổ sung giữa kỳ — luồng rút gọn, phòng VT duyệt luôn."""
    if doc.period_type != "Bổ sung":
        frappe.throw(_("Chỉ áp dụng dự trù Bổ sung"))
    if doc.status not in (SENT, ADJUSTED):
        frappe.throw(_("Phiếu chưa được Trưởng khoa gửi"))
    if not ({"SupplyCore Manager", "System Manager"} & _roles()) and frappe.session.user != "Administrator":
        frappe.throw(_("Trưởng phòng Vật tư duyệt dự trù bổ sung"), frappe.PermissionError)
    for r in doc.items:
        if r.approved_qty in (None, ""):
            r.approved_qty = r.requested_qty
    doc.status = APPROVED
    doc.flags.sc_status_change = True
    doc.submit()
    return doc.status


def _new_forecast(cons, dept, f, t, use_all):
    use = use_all.get(dept, {})
    stock = _dept_stock(dept)
    doc = frappe.get_doc({"doctype": "SC Department Forecast", "department": dept, "period_type": cons.period_type,
                          "fiscal_year": cons.fiscal_year, "period": cons.period, "consolidation": cons.name, "deadline": cons.deadline,
                          "ref_from": f, "ref_to": t,
                          "items": [{"item": it, "uom": r.uom, "used_last_period": flt(r.consumed_qty), "stock_on_hand": flt(stock.get(it)),
                                     "norm_qty": _norm_qty(dept, it), "est_rate": est_rate(it)}
                                    for it, r in use.items() if flt(r.consumed_qty) > 0 or flt(r.received_qty) > 0]})
    doc.flags.ignore_permissions = True
    doc.insert()
    return doc.name


# ---------------------------------------------------------------------------
# Đợt dự trù / tổng hợp
# ---------------------------------------------------------------------------
def open_round(cons):
    """(1) AC01: mở đợt → mỗi khoa một phiếu nháp với vật tư đã dùng 12 tháng qua và số liệu R-03."""
    if cons.docstatus != 0:
        frappe.throw(_("Đợt đã duyệt"))
    f, t = ref_window(cons.period_type)
    from supplycore.utils.stock_reports import usage_rows
    use_all = {}
    for r in usage_rows(f, t, scoped=False):
        use_all.setdefault(r.department, OrderedDict())[r.item] = r
    created = []
    for dept in frappe.get_all("SC Department", filters={"disabled": 0}, pluck="name"):
        if frappe.db.exists("SC Department Forecast", {"department": dept, "consolidation": cons.name, "docstatus": ["<", 2]}):
            continue
        if cons.period_type == "Năm" and frappe.db.exists("SC Department Forecast", {"department": dept, "fiscal_year": cons.fiscal_year,
                                                                                    "period_type": "Năm", "docstatus": ["<", 2]}):
            continue
        created.append(_new_forecast(cons, dept, f, t, use_all))
    _sync_depts(cons)
    cons.save()
    return created


def _sync_depts(cons):
    rows = frappe.get_all("SC Department Forecast", filters={"consolidation": cons.name, "docstatus": ["<", 2]},
                          fields=["name", "department", "status", "total_amount"], order_by="department")
    cons.set("forecasts", [{"forecast": r.name, "department": r.department, "status": r.status, "total_amount": r.total_amount}
                           for r in rows])


def consolidate(cons):
    """(3)(4) Tổng hợp theo vật tư: đề xuất mua = Σ duyệt − tồn kho chính + dự trữ an toàn (≥ 0)."""
    _sync_depts(cons)
    names = [r.forecast for r in cons.forecasts if r.status in (SENT, ADJUSTED, APPROVED)]
    agg = OrderedDict()
    for n in names:
        d = frappe.get_doc("SC Department Forecast", n)
        for r in d.items:
            a = agg.setdefault(r.item, {"req": 0, "appr": 0, "uom": r.uom, "rate": flt(r.est_rate)})
            a["req"] += flt(r.requested_qty)
            a["appr"] += flt(r.approved_qty) if d.status in (ADJUSTED, APPROVED) else flt(r.requested_qty)
    wh = _purchase_warehouse(cons)  # HDND-XS-07: trừ tồn theo kho mua hàng của đợt
    cons.warehouse = wh
    stock = _main_stock(list(agg), wh)
    lines = []
    for it, a in agg.items():
        if not a["req"] and not a["appr"]:
            continue
        safety = flt(frappe.get_cached_value("SC Item", it, "safety_stock"))
        main = flt(stock.get(it))
        prop = max(0.0, a["appr"] - main + safety)
        rate = a["rate"] or est_rate(it)
        lines.append({"item": it, "item_name": frappe.get_cached_value("SC Item", it, "item_name"),
                      "uom": frappe.get_cached_value("SC Item", it, "uom"), "requested_total": a["req"], "approved_total": a["appr"],
                      "main_stock": main, "safety_stock": safety, "proposed_qty": prop, "est_rate": rate, "est_amount": prop * rate})
    cons.set("lines", lines)
    cons.save()
    return len(lines)


def validate_consolidation(cons):
    cons.total_amount = sum(flt(r.est_amount) for r in cons.lines)
    cons.over_budget = 1 if flt(cons.budget_limit) and cons.total_amount > flt(cons.budget_limit) else 0
    if cons.over_budget:  # E4
        frappe.msgprint(_("Tổng đề xuất mua {0:,.0f} vượt hạn mức kinh phí {1:,.0f} — bắt buộc Giám đốc duyệt").format(
            cons.total_amount, flt(cons.budget_limit)), indicator="orange", alert=True)
    if cons.docstatus == 0:
        cons.status = {"Chờ duyệt": "Chờ duyệt"}.get(cons.get("approval_status"), "Nháp")
        if cons.get("approval_status") == "Chờ duyệt" and not cons.lines:
            frappe.throw(_("Chưa tổng hợp — bấm \"Tổng hợp\""))


def check_consolidation_lines(cons):
    """UX-R10-G1-03: đợt tổng hợp chưa có dòng đề xuất (chưa khoa nào gửi dự trù / chưa bấm "Tổng hợp") thì không trình,
    không duyệt — gọi trước khi trình (before_approval_start) và trước khi duyệt xong (before_submit)."""
    if not cons.get("lines"):
        frappe.throw(_("Đợt tổng hợp {0} chưa có dòng đề xuất mua — chưa có khoa gửi dự trù hoặc chưa bấm \"Tổng hợp\". "
                       "Không trình / duyệt đợt trống.").format(cons.name or ""), title=_("Chưa tổng hợp"))


def on_submit_consolidation(cons):
    """Duyệt tổng hợp → các phiếu khoa Đã duyệt (SL duyệt không trống — BR02)."""
    cons.db_set("status", APPROVED)
    for r in cons.forecasts:
        d = frappe.get_doc("SC Department Forecast", r.forecast)
        if d.docstatus != 0 or d.status not in (SENT, ADJUSTED):
            continue
        for it in d.items:
            if it.approved_qty in (None, ""):
                it.approved_qty = it.requested_qty
        d.status = APPROVED
        d.flags.sc_status_change = True
        d.flags.ignore_permissions = True
        d.submit()


def make_procurement_plan(cons, warehouse=None):
    """(5) AC03: Procurement Plan với SL = đề xuất mua, liên kết ngược về tổng hợp."""
    if cons.docstatus != 1:
        frappe.throw(_("Tổng hợp chưa được duyệt"))
    if cons.procurement_plan and frappe.db.get_value("Procurement Plan", cons.procurement_plan, "docstatus") != 2:
        return cons.procurement_plan
    from supplycore.utils.guards import need_create
    need_create("Procurement Plan", _("kế hoạch mua sắm"))  # HDND-XS-05: người không mở được kế hoạch thì không lập thay
    # HDND-XS-06: kho của kế hoạch = kho mua hàng của đợt (đã dùng để trừ tồn) — không tự lấy kho đầu tiên tìm được
    if warehouse and cons.get("warehouse") and warehouse != cons.warehouse:
        frappe.throw(_("Đợt dự trù {0} đã trừ tồn theo kho {1} — kế hoạch mua sắm lập cho đúng kho này (muốn đổi kho: hủy đợt, "
                       "sửa kho rồi tổng hợp lại).").format(cons.name, cons.warehouse), title=_("Khác kho mua hàng"))
    # UX-R10-G1-03: không sinh kế hoạch mua sắm rỗng
    if not any(flt(r.proposed_qty) > 0 for r in cons.lines):
        frappe.throw(_("Đợt tổng hợp {0} không có vật tư nào cần mua (số đề xuất mua đều bằng 0 hoặc chưa có dòng) — "
                       "không lập kế hoạch mua sắm.").format(cons.name), title=_("Không có vật tư cần mua"))
    wh = _purchase_warehouse(cons, warehouse)
    y = cint(cons.fiscal_year)
    q = {"Quý 1": (1, 3), "Quý 2": (4, 6), "Quý 3": (7, 9), "Quý 4": (10, 12)}.get(cons.period)
    f, t = (f"{y}-{q[0]:02d}-01", str(add_days(add_months(f"{y}-{q[0]:02d}-01", 3), -1))) if q else (f"{y}-01-01", f"{y}-12-31")
    pp = frappe.get_doc({"doctype": "Procurement Plan", "plan_date": nowdate(), "period_type": "Quarterly" if q else "Yearly",
                         "from_date": f, "to_date": t, "required_by": max(getdate(f), getdate(nowdate())), "warehouse": wh,
                         "budget": cons.budget_limit, "budget_acknowledged": 1, "forecast_consolidation": cons.name,
                         "remarks": _("Từ tổng hợp dự trù {0}").format(cons.name),
                         "items": [{"item_code": r.item, "uom": r.uom, "planned_qty": r.proposed_qty, "estimated_unit_cost": r.est_rate}
                                   for r in cons.lines if flt(r.proposed_qty) > 0]})
    pp.flags.ignore_permissions = True
    pp.insert()
    cons.db_set({"procurement_plan": pp.name, "status": "Đã tạo kế hoạch"})
    return pp.name


# ---------------------------------------------------------------------------
# Nhắc hạn (E1), bảng khoa × vật tư, in
# ---------------------------------------------------------------------------
def daily_check():
    n = 0
    for d in frappe.get_all("SC Department Forecast", filters={"status": "Nháp", "docstatus": 0, "deadline": ["is", "set"]},
                            fields=["name", "department", "deadline", "owner"]):
        left = date_diff(d.deadline, nowdate())
        if left not in (3,) and left >= 0:
            continue
        kind = "forecast_overdue" if left < 0 else "forecast_due_soon"
        if frappe.db.exists("SC Alert", {"alert_type": kind, "reference_name": d.name, "resolved": 0}):
            continue
        head = frappe.db.get_value("SC Department", d.department, "head_user")
        for u in {head, d.owner} - {None, "Administrator"} or {None}:
            frappe.get_doc({"doctype": "SC Alert", "alert_type": kind, "severity": "Warning" if left >= 0 else "Critical",
                            "alert_date": now(), "reference_doctype": "SC Department Forecast", "reference_name": d.name,
                            "assigned_to": u, "title": (_("Dự trù {0} hạn nộp {1}") if left >= 0 else _("Dự trù {0} quá hạn nộp {1}")).format(
                                d.department, d.deadline)}).insert(ignore_permissions=True)
            n += 1
    return n


@frappe.whitelist()
def matrix(consolidation):
    """Bảng tổng hợp vật tư × khoa (SL dự trù / duyệt); chỉ các khoa có dự trù."""
    cons = frappe.get_doc("SC Forecast Consolidation", consolidation)
    depts, cells = [], {}
    for r in cons.forecasts:
        adjusted = r.status in (ADJUSTED, APPROVED)
        rows = frappe.get_all("SC Department Forecast Item", filters={"parent": r.forecast},
                              fields=["item", "requested_qty", "approved_qty"])
        rows = [x for x in rows if flt(x.requested_qty) or (adjusted and flt(x.approved_qty))]
        if not rows:
            continue
        depts.append(r.department)
        for it in rows:
            cells.setdefault(it.item, {})[r.department] = {"req": flt(it.requested_qty),
                                                           "appr": flt(it.approved_qty) if adjusted else None}
    lines = [dict(l.as_dict(), cells=cells.get(l.item, {})) for l in cons.lines] or \
        [{"item": k, "item_name": frappe.get_cached_value("SC Item", k, "item_name"), "cells": v} for k, v in cells.items()]
    return {"departments": depts, "lines": lines}
