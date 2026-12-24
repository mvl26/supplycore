"""UC-31 — Investigation API: audit trail + anomaly detection.

Read-only audit on SC Stock Ledger Entry + Frappe Version.
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate, get_datetime, time_diff_in_seconds


# -----------------------------------------------------------------------
# UC-31 step 1-3: audit trail
# -----------------------------------------------------------------------
@frappe.whitelist()
def get_audit_trail(item=None, warehouse=None, start_date=None, end_date=None,
                     user=None, limit=500) -> list:
    """Trả audit trail SLE filtered + IP best-effort từ Activity Log."""
    from supplycore.utils.guards import require as _guard, STOCK_REVIEW as _G
    _guard(_G, _("nhật ký truy xuất"))  # UX-D11-03
    conds = ["1=1"]
    params = {}
    if item:
        conds.append("sle.item = %(item)s")
        params["item"] = item
    if warehouse:
        conds.append("sle.warehouse = %(wh)s")
        params["wh"] = warehouse
    if start_date:
        conds.append("sle.posting_date >= %(start)s")
        params["start"] = start_date
    if end_date:
        conds.append("sle.posting_date <= %(end)s")
        params["end"] = end_date
    if user:
        conds.append("sle.owner = %(user)s")
        params["user"] = user
    where = " AND ".join(conds)
    rows = frappe.db.sql(f"""
        SELECT sle.name, sle.posting_date, sle.posting_time,
               sle.item, sle.warehouse, sle.batch,
               sle.voucher_type, sle.voucher_no,
               sle.qty_change, sle.balance_qty, sle.valuation_rate,
               sle.is_cancelled, sle.owner AS creator,
               sle.creation, sle.modified, sle.modified_by, sle.remarks
        FROM `tabSC Stock Ledger Entry` sle
        WHERE {where}
        ORDER BY sle.posting_date DESC, sle.creation DESC
        LIMIT %(lim)s
    """, {**params, "lim": int(limit or 500)}, as_dict=True)  # UX-R2-G2-02: giao diện gửi limit=null
    # Annotate IP best-effort qua Activity Log (Login event nearest)
    for r in rows:
        r["ip_address"] = _lookup_ip_for_user_near_time(r["creator"], r["creation"])
        r["posting_date"] = str(r["posting_date"]) if r["posting_date"] else None
        r["creation"] = str(r["creation"]) if r["creation"] else None
        r["modified"] = str(r["modified"]) if r["modified"] else None
    return rows


_CANCEL_REASON_FIELDS = ("cancel_reason", "cancellation_reason", "reason_for_cancel")


def _has_cancel_reason(voucher_type, voucher_no, cache):
    """UX-R8-G2-07: chứng từ đã hủy có ghi lý do (comment "Lý do hủy: …" khi hủy qua giao diện / API, hoặc ô lý do hủy)."""
    if not (voucher_type and voucher_no):
        return False
    key = (voucher_type, voucher_no)
    if key not in cache:
        ok = bool(frappe.db.sql("""SELECT 1 FROM `tabComment` WHERE reference_doctype = %s AND reference_name = %s
            AND comment_type IN ('Comment', 'Info', 'Cancelled') AND content LIKE %s LIMIT 1""",
            (voucher_type, voucher_no, "%" + _("Lý do hủy") + "%")))
        if not ok and frappe.db.exists("DocType", voucher_type):
            meta = frappe.get_meta(voucher_type)
            for f in _CANCEL_REASON_FIELDS:
                if meta.has_field(f) and (frappe.db.get_value(voucher_type, voucher_no, f) or "").strip():
                    ok = True
                    break
        cache[key] = ok
    return cache[key]


def format_audit_rows(rows):
    """UX-R8-G2-06: định dạng nhật ký cho người đọc — ngày dd/mm/yyyy, giờ HH:mm:ss (không micro giây),
    thời điểm tạo / sửa dd/mm/yyyy HH:mm, tên loại chứng từ tiếng Việt, người tạo / sửa hiện họ tên."""
    from frappe.utils import format_datetime, formatdate, get_datetime, get_fullname, get_time
    names = {}

    def _who(u):
        if not u:
            return u
        if u not in names:
            names[u] = get_fullname(u) or u
        return names[u]

    for r in rows:
        if r.get("posting_date"):
            r["posting_date"] = formatdate(r["posting_date"], "dd/MM/yyyy")
        if r.get("posting_time"):
            try:
                r["posting_time"] = get_time(r["posting_time"]).strftime("%H:%M:%S")
            except Exception:
                r["posting_time"] = str(r["posting_time"]).split(".")[0]
        for f in ("creation", "modified"):
            if r.get(f):
                r[f] = format_datetime(get_datetime(r[f]), "dd/MM/yyyy HH:mm")
        if r.get("voucher_type"):
            r["voucher_type"] = _(r["voucher_type"])
        r["creator"] = _who(r.get("creator"))
        r["modified_by"] = _who(r.get("modified_by"))
        if "is_cancelled" in r:
            r["is_cancelled"] = _("Đã hủy") if r["is_cancelled"] else ""
    return rows


def _lookup_ip_for_user_near_time(user, ts):
    """Best-effort: tìm Activity Log Login gần thời điểm SLE created."""
    if not user or not ts or user in ("Administrator", "Guest"):
        return None
    try:
        row = frappe.db.sql("""
            SELECT ip_address
            FROM `tabActivity Log`
            WHERE user = %s AND operation = 'Login'
              AND creation <= %s
            ORDER BY creation DESC LIMIT 1
        """, (user, ts))
        return row[0][0] if row else None
    except Exception:
        return None


# -----------------------------------------------------------------------
# UC-31 step 4: so sánh tồn lý thuyết vs thực tế
# -----------------------------------------------------------------------
@frappe.whitelist()
def compare_theoretical_vs_actual(item, warehouse=None, batch=None) -> dict:
    """Sum SLE.qty_change (theoretical). Caller cung cấp actual_qty riêng."""
    conds = ["item = %(item)s", "is_cancelled = 0"]
    params = {"item": item}
    if warehouse:
        conds.append("warehouse = %(wh)s")
        params["wh"] = warehouse
    if batch:
        conds.append("batch = %(batch)s")
        params["batch"] = batch
    where = " AND ".join(conds)
    theoretical = flt(frappe.db.sql(f"""
        SELECT COALESCE(SUM(qty_change), 0)
        FROM `tabSC Stock Ledger Entry`
        WHERE {where}
    """, params)[0][0])
    return {
        "theoretical_qty": theoretical,
        "item": item, "warehouse": warehouse, "batch": batch,
    }


# -----------------------------------------------------------------------
# UC-31 step 5: detect anomalies
# -----------------------------------------------------------------------
@frappe.whitelist()
def detect_anomalies(item=None, warehouse=None, start_date=None, end_date=None,
                      user=None, large_qty_threshold=1000) -> list:
    """Apply heuristics → trả list findings (chưa append vào doc)."""
    from supplycore.utils.guards import require as _guard, STOCK_REVIEW as _G
    _guard(_G, _("phát hiện bất thường"))  # UX-D11-03
    rows = get_audit_trail(item=item, warehouse=warehouse,
                            start_date=start_date, end_date=end_date,
                            user=user, limit=5000)
    findings = []
    user_neg_count = {}

    reasons, cancellers = {}, {}
    for r in rows:
        qty = flt(r.get("qty_change"))
        is_cancelled = int(r.get("is_cancelled") or 0)
        owner = r.get("creator")
        creation = r.get("creation")
        posting_date = r.get("posting_date")
        modified = r.get("modified")

        base = {
            "voucher_type": r.get("voucher_type"),
            "voucher_no": r.get("voucher_no"),
            "voucher_date": r.get("posting_date"),
            "user_suspected": owner,
            "qty_change": qty,
            "balance_after": flt(r.get("balance_qty")),
            "ip_address": r.get("ip_address"),
        }

        # 1. Large Qty Change
        if abs(qty) > flt(large_qty_threshold):
            findings.append({
                **base,
                "finding_type": "Large Qty Change",
                "severity": "Medium" if abs(qty) <= flt(large_qty_threshold) * 5 else "High",
                "evidence": f"Biến động {abs(flt(qty)):g} > ngưỡng {flt(large_qty_threshold):g}",
            })

        # 2. Off-Hours (creation outside 06:00-22:00 UTC+7 — heuristic)
        if creation:
            try:
                hour = get_datetime(creation).hour
                if hour < 6 or hour >= 22:
                    findings.append({
                        **base,
                        "finding_type": "Off-Hours",
                        "severity": "Low",
                        "evidence": f"Tạo lúc {hour} giờ (ngoài giờ 6–22)",
                    })
            except Exception:
                pass

        # 3. Cancelled Without Reason
        # UX-R8-G2-07: lý do hủy ghi ở comment "Lý do hủy: …" của chứng từ (cancel_doc) / ô lý do hủy — không chỉ remarks dòng sổ
        # UX-R9-G2-04: quy cho NGƯỜI HỦY (người sửa cuối của chứng từ đã hủy), không phải người lập phiếu
        if is_cancelled and not (r.get("remarks") or "").strip() and not _has_cancel_reason(r.get("voucher_type"), r.get("voucher_no"), reasons):
            findings.append({
                **base,
                "user_suspected": _canceller(r, cancellers) or owner,
                "finding_type": "Cancelled Without Reason",
                "severity": "High",
                "evidence": _("Đã hủy, không ghi lý do — người hủy {0}").format(_canceller(r, cancellers) or owner),
            })

        # 4. Modified After Submit (modified > creation + 60s and modified_by != creator)
        # UX-R9-G2-04: dòng sổ của chứng từ ĐÃ HỦY không xét ở đây — hủy là thao tác có quyền (có lý do thì hợp lệ,
        # không lý do đã có mục 3); trước đây phiếu Trưởng phòng hủy có lý do bị báo "Sửa sau khi ghi sổ – Cao" cho thủ kho.
        # Quy cho người sửa thật (modified_by), không phải người lập.
        try:
            if not is_cancelled and creation and modified:
                delta = time_diff_in_seconds(modified, creation)
                if delta and delta > 60 and r.get("modified_by") and r.get("modified_by") != owner:
                    findings.append({
                        **base,
                        "user_suspected": r.get("modified_by"),
                        "finding_type": "Modified After Submit",
                        "severity": "High",
                        "evidence": _("Người sửa {0} khác người lập {1}; sau {2} giây").format(
                            r.get("modified_by"), owner, int(delta)),
                    })
        except Exception:
            pass

        # 5. Backdated Entry (posting_date < creation - 7 days)
        try:
            if creation and posting_date:
                creation_d = getdate(creation.split(" ")[0] if isinstance(creation, str) else creation)
                pd = getdate(posting_date)
                if (creation_d - pd).days > 7:
                    findings.append({
                        **base,
                        "finding_type": "Backdated Entry",
                        "severity": "High",
                        "evidence": f"Ngày chứng từ {pd.strftime('%d/%m/%Y')}, lập ngày {creation_d.strftime('%d/%m/%Y')} — lùi {(creation_d - pd).days} ngày",
                    })
        except Exception:
            pass

        # 6. Accumulate negative stock-ledger rows per user for Repeated User Pattern
        # UX-R9-G2-04: đếm theo CHỨNG TỪ (không theo từng dòng sổ), bỏ dòng của chứng từ đã hủy
        if qty < 0 and owner and not is_cancelled:
            user_neg_count.setdefault(owner, set()).add((r.get("voucher_type"), r.get("voucher_no")))

    # 7. Repeated User Pattern — UX-R13-G2-05: ngưỡng cấu hình (SupplyCore Settings) và so với mức bình thường của chính
    # người đó: báo khi n > max(ngưỡng tối thiểu, hệ số × trung bình ngày 30 ngày trước kỳ × số ngày của kỳ).
    # Trước đây cố định > 10 → thủ kho làm việc bình thường ở kho bận bị báo hằng ngày.
    if user_neg_count:
        dates = [getdate(r.get("posting_date")) for r in rows if r.get("posting_date")]
        p_start = getdate(start_date) if start_date else (min(dates) if dates else getdate())
        p_end = getdate(end_date) if end_date else (max(dates) if dates else getdate())
        period_days = max(1, (p_end - p_start).days + 1)
        for u, vs in user_neg_count.items():
            n = len(vs)
            limit = repeated_user_limit(u, p_start, period_days, warehouse)
            if n > limit:
                findings.append({
                    "finding_type": "Repeated User Pattern",
                    "severity": "Medium",
                    "user_suspected": u,
                    "voucher_type": "(tổng hợp)",
                    "voucher_no": _("{0} chứng từ giảm").format(n),  # UX-R5-G2-06
                    "evidence": _("{0} lập {1} chứng từ giảm tồn trong kỳ — vượt mức bình thường ({2})").format(
                        u, n, int(limit)),
                })

    # 8. Balance Mismatch — replay cumulative theo (item, warehouse, batch)
    findings.extend(_detect_balance_mismatch(item, warehouse, start_date, end_date))
    # UX-D4-15: 9–11. tồn âm theo (vật tư, kho, lô), dòng sổ kho SL 0, xuất thiếu lô với vật tư quản lý lô
    findings.extend(_detect_stock_rules(item, warehouse, start_date, end_date))

    return _merge_by_voucher(findings)


def repeated_user_limit(user, period_start, period_days, warehouse=None):
    """UX-R13-G2-05: ngưỡng "Lặp lại theo người dùng" = max(ngưỡng tối thiểu, hệ số × TB ngày 30 ngày trước kỳ × số ngày kỳ).
    Mặc định 20 chứng từ và hệ số 3 (SupplyCore Settings: anomaly_repeat_min_vouchers / anomaly_repeat_factor)."""
    from frappe.utils import add_days, cint
    s = frappe.get_cached_doc("SupplyCore Settings")
    floor = cint(s.get("anomaly_repeat_min_vouchers")) or 20
    factor = flt(s.get("anomaly_repeat_factor")) or 3
    base_start = add_days(period_start, -30)
    cond, args = "", {"u": user, "s": base_start, "e": add_days(period_start, -1)}
    if warehouse:
        cond, args["wh"] = " AND warehouse = %(wh)s", warehouse
    n30 = frappe.db.sql(f"""SELECT COUNT(DISTINCT voucher_type, voucher_no) FROM `tabSC Stock Ledger Entry`
        WHERE owner = %(u)s AND qty_change < 0 AND is_cancelled = 0
          AND posting_date BETWEEN %(s)s AND %(e)s{cond}""", args)[0][0] or 0
    return max(floor, factor * flt(n30) / 30.0 * max(1, cint(period_days)))


def _canceller(r, cache):
    """UX-R9-G2-04: người hủy chứng từ = người sửa cuối của chứng từ đã hủy (docstatus 2)."""
    vt, vn = r.get("voucher_type"), r.get("voucher_no")
    if not (vt and vn):
        return None
    if (vt, vn) not in cache:
        who = None
        try:
            if frappe.db.exists("DocType", vt):
                v = frappe.db.get_value(vt, vn, ["docstatus", "modified_by"], as_dict=True)
                who = v.modified_by if v and v.docstatus == 2 else None
        except Exception:
            who = None
        cache[(vt, vn)] = who or r.get("modified_by")
    return cache[(vt, vn)]


def _merge_by_voucher(findings):
    """UX-R9-G2-04: một chứng từ nhiều dòng sổ chỉ ra MỘT phát hiện mỗi loại (trước bị nhân theo từng dòng sổ).
    Phát hiện tổng hợp (tồn âm, người thao tác lặp lại) giữ nguyên."""
    out, seen = [], {}
    for f in findings:
        vt, vn = f.get("voucher_type"), f.get("voucher_no")
        if not vt or vt == "(tổng hợp)" or not vn:
            out.append(f)
            continue
        key = (f.get("finding_type"), vt, vn)
        if key not in seen:
            seen[key] = dict(f, _lines=1)
            out.append(seen[key])
            continue
        g = seen[key]
        g["_lines"] += 1
        if abs(flt(f.get("qty_change"))) > abs(flt(g.get("qty_change"))):
            g["qty_change"] = flt(f.get("qty_change"))
        if f.get("severity") == "High":
            g["severity"] = "High"
    for f in out:
        n = f.pop("_lines", 1)
        if n > 1:
            f["evidence"] = _("{0} ({1} dòng sổ kho)").format(f.get("evidence") or "", n)
    return out


def _detect_stock_rules(item, warehouse, start_date, end_date):
    conds, params = ["sle.is_cancelled = 0"], {}
    if item:
        conds.append("sle.item = %(item)s"); params["item"] = item
    if warehouse:
        conds.append("sle.warehouse = %(wh)s"); params["wh"] = warehouse
    where = " AND ".join(conds)
    out = []
    # tồn âm: tính tới hết kỳ (không lọc ngày bắt đầu — số dư là lũy kế)
    neg_where = where + (" AND sle.posting_date <= %(end)s" if end_date else "")
    if end_date:
        params["end"] = end_date
    for r in frappe.db.sql(f"""SELECT sle.item, sle.warehouse, sle.batch, SUM(sle.qty_change) bal
            FROM `tabSC Stock Ledger Entry` sle WHERE {neg_where}
            GROUP BY sle.item, sle.warehouse, sle.batch HAVING bal < -0.0000001 LIMIT 500""", params, as_dict=True):
        out.append({"finding_type": "Negative Balance", "severity": "High", "voucher_type": "(tổng hợp)",
                    "voucher_no": f"{r.item} / {r.warehouse} / {r.batch or '—'}", "qty_change": flt(r.bal),
                    "balance_after": flt(r.bal),
                    "evidence": _("Tồn âm {0} — vật tư {1}, kho {2}, lô {3}").format(flt(r.bal), r.item, r.warehouse,
                                                                                    r.batch or _("(không lô)"))})
    pwhere = where
    if start_date:
        pwhere += " AND sle.posting_date >= %(start)s"; params["start"] = start_date
    if end_date:
        pwhere += " AND sle.posting_date <= %(end)s"
    for r in frappe.db.sql(f"""SELECT sle.voucher_type, sle.voucher_no, sle.posting_date, sle.owner, sle.item, sle.batch,
            sle.qty_change, i.has_batch_no
            FROM `tabSC Stock Ledger Entry` sle LEFT JOIN `tabSC Item` i ON i.name = sle.item
            WHERE {pwhere} AND (ABS(sle.qty_change) < 0.0000001
                OR (sle.qty_change < 0 AND IFNULL(sle.batch, '') = '' AND IFNULL(i.has_batch_no, 0) = 1))
            LIMIT 1000""", params, as_dict=True):
        zero = abs(flt(r.qty_change)) < 1e-7
        out.append({"finding_type": "Zero Qty" if zero else "Missing Batch", "severity": "Medium" if zero else "High",
                    "voucher_type": r.voucher_type, "voucher_no": r.voucher_no, "voucher_date": r.posting_date,
                    "user_suspected": r.owner, "qty_change": flt(r.qty_change),
                    "evidence": _("Dòng sổ kho số lượng 0 ({0})").format(r.item) if zero
                    else _("Xuất {0} không ghi lô (vật tư quản lý lô)").format(r.item)})
    return out


def _detect_balance_mismatch(item, warehouse, start_date, end_date):
    """Replay SLE per (item, warehouse, batch) sorted by time và so balance_qty.
    Phát hiện row có balance_qty không khớp cumulative."""
    if not item:
        return []
    conds = ["item = %(item)s", "is_cancelled = 0"]
    params = {"item": item}
    if warehouse:
        conds.append("warehouse = %(wh)s")
        params["wh"] = warehouse
    if start_date:
        conds.append("posting_date >= %(start)s")
        params["start"] = start_date
    if end_date:
        conds.append("posting_date <= %(end)s")
        params["end"] = end_date
    where = " AND ".join(conds)
    rows = frappe.db.sql(f"""
        SELECT name, posting_date, posting_time, warehouse, batch,
               qty_change, balance_qty, voucher_type, voucher_no,
               owner, creation
        FROM `tabSC Stock Ledger Entry`
        WHERE {where}
        ORDER BY warehouse, COALESCE(batch, ''), posting_date, posting_time, creation, name
    """, params, as_dict=True)

    mismatches = []
    running = {}
    if start_date:  # UX-R8-G2-02: số dư đầu kỳ — balance_qty là lũy kế từ đầu, không tính lại từ 0 tại ngày bắt đầu
        oconds = ["item = %(item)s", "is_cancelled = 0", "posting_date < %(start)s"]
        if warehouse:
            oconds.append("warehouse = %(wh)s")
        for wh, bt, q in frappe.db.sql(f"""SELECT warehouse, COALESCE(batch, ''), SUM(qty_change)
                FROM `tabSC Stock Ledger Entry` WHERE {' AND '.join(oconds)}
                GROUP BY warehouse, COALESCE(batch, '')""", params):
            running[(wh, bt)] = flt(q)
    from supplycore.utils.printing import fmt_qty
    for r in rows:
        key = (r["warehouse"], r["batch"] or "")
        running[key] = running.get(key, 0) + flt(r["qty_change"])
        expected = running[key]
        recorded = flt(r["balance_qty"])
        if abs(expected - recorded) > 0.01:
            mismatches.append({
                "finding_type": "Balance Mismatch",
                "severity": "Critical",
                "voucher_type": r["voucher_type"],
                "voucher_no": r["voucher_no"],
                "voucher_date": str(r["posting_date"]),
                "user_suspected": r["owner"],
                "qty_change": flt(r["qty_change"]),
                "balance_after": recorded,
                # UX-R8-G2-02: câu bằng chứng tiếng Việt
                "evidence": _("Số dư ghi {0} ≠ số dư tính lại {1} (dòng sổ kho {2})").format(
                    fmt_qty(recorded), fmt_qty(expected), r["name"]),
            })
    return mismatches


# -----------------------------------------------------------------------
# UC-31 ngoại lệ: verify audit integrity
# -----------------------------------------------------------------------
@frappe.whitelist()
def verify_audit_integrity(doctype, docname) -> dict:
    """Đếm Frappe Version rows cho 1 document.
    Trả expected_min=0 (mọi doc có create event = 1 version) và actual_count.
    Spec: 'audit log không thể sửa' — Frappe Version table không bị xóa
    bởi user thông thường."""
    from supplycore.utils.guards import require, TRACE  # UX-R3-G4-07
    require(TRACE, 'nhật ký thay đổi chứng từ')
    # UX-V31-D23-03: phải đọc được chính chứng từ (vd. kho/khoa không xem được hóa đơn mua) — trừ Quản lý / Kiểm toán / quản trị
    if not frappe.db.exists("DocType", doctype) or not frappe.db.exists(doctype, docname):
        frappe.throw(_("Không tìm thấy chứng từ {0} {1}").format(doctype, docname))
    if frappe.session.user != "Administrator" and not ({"SupplyCore Manager", "SupplyCore Auditor", "System Manager"}
                                                       & set(frappe.get_roles())):
        if not frappe.has_permission(doctype, "read", doc=docname):
            frappe.throw(_("Không có quyền xem nhật ký của {0}").format(docname), frappe.PermissionError)
    count = frappe.db.count("Version", filters={
        "ref_doctype": doctype, "docname": docname
    })
    earliest = frappe.db.get_value("Version",
        {"ref_doctype": doctype, "docname": docname},
        "creation", order_by="creation ASC")
    latest = frappe.db.get_value("Version",
        {"ref_doctype": doctype, "docname": docname},
        "creation", order_by="creation DESC")
    return {
        "doctype": doctype, "docname": docname,
        "version_count": count,
        "earliest_version_at": str(earliest) if earliest else None,
        "latest_version_at": str(latest) if latest else None,
    }
