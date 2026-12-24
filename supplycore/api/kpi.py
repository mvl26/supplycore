"""KPI Dashboard API — supplycore.api.kpi.* (M11).

Endpoint canonical theo Phase 2 API §4.5:
  GET /api/method/supplycore.api.kpi.get_executive_dashboard

UC-32 extensions:
  - filter by warehouse + department
  - 5-minute cache (TTL 300s)
  - drill-down URLs per KPI
  - monthly cost trend
  - role-aware dashboard
  - PDF snapshot data
  - contract-expiring + PO-overdue KPIs
"""

import frappe
from supplycore.utils.labels import wh_label  # UX-RT-G3-06
from frappe import _
from frappe.utils import flt, today, add_days, add_months, getdate, now


CACHE_TTL = 300  # 5 minutes
VALID_PERIODS = {"today", "this_week", "this_month", "this_quarter", "this_year"}

# UX-R10-G4-02: nhãn tiếng Việt (như thẻ Tổng quan) cho bản PDF tổng quan
KPI_LABELS = {
    "stock_value": "Giá trị tồn kho (VND)", "monthly_cost": "Chi phí mua kỳ này (VND)", "ap_outstanding": "Công nợ NCC (VND)",
    "pending_pos": "Đơn mua đang chờ", "expiring_soon": "Lô hết hạn trong 30 ngày", "low_stock_items": "Vật tư dưới tồn an toàn",
    "contract_expiring_30d": "Hợp đồng hết hạn trong 30 ngày", "po_overdue_count": "PO quá hạn giao",
}
PERIOD_LABELS = {"today": "Hôm nay", "this_week": "Tuần này", "this_month": "Tháng này", "this_quarter": "Quý này",
                 "this_year": "Năm nay"}

ROLE_WIDGETS = {
    "SupplyCore Executive": [
        "stock_value", "monthly_cost", "ap_outstanding", "pending_pos",
        "expiring_soon", "low_stock_items", "contract_expiring_30d", "po_overdue_count",
    ],
    "SupplyCore Manager": [
        "stock_value", "monthly_cost", "pending_pos",
        "expiring_soon", "low_stock_items", "contract_expiring_30d", "po_overdue_count",
    ],
    "SupplyCore Accountant": [
        "monthly_cost", "ap_outstanding", "pending_pos",
    ],
    # UX-R9-G4-02: Kế toán trưởng — thẻ tài chính (chi phí, công nợ, giá trị tồn) + đơn chờ, hợp đồng sắp hết hạn
    "SupplyCore Chief Accountant": [
        "stock_value", "monthly_cost", "ap_outstanding", "pending_pos", "contract_expiring_30d",
    ],
    "SupplyCore Storekeeper": [
        "stock_value", "expiring_soon", "low_stock_items",
    ],
    "Pharmacy Officer": [
        "monthly_cost", "expiring_soon",
    ],
    # UX-R9-G4-02: rà 16 vai — mỗi vai thấy thẻ ứng với chứng từ mình được đọc (drill-down mở được)
    "Warehouse Officer": [
        "stock_value", "expiring_soon", "low_stock_items",
    ],
    "SupplyCore Purchaser": [
        "pending_pos", "po_overdue_count", "contract_expiring_30d", "low_stock_items", "expiring_soon",
    ],
    "SupplyCore Tender Officer": [
        "contract_expiring_30d", "expiring_soon", "low_stock_items",
    ],
    "SupplyCore Auditor": [  # không có quyền Sổ kho → không thẻ giá trị tồn
        "monthly_cost", "ap_outstanding", "pending_pos", "po_overdue_count", "contract_expiring_30d",
        "expiring_soon", "low_stock_items",
    ],
    # UX-V30-02: vai trò khác (khoa, QC, BHYT…) — chỉ chỉ số vận hành, không giá trị tồn / chi phí / công nợ
    "_basic": [
        "expiring_soon", "low_stock_items",
    ],
}


# -----------------------------------------------------------------------
# UC-32: helper — cache
# -----------------------------------------------------------------------
def _alert_scope_key():
    import hashlib
    from supplycore.utils.alert_scope import query
    return hashlib.md5((query(frappe.session.user) or "all").encode()).hexdigest()[:10]


