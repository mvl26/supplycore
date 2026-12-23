"""F10 — Phân loại VEN và mức ưu tiên vật tư.

V (sống còn) / E (thiết yếu) / N (không thiết yếu) do Hội đồng duyệt qua SC VEN Review (BR01: chỉ đổi qua đợt rà soát).
Dự trữ an toàn theo ngày tiêu hao: mặc định V = 30, E = 15, N = 7 (SupplyCore Settings).
BR02: check_reorder_levels dùng sc_safety_stock_days × tiêu hao bình quân ngày 90 ngày khi vật tư không có mức đặt hàng cố định.
E1: hàng V dưới dự trữ an toàn → alert low_stock mức Critical cho Trưởng phòng VT. E2: hàng V không có hợp đồng hiệu lực → alert.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, now, nowdate

UNCLASSIFIED = "Chưa phân loại"
CONSUMPTION_DAYS = 90


def class_days(cls):
    key = {"V": "ven_days_v", "E": "ven_days_e", "N": "ven_days_n"}.get(cls)
    if not key:
        return 0
    v = frappe.db.get_single_value("SupplyCore Settings", key)
    return cint(v) if v else {"V": 30, "E": 15, "N": 7}[cls]


def suggest(item_name, item_group):
    """Gợi ý theo nhóm hàng: nhóm hồi sức, máu, lọc máu… → V; còn lại không gợi ý."""
    kws = [k.strip().lower() for k in (frappe.db.get_single_value("SupplyCore Settings", "ven_v_keywords") or "").splitlines() if k.strip()]
    text = (item_group or "").lower()
    if any(k in text for k in kws):
        return "V"
    return ""


# ---------------------------------------------------------------------------
# Đợt rà soát
# ---------------------------------------------------------------------------
def load_items(doc):
    """(1) Lọc vật tư chưa phân loại hoặc theo nhóm, điền mức hiện tại và gợi ý."""
    filters = {"disabled": 0}
    if doc.filter_item_group:
        filters["item_group"] = doc.filter_item_group
    if cint(doc.filter_only_unclassified):
        filters["sc_ven_class"] = ["in", [UNCLASSIFIED, "", None]]
    have = {r.item for r in doc.lines}
    n = 0
    for it in frappe.get_all("SC Item", filters=filters, fields=["name", "item_name", "item_group", "sc_ven_class"],
                             order_by="item_group, item_name", limit=500):
        if it.name in have:
            continue
        s = suggest(it.item_name, it.item_group)
        doc.append("lines", {"item": it.name, "item_name": it.item_name, "item_group": it.item_group,
                             "current_class": it.sc_ven_class or UNCLASSIFIED, "suggested_class": s,
                             "proposed_class": s or (it.sc_ven_class if it.sc_ven_class in ("V", "E", "N") else "")})
        n += 1
    return n


def validate_review(doc):
    seen = set()
    for r in doc.lines:
        if r.item in seen:
            frappe.throw(_("Vật tư {0} lặp lại").format(r.item))
        seen.add(r.item)
        if doc.docstatus == 0:
            r.current_class = frappe.db.get_value("SC Item", r.item, "sc_ven_class") or UNCLASSIFIED
        # đề xuất bắt buộc khi ghi sổ (nháp cho phép trống để "Lấy vật tư" rồi điền dần)
        if doc.docstatus == 1 and not r.proposed_class:
            frappe.throw(_("Dòng {0} ({1}): chưa chọn mức đề xuất V/E/N").format(r.idx, r.item))
        if cint(r.safety_stock_days) < 0:
            frappe.throw(_("{0}: số ngày dự trữ không âm").format(r.item))
    if doc.docstatus == 0 and frappe.db.has_column("SC VEN Review", "approval_status"):
        if doc.get("approval_status") in (None, "", "Nháp"):
            doc.status = "Nháp"
    cnt = {}
    for r in doc.lines:
        if r.proposed_class and r.proposed_class != r.current_class:
            k = f"{r.current_class} → {r.proposed_class}"
            cnt[k] = cnt.get(k, 0) + 1
    doc.summary = "; ".join(f"{k}: {v}" for k, v in sorted(cnt.items())) or _("Không thay đổi")


def apply_review(doc):
    """(3) Cập nhật SC Item; lịch sử giữ ở các đợt rà soát và track_changes của SC Item."""
    if not doc.lines:
        frappe.throw(_("Đợt rà soát chưa có vật tư"))
    for r in doc.lines:
        days = cint(r.safety_stock_days) or class_days(r.proposed_class)
        item = frappe.get_doc("SC Item", r.item)
        item.flags.from_ven_review = True
        item.sc_ven_class = r.proposed_class
        item.sc_ven_approved_on = doc.review_date or nowdate()
        item.sc_ven_review = doc.name
        item.sc_safety_stock_days = days
        item.save(ignore_permissions=True)
        if not cint(r.safety_stock_days):  # UX-V12-02: dòng ghi đúng số ngày đã áp (trước đây để 0 = "theo mức")
            r.db_set("safety_stock_days", days, update_modified=False)
    doc.db_set("status", "Đã áp dụng")


def item_validate(doc, method=None):
    """BR01: không sửa VEN trực tiếp trên vật tư."""
    if doc.flags.from_ven_review or doc.is_new() or frappe.flags.in_install or frappe.flags.in_patch or frappe.flags.in_import:
        if doc.is_new() and doc.get("sc_ven_class") not in (None, "", UNCLASSIFIED) and not doc.flags.from_ven_review \
                and not doc.flags.sc_inherit_ven \
                and not (frappe.flags.in_install or frappe.flags.in_patch or frappe.flags.in_import):
            doc.sc_ven_class = UNCLASSIFIED
        return
    before = doc.get_doc_before_save()
    if before and (before.get("sc_ven_class") or UNCLASSIFIED) != (doc.get("sc_ven_class") or UNCLASSIFIED):
        frappe.throw(_("Phân loại VEN chỉ thay đổi qua đợt rà soát VEN được Hội đồng duyệt"), title=_("F10-BR01"))


# ---------------------------------------------------------------------------
# Dự trữ an toàn theo ngày tiêu hao (BR02) và cảnh báo (E1, E2)
# ---------------------------------------------------------------------------
def avg_daily_use(item, warehouse=None, on=None):
    """Tiêu hao bình quân ngày trong 90 ngày.

    Theo kho: tổng lượng xuất khỏi kho. Toàn viện: lượng giảm ròng của các chứng từ không phải nhập mua / kiểm kê / điều chỉnh tay
    (phiếu chuyển kho nội bộ tự triệt tiêu về 0).
    """
    on = on or nowdate()
    args = [item, add_days(on, -CONSUMPTION_DAYS), on]
    if warehouse:
        args.append(warehouse)
        out = frappe.db.sql("""SELECT COALESCE(-SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry`
            WHERE item = %s AND is_cancelled = 0 AND qty_change < 0 AND posting_date > %s AND posting_date <= %s
              AND warehouse = %s""", args)[0][0]
    else:
        out = frappe.db.sql("""SELECT COALESCE(-SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry`
            WHERE item = %s AND is_cancelled = 0 AND posting_date > %s AND posting_date <= %s
              AND voucher_type NOT IN ('SC Purchase Receipt', 'SC Stock Reconciliation', 'Manual')""", args)[0][0]
    return max(0.0, flt(out)) / CONSUMPTION_DAYS


def day_based_candidates():
    """BR02: vật tư không có mức đặt hàng cố định (cả mức vật tư lẫn theo kho) nhưng có số ngày dự trữ."""
    from supplycore.m2_planning.tasks import _get_current_qty
    rows = frappe.db.sql("""SELECT i.name item, i.item_name, i.sc_safety_stock_days days, i.sc_ven_class ven
        FROM `tabSC Item` i WHERE i.disabled = 0 AND i.is_stock_item = 1 AND i.is_purchase_item = 1
          AND COALESCE(i.reorder_level, 0) = 0 AND COALESCE(i.sc_safety_stock_days, 0) > 0
          AND NOT EXISTS (SELECT 1 FROM `tabSC Item Reorder` r WHERE r.parent = i.name AND r.parenttype = 'SC Item'
                          AND COALESCE(r.reorder_level, 0) > 0)""", as_dict=True)
    out = []
    for r in rows:
        for wh in frappe.db.sql_list("""SELECT DISTINCT warehouse FROM `tabSC Stock Ledger Entry` WHERE item = %s AND is_cancelled = 0""",
                                     r.item):
            use = avg_daily_use(r.item, wh)
            if use <= 0:
                continue
            level = use * cint(r.days)
            cur = _get_current_qty(r.item, wh)
            from supplycore.m2_planning.reorder import on_order_qty
            oo = on_order_qty(r.item, wh)  # UX-V31-D22-02: trừ hàng đang về
            proj = max(cur, 0) + oo
            if proj <= level and 2 * level - proj > 0:
                out.append({"item": r.item, "item_name": r.item_name, "warehouse": wh, "current_qty": cur, "reorder_level": level,
                            "on_order_qty": oo, "suggested_qty": max(0.0, 2 * level - proj), "ven": r.ven})
    return out


def _managers():
    users = frappe.db.sql_list("""SELECT DISTINCT hr.parent FROM `tabHas Role` hr JOIN `tabUser` u ON u.name = hr.parent
        WHERE hr.role = 'SupplyCore Manager' AND hr.parenttype = 'User' AND u.enabled = 1 AND u.name NOT IN ('Administrator', 'Guest')""")
    return users[:5] or ["Administrator"]


def _alert(alert_type, item, severity, title, message):
    open_ = frappe.get_all("SC Alert", filters={"alert_type": alert_type, "reference_doctype": "SC Item", "reference_name": item,
                                                "resolved": 0, "alert_date": [">=", add_days(nowdate(), -7)]},
                           fields=["name", "severity"])
    if open_:
        # Cảnh báo tồn thấp thường đã mở → nâng mức ưu tiên cho hàng V (E1)
        for a in open_:
            if severity == "Critical" and a.severity != "Critical":
                frappe.db.set_value("SC Alert", a.name, {"severity": "Critical", "title": title[:140], "message": message})
        return 0
    for u in _managers():
        frappe.get_doc({"doctype": "SC Alert", "alert_type": alert_type, "severity": severity, "alert_date": now(),
                        "reference_doctype": "SC Item", "reference_name": item, "assigned_to": u, "title": title[:140],
                        "message": message}).insert(ignore_permissions=True)
    return 1


def total_stock(item):
    return flt(frappe.db.sql("""SELECT COALESCE(SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry`
        WHERE item = %s AND is_cancelled = 0""", item)[0][0])


def daily_check(on=None):
    """E1 + E2 cho hàng V (toàn viện)."""
    on = on or nowdate()
    n = 0
    for it in frappe.get_all("SC Item", filters={"disabled": 0, "sc_ven_class": "V"},
                             fields=["name", "item_name", "sc_safety_stock_days", "uom"]):
        days = cint(it.sc_safety_stock_days) or class_days("V")
        use = avg_daily_use(it.name, on=on)
        stock = total_stock(it.name)
        if use > 0 and stock < use * days:  # E1, AC02
            n += _alert("low_stock", it.name, "Critical",
                        _("Hàng V {0} dưới dự trữ an toàn").format(it.item_name or it.name),
                        _("Tồn {0:g} {1}, tiêu hao {2:.1f}/ngày → đủ {3:.0f} ngày, dự trữ an toàn {4} ngày").format(
                            stock, it.uom or "", use, stock / use, days))
        from supplycore.utils.contract_rows import match_sql  # F39: mã cỡ của dòng hợp đồng cũng tính
        has_fc = frappe.db.sql(f"""SELECT 1 FROM `tabFC Item` fi JOIN `tabFramework Contract` fc ON fc.name = fi.parent
            WHERE {match_sql("fi")} AND fc.docstatus = 1 AND IFNULL(fc.valid_to, '2999-12-31') >= %(on)s
              AND IFNULL(fc.valid_from, '1900-01-01') <= %(on)s AND fc.status = 'Active'
            LIMIT 1""", {"item": it.name, "on": on})
        if not has_fc:  # E2
            n += _alert("ven_no_contract", it.name, "Warning",
                        _("Hàng V {0} không có hợp đồng còn hiệu lực").format(it.item_name or it.name),
                        _("Vật tư sống còn cần có hợp đồng cung ứng để không gián đoạn"))
    return n


@frappe.whitelist()
def summary():
    """Đếm vật tư theo VEN (dùng cho trang danh mục và F38)."""
    rows = frappe.db.sql("""SELECT IFNULL(NULLIF(sc_ven_class, ''), %s) c, COUNT(*) n FROM `tabSC Item` WHERE disabled = 0 GROUP BY c""",
                         UNCLASSIFIED)
    return {c: n for c, n in rows}