def _cache_key(scope, params):
    parts = [str(scope)] + [f"{k}={v}" for k, v in sorted(params.items()) if v]
    return "uc32:" + ":".join(parts)


def _cache_get(key):
    val = frappe.cache().get_value(key)
    if val is not None:
        val["cached"] = True
    return val


def _cache_set(key, value):
    value["cached"] = False
    try:
        frappe.cache().set_value(key, value, expires_in_sec=CACHE_TTL)
    except Exception:
        pass
    return value


def _warehouses_for_department(department: str) -> list:
    """UC-32 filter dept: trả về list warehouse trực thuộc department.
    SC Warehouse.department là Link → SC Department. Đệ quy con của warehouse cha
    để bao gồm cả sub-warehouse nếu phân cấp 3 tầng.
    """
    if not department:
        return []
    direct = frappe.db.get_all("SC Warehouse",
        filters={"department": department, "disabled": 0},
        pluck="name") or []
    # Bao gồm con của các kho khoa (kho con kế thừa dept của parent)
    if not direct:
        return []
    all_whs = set(direct)
    pending = list(direct)
    while pending:
        children = frappe.db.get_all("SC Warehouse",
            filters={"parent_warehouse": ["in", pending], "disabled": 0},
            pluck="name") or []
        new_children = [c for c in children if c not in all_whs]
        all_whs.update(new_children)
        pending = new_children
    return list(all_whs)


# -----------------------------------------------------------------------
# UC-32 main: executive dashboard (extended)
# -----------------------------------------------------------------------
def allowed_widgets(user=None, strict=False):
    """UX-V30-02: chỉ số người dùng được xem = hợp các vai trò đang có (Quản trị hệ thống, Administrator: tất cả).
    UX-R9-G4-04: strict=True — luôn lọc theo vai kể cả khi chạy nền (trợ lý AI chạy trong hàng đợi, không có request)."""
    user = user or frappe.session.user
    roles = set(frappe.get_roles(user))
    if user == "Administrator" or "System Manager" in roles or (not strict and not getattr(frappe.local, "request", None)):
        return None
    out = set()
    for r, ws in ROLE_WIDGETS.items():
        if r in roles:
            out |= set(ws)
    return out or set(ROLE_WIDGETS["_basic"])


@frappe.whitelist()
def get_executive_dashboard(period: str = "this_month",
                             warehouse=None, department=None,
                             force_refresh: int = 0) -> dict:
    full = _executive_dashboard(period, warehouse, department, force_refresh)
    allowed = allowed_widgets()
    roles = set(frappe.get_roles())
    out = dict(full)
    out["role_options"] = [r for r in ROLE_WIDGETS if not r.startswith("_")
                           and (r in roles or allowed is None)]
    if allowed is None:
        return out
    out["kpis"] = {k: v for k, v in full["kpis"].items() if k in allowed}
    out["drill_down"] = {k: v for k, v in full["drill_down"].items() if k in allowed or k == "open_alerts"}
    if "low_stock_items" not in allowed:
        out.pop("low_stock_item_codes", None)
    if not ({"SupplyCore Executive", "SupplyCore Manager"} & roles):
        out["top_items"] = []
        out["top_items_visible"] = False  # UX-R10-G4-08: giao diện ẩn khung Top 10 (không hiện "Chưa có dữ liệu")
    # UX-R10-G4-08: thẻ "Lô hết hạn 30 ngày" mở Báo cáo kho (cần quyền Sổ kho) — vai không đọc được Sổ kho thì không hiện thẻ
    if "expiring_soon" in out["kpis"] and not frappe.has_permission("SC Stock Ledger Entry", "read"):
        out["kpis"].pop("expiring_soon", None)
        out["drill_down"].pop("expiring_soon", None)
    return out


def _executive_dashboard(period: str = "this_month", warehouse=None, department=None,
                         force_refresh: int = 0) -> dict:
    """6+2 KPIs theo SCR-01 + UC-32:
       Existing: stock_value, monthly_cost, ap_outstanding, pending_pos,
                  expiring_soon, low_stock_items
       Added: contract_expiring_30d, po_overdue_count
       Plus: drill_down URLs, last_updated_at, cached flag.
    """
    if period not in VALID_PERIODS:
        frappe.throw(_(
            "Period phải thuộc {0} (Mã: SC-E-DSH-INVALID-PERIOD)"
        ).format(sorted(VALID_PERIODS)))
    if warehouse and not frappe.db.exists("SC Warehouse", warehouse):
        frappe.throw(_(
            "Warehouse {0} không tồn tại (Mã: SC-E-DSH-INVALID-WAREHOUSE)"
        ).format(warehouse))

    # F02-BR03: số liệu kho chỉ trong phạm vi người dùng; cache tách theo phạm vi
    from supplycore.utils.scope import allowed_warehouses

    scope_whs = allowed_warehouses()
    key = _cache_key("exec", {"p": period, "wh": warehouse, "d": department,
                              "scope": sorted(scope_whs) if scope_whs is not None else None,
                              # UX-V47-04: số cảnh báo theo phạm vi người xem → khóa cache theo phạm vi đó
                              "al": _alert_scope_key()})
    if not int(force_refresh or 0):
        cached = _cache_get(key)
        if cached:
            return cached

    from_date, to_date = _resolve_period(period)

    # UC-32: derive warehouse list từ department filter (nếu có)
    dept_whs = _warehouses_for_department(department) if department else []
    if department and not dept_whs:
        # Department tồn tại nhưng không có kho → KPIs stock-related = 0
        pass
    effective_whs = None
    if warehouse and dept_whs:
        # Cả 2: warehouse phải nằm trong dept_whs
        effective_whs = [warehouse] if warehouse in dept_whs else []
    elif warehouse:
        effective_whs = [warehouse]
    elif dept_whs:
        effective_whs = dept_whs
    if scope_whs is not None:
        base = effective_whs if effective_whs is not None else scope_whs
        effective_whs = [w for w in base if w in scope_whs]

    # ---- 1. Stock value: SUM(qty × valuation_rate) hiện tại ----
    if effective_whs is not None:
        if not effective_whs:
            stock_value = 0.0
        else:
            stock_value = flt(frappe.db.sql("""
                SELECT COALESCE(SUM(qty_change * valuation_rate), 0)
                FROM `tabSC Stock Ledger Entry`
                WHERE is_cancelled = 0 AND warehouse IN %(whs)s
            """, {"whs": tuple(effective_whs)})[0][0])
    else:
        stock_value = flt(frappe.db.sql("""
            SELECT COALESCE(SUM(qty_change * valuation_rate), 0)
            FROM `tabSC Stock Ledger Entry`
            WHERE is_cancelled = 0
        """)[0][0])

    # ---- 2. Monthly cost: SUM PI grand_total trong period ----
    monthly_cost = flt(frappe.db.sql("""
        SELECT COALESCE(SUM(grand_total), 0)
        FROM `tabSC Purchase Invoice`
        WHERE invoice_date BETWEEN %s AND %s AND docstatus = 1
    """, (from_date, to_date))[0][0])

    # ---- 3. AP outstanding: tổng PI còn phải trả ----
    # UX-V31-D23-04: chỉ hóa đơn còn nợ (> 0) — hóa đơn trả thừa (âm) không trừ vào công nợ, khớp danh sách drill-down
    # UX-R9-G4-03: cùng công thức với số dư TK 331 / Báo cáo tài chính (trừ giấy báo nợ / có, tiền trả chưa phân bổ)
    from supplycore.m8_accounting.api.financial_reports import ap_outstanding_total
    ap_outstanding = ap_outstanding_total()

    # ---- 4. Pending POs ----
    po_filters = {"docstatus": 1, "status": ["in", ["Approved", "Sent to Supplier", "Partially Received"]]}
    if effective_whs is not None:
        po_filters["to_warehouse"] = ["in", effective_whs or ["__none__"]]
    pending_pos = frappe.db.count("SC Purchase Order", po_filters)

    # ---- 5. Expiring soon ≤30 days ----
    if effective_whs is not None:
        if not effective_whs:
            expiring_soon = 0
        else:
            expiring_soon = flt(frappe.db.sql("""
                SELECT COUNT(DISTINCT b.name)
                FROM `tabSC Batch` b
                WHERE b.disabled = 0 AND b.blocked = 0
                  AND b.expiry_date IS NOT NULL
                  AND b.expiry_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 30 DAY)
                  AND EXISTS (
                      SELECT 1 FROM `tabSC Stock Ledger Entry` sle
                      WHERE sle.batch = b.name AND sle.is_cancelled = 0
                        AND sle.warehouse IN %(whs)s
                      GROUP BY sle.batch
                      HAVING SUM(sle.qty_change) > 0
                  )
            """, {"whs": tuple(effective_whs)})[0][0])
    else:
        expiring_soon = flt(frappe.db.sql("""
            SELECT COUNT(DISTINCT b.name)
            FROM `tabSC Batch` b
            WHERE b.disabled = 0 AND b.blocked = 0
              AND b.expiry_date IS NOT NULL
              AND b.expiry_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 30 DAY)
              AND EXISTS (
                  SELECT 1 FROM `tabSC Stock Ledger Entry` sle
                  WHERE sle.batch = b.name AND sle.is_cancelled = 0
                  GROUP BY sle.batch
                  HAVING SUM(sle.qty_change) > 0
              )
        """)[0][0])

    wh_join = ""  # dùng lại cho PO quá hạn (mục 8)
    if effective_whs is not None:
        wh_join = (" AND sle.warehouse IN (" + ", ".join(frappe.db.escape(w) for w in effective_whs) + ")"
                   if effective_whs else " AND 1=0")
    # ---- 6. Low stock items ---- (UX-B06: cùng định nghĩa với cảnh báo — tồn khả dụng)
    # UX-V31-D23-04: drill-down dùng đúng danh sách vật tư đã đếm (tính trực tiếp), không dùng cảnh báo cũ của scheduler
    from supplycore.utils.stock_levels import below_safety_rows
    low_codes = sorted({r.item for r in below_safety_rows(effective_whs)}) \
        if not (effective_whs is not None and not effective_whs) else []
    low_stock = len(low_codes)

    # ---- 7. UC-32: Contract expiring trong 30d ----
    contract_expiring_30d = flt(frappe.db.sql("""
        SELECT COUNT(*) FROM `tabFramework Contract`
        WHERE status = 'Active'
          AND valid_to IS NOT NULL
          AND valid_to BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 30 DAY)
    """)[0][0])

    # ---- 8. UC-32: PO overdue (schedule_date < today, not fully received) ----
    po_wh = wh_join.replace("sle.warehouse", "to_warehouse")
    po_overdue_count = flt(frappe.db.sql(f"""
        SELECT COUNT(*) FROM `tabSC Purchase Order`
        WHERE docstatus = 1
          AND status IN ('Approved', 'Sent to Supplier', 'Partially Received')
          AND schedule_date IS NOT NULL
          AND schedule_date < CURDATE(){po_wh}
    """)[0][0])

    # ---- Top 10 items by consumption value ----
    if effective_whs is not None:
        if not effective_whs:
            top_items = []
        else:
            top_items = frappe.db.sql("""
                SELECT sle.item AS item_code, i.item_name,
                       SUM(ABS(sle.qty_change)) AS qty_used,
                       SUM(ABS(sle.qty_change) * sle.valuation_rate) AS cost
                FROM `tabSC Stock Ledger Entry` sle
                JOIN `tabSC Item` i ON i.name = sle.item
                WHERE sle.qty_change < 0 AND sle.is_cancelled = 0
                  AND sle.posting_date BETWEEN %(start)s AND %(end)s
                  AND sle.warehouse IN %(whs)s
                GROUP BY sle.item
                ORDER BY cost DESC LIMIT 10
            """, {"start": from_date, "end": to_date,
                  "whs": tuple(effective_whs)}, as_dict=True)
    else:
        top_items = frappe.db.sql("""
            SELECT sle.item AS item_code, i.item_name,
                   SUM(ABS(sle.qty_change)) AS qty_used,
                   SUM(ABS(sle.qty_change) * sle.valuation_rate) AS cost
            FROM `tabSC Stock Ledger Entry` sle
            JOIN `tabSC Item` i ON i.name = sle.item
            WHERE sle.qty_change < 0 AND sle.is_cancelled = 0
              AND sle.posting_date BETWEEN %(start)s AND %(end)s
            GROUP BY sle.item
            ORDER BY cost DESC LIMIT 10
        """, {"start": from_date, "end": to_date}, as_dict=True)

    # ---- Outstanding alerts ----
    # UX-V47-04: đếm theo phạm vi cảnh báo của người xem (như trang Cảnh báo)
    from supplycore.utils.alert_scope import query as _alert_scope
    _sc = _alert_scope(frappe.session.user)
    open_alerts = frappe.db.sql(f"""
        SELECT severity, COUNT(*) AS count
        FROM `tabSC Alert`
        WHERE resolved = 0
          AND (snooze_until IS NULL OR snooze_until < NOW()){(" AND " + _sc) if _sc else ""}
        GROUP BY severity
    """, as_dict=True)
    alert_breakdown = {a.severity: int(a.count) for a in open_alerts}

    payload = {
        "period": {"from": str(from_date), "to": str(to_date), "label": period},
        "filters": {"warehouse": warehouse, "department": department},
        "kpis": {
            "stock_value": flt(stock_value),
            "monthly_cost": flt(monthly_cost),
            "ap_outstanding": flt(ap_outstanding),
            "pending_pos": int(pending_pos),
            "expiring_soon": int(expiring_soon),
            "low_stock_items": int(low_stock),
            "contract_expiring_30d": int(contract_expiring_30d),
            "po_overdue_count": int(po_overdue_count),
        },
        "top_items": [{**r, "qty_used": flt(r["qty_used"]), "cost": flt(r["cost"])}
                       for r in top_items],
        "open_alerts": alert_breakdown,
        "open_alerts_total": sum(alert_breakdown.values()),
        "drill_down": _drill_down_urls(from_date, to_date, low_codes),
        "low_stock_item_codes": low_codes[:300],  # UX-V31-D23-04
        "last_updated_at": now(),
    }
    return _cache_set(key, payload)


def _drill_down_urls(from_date=None, to_date=None, low_codes=None):
    """UC-32 step 5: đường dẫn drill-down (trang danh sách SPA) — cùng điều kiện với thẻ KPI (UX-V31-D23-04:
    bỏ bộ lọc không hợp lệ kiểu "expiry_date=<=30d"; chi phí lọc theo kỳ; tồn thấp theo danh sách tính trực tiếp)."""
    import json
    from urllib.parse import quote
    from frappe.utils import add_days, getdate, today as _today

    def lst(dt, f, label):
        return f"/supplycore/list/{dt}?f={quote(json.dumps(f, ensure_ascii=False))}&fl={quote(label)}"

    t0 = str(getdate(_today()))
    open_po = ["Approved", "Sent to Supplier", "Partially Received"]
    return {
        "stock_value": "/supplycore/stock-balance",
        "monthly_cost": lst("SC Purchase Invoice", [["docstatus", "=", 1], ["invoice_date", "between",
                            [str(from_date or t0), str(to_date or t0)]]], "hóa đơn mua trong kỳ"),
        # UX-R9-G4-03: gồm cả giấy báo nợ / có còn treo (dư âm) để cộng khớp thẻ / sổ 331
        "ap_outstanding": lst("SC Purchase Invoice", [["docstatus", "=", 1], ["outstanding_amount", "!=", 0]],
                              "hóa đơn / giấy báo còn dư công nợ"),
        "pending_pos": lst("SC Purchase Order", [["docstatus", "=", 1], ["status", "in", open_po]], "đơn mua đang chờ giao"),
        "expiring_soon": "/supplycore/stock-reports?tab=expiry&days=30",
        "low_stock_items": lst("SC Item", [["name", "in", list(low_codes or [])[:300] or ["__none__"]]], "vật tư dưới tồn an toàn"),
        "contract_expiring_30d": lst("Framework Contract", [["status", "=", "Active"], ["valid_to", "between",
                                     [t0, str(add_days(t0, 30))]]], "hợp đồng hết hạn trong 30 ngày"),
        "po_overdue_count": lst("SC Purchase Order", [["docstatus", "=", 1], ["status", "in", open_po], ["schedule_date", "<", t0]],
                                "đơn mua quá hạn giao"),
        "open_alerts": lst("SC Alert", [["resolved", "=", 0]], "cảnh báo đang mở"),
    }


# -----------------------------------------------------------------------
# UC-32 step 3b: monthly cost trend
# -----------------------------------------------------------------------
@frappe.whitelist()
def get_monthly_cost_trend(months: int = 12) -> list:
    """Trả 12 tháng gần nhất với chi phí PI submitted."""
    allowed = allowed_widgets()
    if allowed is not None and "monthly_cost" not in allowed:  # UX-V30-02
        return []
    months = max(1, min(int(months), 36))
    rows = frappe.db.sql("""
        SELECT DATE_FORMAT(invoice_date, '%%Y-%%m') AS month,
               COALESCE(SUM(grand_total), 0) AS cost,
               COUNT(*) AS invoice_count
        FROM `tabSC Purchase Invoice`
        WHERE docstatus = 1
          AND invoice_date >= %s
        GROUP BY DATE_FORMAT(invoice_date, '%%Y-%%m')
        ORDER BY month ASC
    """, getdate(add_months(today(), -(months - 1))).replace(day=1), as_dict=True)
    # UX-R10-G4-09: đủ các tháng trong cửa sổ (tháng không phát sinh = 0) — biểu đồ "12 tháng" không chỉ còn vài mốc
    got = {r["month"]: r for r in rows}
    first = getdate(add_months(today(), -(months - 1))).replace(day=1)
    keys, d = [], first
    while d <= getdate(today()):
        keys.append(d.strftime("%Y-%m"))
        d = getdate(add_months(d, 1))
    keys = (keys + sorted(k for k in got if k not in keys)) if got else []
    return [{"month": k, "cost": flt(got[k]["cost"]) if k in got else 0.0,
             "invoice_count": int(got[k]["invoice_count"]) if k in got else 0} for k in keys]


# -----------------------------------------------------------------------
# UC-32 step 1a: role-aware
# -----------------------------------------------------------------------
@frappe.whitelist()
def get_dashboard_for_role(role: str = None, period: str = "this_month",
                            warehouse=None) -> dict:
    """Trả dashboard tailored cho role.
    Nếu role không truyền → dùng role chính của session user."""
    user_roles = set(frappe.get_roles(frappe.session.user))
    # UX-V30-02: chỉ xem theo vai trò mình đang có (Quản trị hệ thống xem được mọi vai)
    if role and role not in user_roles and "System Manager" not in user_roles:
        role = None
    if not role:
        for r in ("SupplyCore Executive", "SupplyCore Manager", "SupplyCore Chief Accountant",
                   "SupplyCore Accountant", "SupplyCore Storekeeper",
                   "Pharmacy Officer"):
            if r in user_roles:
                role = r
                break
    if not role or role not in ROLE_WIDGETS:
        role = "_basic"

    full = _executive_dashboard(period=period, warehouse=warehouse)
    widgets = ROLE_WIDGETS[role]
    filtered_kpis = {k: v for k, v in full["kpis"].items() if k in widgets}

    return {
        "role": role,
        "widgets_enabled": widgets,
        "period": full["period"],
        "filters": full["filters"],
        "kpis": filtered_kpis,
        "top_items": full["top_items"] if role in (
            "SupplyCore Executive", "SupplyCore Manager") else [],
        "role_options": [r for r in ROLE_WIDGETS if not r.startswith("_")
                         and (r in user_roles or "System Manager" in user_roles)],
        "open_alerts": full["open_alerts"],
        "open_alerts_total": full["open_alerts_total"],
        "drill_down": {k: v for k, v in full["drill_down"].items() if k in widgets},
        "last_updated_at": full["last_updated_at"],
        "cached": full.get("cached", False),
    }


# -----------------------------------------------------------------------
# UC-32 step 6a: PDF snapshot data
# -----------------------------------------------------------------------
@frappe.whitelist()
def get_dashboard_snapshot_pdf_data(period: str = "this_month",
                                      warehouse=None) -> dict:
    """Data cho Frappe Print Format dashboard snapshot."""
    full = get_executive_dashboard(period=period, warehouse=warehouse,
                                     force_refresh=1)
    trend = get_monthly_cost_trend(months=12)
    # UX-R10-G4-02: nhãn tiếng Việt, kỳ "Năm nay (01/01/2026 – 23/12/2026)", giờ dd/mm/yyyy HH:mm, họ tên người tạo
    from frappe.utils import format_datetime, now_datetime
    from supplycore.utils.printing import fmt_date as vn_date
    p = full["period"]
    return {
        "title": "SupplyCore — Tổng quan",
        "generated_at": format_datetime(now_datetime(), "dd/MM/yyyy HH:mm"),
        "generated_by": frappe.session.user,
        "generated_by_name": frappe.utils.get_fullname(frappe.session.user),
        "period": {"code": p.get("label"), "label": PERIOD_LABELS.get(p.get("label"), p.get("label")),
                   "from": vn_date(p.get("from")), "to": vn_date(p.get("to"))},
        "kpi_labels": {k: KPI_LABELS.get(k, k) for k in full["kpis"]},
        "filters": full["filters"],
        "kpis": full["kpis"],
        "top_items": full["top_items"],
        "monthly_trend": trend,
        "open_alerts": full["open_alerts"],
        "open_alerts_total": full["open_alerts_total"],
        "signatures": {
            "executive": "_____________________",
            "manager": "_____________________",
            "accountant": "_____________________",
        },
    }


# -----------------------------------------------------------------------
# Existing: warehouse dashboard (unchanged)
# -----------------------------------------------------------------------
@frappe.whitelist()
def get_warehouse_dashboard(warehouse: str) -> dict:
    """KPI cho SK theo warehouse cụ thể."""
    if not frappe.db.exists("SC Warehouse", warehouse):
        frappe.throw(_("Warehouse {0} không tồn tại").format(warehouse))
    from supplycore.utils.scope import allowed_warehouses  # UX-D6-04: chỉ kho trong phạm vi
    _whs = allowed_warehouses()
    if _whs is not None and warehouse not in _whs:
        frappe.throw(_("{0} ngoài phạm vi của anh/chị").format(wh_label(warehouse)), frappe.PermissionError)

    qty_total = flt(frappe.db.sql("""
        SELECT COALESCE(SUM(qty_change), 0)
        FROM `tabSC Stock Ledger Entry`
        WHERE warehouse = %s AND is_cancelled = 0
    """, warehouse)[0][0])
    from supplycore.utils.guards import stock_hidden
    if stock_hidden(warehouse):  # UX-R9-G2-03: kho đang đếm mù → không lộ tổng tồn sổ
        qty_total = None

    rows_exp = frappe.db.sql("""
        SELECT COUNT(DISTINCT b.name)
        FROM `tabSC Batch` b
        JOIN `tabSC Stock Ledger Entry` sle ON sle.batch = b.name
        WHERE sle.warehouse = %s AND sle.is_cancelled = 0
          AND b.disabled = 0 AND b.blocked = 0
          AND b.expiry_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 30 DAY)
        GROUP BY b.name
        HAVING SUM(sle.qty_change) > 0
    """, warehouse)
    expiring_at_wh = flt(rows_exp[0][0]) if rows_exp else 0

    pending_dr = frappe.db.count("SC Dispensing Request",
        {"from_warehouse": warehouse, "docstatus": 1,
         "status": ["in", ["Approved", "Partially Issued", "Issued"]]})

    pending_tr = frappe.db.count("SC Transfer Request",
        {"from_warehouse": warehouse, "docstatus": 1,
         "status": ["in", ["Approved", "In Transit"]]})

    return {
        "warehouse": warehouse,
        "stock_qty_total": qty_total,
        "expiring_batches": int(expiring_at_wh),
        "pending_dispensing_requests": pending_dr,
        "pending_transfer_requests": pending_tr,
    }


def _resolve_period(period: str):
    today_d = getdate(today())
    if period == "today":
        return today_d, today_d
    if period == "this_week":
        return add_days(today_d, -today_d.weekday()), today_d
    if period == "this_quarter":
        q_start_month = ((today_d.month - 1) // 3) * 3 + 1
        from datetime import date
        return date(today_d.year, q_start_month, 1), today_d
    if period == "this_year":
        from datetime import date
        return date(today_d.year, 1, 1), today_d
    # default this_month
    return today_d.replace(day=1), today_d
