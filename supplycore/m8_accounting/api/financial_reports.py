"""UC-26 Financial Reports: 4 báo cáo + drill-down + finalization check."""

import frappe
from frappe import _

from supplycore.utils.settings import bhyt_api
from frappe.utils import flt, today, getdate


def _date_range(from_date, to_date, required=True):
    """UX-V31-D20-05: ngày sai định dạng hoặc Từ ngày > Đến ngày → báo lỗi (417), không lặng lẽ trả 0."""
    if not (from_date and to_date):
        if required:
            frappe.throw(_("Chọn Từ ngày và Đến ngày"), title=_("Thiếu kỳ báo cáo"))
        return from_date, to_date
    fd, td = _parse_date(from_date, _("Từ ngày")), _parse_date(to_date, _("Đến ngày"))
    if fd > td:
        frappe.throw(_("Từ ngày {0} sau Đến ngày {1}").format(fd.strftime("%d/%m/%Y"), td.strftime("%d/%m/%Y")),
                     title=_("Kỳ báo cáo không hợp lệ"))
    return str(fd), str(td)


def _parse_date(v, label):
    import datetime
    if isinstance(v, datetime.date):
        return v if not isinstance(v, datetime.datetime) else v.date()
    try:
        return datetime.date.fromisoformat(str(v).strip()[:10])
    except Exception:
        try:
            return datetime.datetime.strptime(str(v).strip(), "%d/%m/%Y").date()
        except Exception:
            frappe.throw(_("{0} không hợp lệ: \"{1}\" — nhập dạng dd/mm/yyyy").format(label, str(v)[:30]),
                         title=_("Ngày không hợp lệ"))


def _require_report_access(bhyt=False):
    """UX-V36-07: báo cáo tài chính chỉ cho vai được cấp tính năng; Quyết toán BHYT thêm cán bộ BHYT."""
    if frappe.session.user == "Administrator":
        return
    from supplycore.api.access import FEATURE_ROLES
    allowed = set(FEATURE_ROLES.get("financial_reports", [])) | ({"BHYT Officer"} if bhyt else set())
    if not (allowed & set(frappe.get_roles())):
        frappe.throw(_("Báo cáo tài chính không nằm trong phạm vi quyền của anh/chị"), frappe.PermissionError)


@frappe.whitelist()
def inventory_value_report(warehouse: str = None, item_group: str = None,
                            as_of_date: str = None, limit: int = 500) -> dict:
    """Tồn kho giá trị: aggregate SLE per (item, warehouse, batch).

    Returns: {rows: [...], total_qty, total_value, period_finalized}
    """
    _require_report_access(bhyt=False)
    where = ["sle.is_cancelled = 0"]
    params = {"lim": int(limit)}
    if warehouse:
        where.append("sle.warehouse = %(wh)s"); params["wh"] = warehouse
    if item_group:
        where.append("i.item_group = %(ig)s"); params["ig"] = item_group
    if as_of_date:
        as_of_date = str(_parse_date(as_of_date, _("Ngày báo cáo")))  # UX-V31-D20-05
        where.append("sle.posting_date <= %(asof)s"); params["asof"] = as_of_date
    # UX-R4-G2-04: cùng quy tắc đếm mù với trang Tồn kho / Sổ kho (người đếm không thấy tồn sổ kho đang đếm)
    from supplycore.utils.stock_count import blind_condition
    _bc = blind_condition("sle.warehouse")
    if _bc:
        where.append(_bc[len(" AND "):])

    sql = f"""
        SELECT sle.item, i.item_name, i.item_group, i.uom,
               sle.warehouse, sle.batch,
               SUM(sle.qty_change) AS qty,
               -- UX-V13-01: giá trị theo sổ (stock_value_difference) như R-02, không lấy bình quân giá nhập × SL
               SUM(sle.stock_value_difference) AS value,
               b.expiry_date
        FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Item` i ON i.name = sle.item
        LEFT JOIN `tabSC Batch` b ON b.name = sle.batch
        WHERE {' AND '.join(where)}
        GROUP BY sle.item, sle.warehouse, sle.batch
        HAVING ABS(qty) > 0.000001 OR ABS(value) > 0.5
        ORDER BY i.item_name, sle.warehouse, b.expiry_date
    """
    from supplycore.utils.stock_reports import net_loose, value_negative
    rows = net_loose(frappe.db.sql(sql, params, as_dict=True))
    ledger_vals = [flt(r["value"]) for r in rows]
    rows = value_negative(rows)  # UX-D5-13
    # phần giá trị ước cho dòng âm không có giá — tách riêng để báo cáo vẫn đối chiếu được với sổ kho
    estimated_adjustment = sum(flt(r["value"]) - v for r, v in zip(rows, ledger_vals))
    # UX-V35-02: SL đã hết nhưng sổ còn giá trị (dữ liệu cũ xuất lệch giá) — tách riêng, không trộn vào dòng tồn
    residual = [r for r in rows if abs(flt(r["qty"])) < 1e-9]
    rows = [r for r in rows if abs(flt(r["qty"])) >= 1e-9][:int(limit)]
    for r in rows:
        r["avg_rate"] = flt(r["value"]) / flt(r["qty"]) if flt(r["qty"]) else 0
    total_qty = sum(flt(r["qty"]) for r in rows)
    total_value = sum(flt(r["value"]) for r in rows)
    residual_value = sum(flt(r["value"]) for r in residual)
    fin = check_period_finalized(today(), as_of_date or today())
    return {
        "rows": rows,
        "total_qty": total_qty,
        "estimated_adjustment": estimated_adjustment,
        "total_value": total_value,
        "residual_value": residual_value,
        "residual_rows": [{"item": r.get("item"), "item_name": r.get("item_name"), "warehouse": r.get("warehouse"),
                           "value": flt(r.get("value"))} for r in residual],
        "period_finalized": fin["finalized"],
        "pending_drafts": fin["pending"],
    }


def _unapplied_advances(params, supplier=None):
    """UX-R5-G3-03 / UX-V31-D20-02: tiền đã trả NCC (Nợ 331) chưa phân bổ vào hóa đơn đến ngày báo cáo — dòng âm,
    không tính tuổi (nhóm "Ứng trước / chưa phân bổ"), để tổng tuổi nợ khớp sổ 331.
    - Tạm ứng: phiếu chi theo đề nghị "Tạm ứng", trừ phần đã khấu trừ (phiếu "Khấu trừ tạm ứng" không sinh bút toán,
      đã tính vào cột đã trả của hóa đơn).
    - Phiếu chi thường có phần chưa phân bổ hóa đơn (số tiền > tổng phân bổ)."""
    params = {"asof": params["asof"], "supp": supplier}
    cond = "AND pe.supplier = %(supp)s" if supplier else ""
    data = frappe.db.sql(f"""
        SELECT supplier, MAX(supplier_name) AS supplier_name,
               SUM(CASE WHEN kt = 0 AND is_adv = 1 THEN amount - alloc ELSE 0 END) AS adv,
               SUM(CASE WHEN kt = 0 AND is_adv = 0 THEN amount - alloc ELSE 0 END) AS other,
               SUM(CASE WHEN kt = 1 THEN amount ELSE 0 END) AS used
        FROM (
          SELECT pe.supplier, pe.supplier_name, pe.amount,
                 IF(pe.payment_method = 'Khấu trừ tạm ứng', 1, 0) AS kt,
                 IF(pr.request_type = 'Tạm ứng', 1, 0) AS is_adv,
                 (SELECT COALESCE(SUM(ref.allocated_amount), 0) FROM `tabSC Payment Reference` ref
                    WHERE ref.parent = pe.name AND IFNULL(ref.purchase_invoice, '') != '') AS alloc
          FROM `tabSC Payment Entry` pe
          LEFT JOIN `tabSC Payment Request` pr ON pr.name = pe.sc_payment_request
          WHERE pe.docstatus = 1 AND pe.payment_date <= %(asof)s {cond}) t
        GROUP BY supplier""", params, as_dict=True)
    out = []

    def _line(d, amt, desc):
        out.append({"name": None, "supplier": d.supplier, "supplier_name": d.supplier_name, "supplier_invoice_no": None,
                    "invoice_date": None, "due_date": None, "grand_total": -amt, "paid_amount": 0,
                    "is_debit_note": 1, "is_advance": 1, "days_overdue": 0, "outstanding_amount": -amt,
                    "bucket": "unapplied", "description": desc})

    for d in data:
        adv_left = flt(d.adv) - flt(d.used)
        other = flt(d.other)
        if adv_left < -0.5:  # khấu trừ nhiều hơn tạm ứng (vd tạm ứng ghi ở phiếu chi thường) → bù vào phần chưa phân bổ
            other, adv_left = other + adv_left, 0
        if abs(adv_left) > 0.5:
            _line(d, adv_left, _("Tạm ứng chưa khấu trừ"))
        if abs(other) > 0.5:
            _line(d, other, _("Đã trả chưa phân bổ hóa đơn") if other > 0 else _("Khấu trừ tạm ứng vượt số đã tạm ứng"))
    return out


@frappe.whitelist()  # UX-V31-D20-02: trả lại decorator (bị dời nhầm sang hàm nội bộ _unapplied_advances)
def ap_aging_report(supplier: str = None, as_of_date: str = None,
                     limit: int = 500) -> dict:
    """Công nợ NCC aging: bucket theo (today - due_date).

    Buckets: current (≤0), 0-30, 31-60, 61-90, >90
    """
    _require_report_access(bhyt=False)
    asof = str(_parse_date(as_of_date, _("Ngày báo cáo"))) if as_of_date else today()  # UX-V31-D20-05
    return _ap_aging(supplier, asof, limit)


def ap_outstanding_total(as_of_date=None):
    """UX-R9-G4-03: tổng công nợ NCC (= số dư TK 331, trừ giấy báo nợ / có và tiền trả chưa phân bổ) — dùng chung
    cho thẻ "Công nợ NCC" ở Tổng quan, trợ lý và Báo cáo tài chính. Không kiểm quyền (nơi gọi tự kiểm)."""
    return flt(_ap_aging(None, str(as_of_date or today()), 10 ** 9)["total_outstanding"])


def _ap_aging(supplier, asof, limit):
    # F35 R-08: dư nợ tại ngày as_of (HĐ lập đến ngày đó trừ phiếu chi đến ngày đó), không phải dư nợ hiện tại
    where = ["pi.docstatus = 1", "pi.invoice_date <= %(asof)s"]  # UX-R4-G3-03: gồm cả giấy báo có (âm) để khớp sổ 331
    params = {"asof": asof, "lim": int(limit)}
    if supplier:
        where.append("pi.supplier = %(supp)s"); params["supp"] = supplier

    sql = f"""
        SELECT * FROM (
          SELECT pi.name, pi.supplier, pi.supplier_name, pi.supplier_invoice_no,
               pi.invoice_date, pi.due_date,
               -- UX-V37-01: giấy báo nợ (trả hàng) làm GIẢM công nợ — ghi âm
               IF(IFNULL(pi.is_debit_note, 0) = 1 OR IFNULL(pi.is_credit_note, 0) = 1, -ABS(pi.grand_total), pi.grand_total) AS grand_total,  -- UX-R2-G3-01
               IF(IFNULL(pi.is_debit_note, 0) = 1 OR IFNULL(pi.is_credit_note, 0) = 1, 1, 0) AS is_debit_note,
               (SELECT COALESCE(SUM(ref.allocated_amount), 0) FROM `tabSC Payment Reference` ref
                  JOIN `tabSC Payment Entry` pe ON pe.name = ref.parent
                  WHERE ref.purchase_invoice = pi.name AND pe.docstatus = 1 AND pe.payment_date <= %(asof)s) AS paid_amount,
               DATEDIFF(%(asof)s, pi.due_date) AS days_overdue
          FROM `tabSC Purchase Invoice` pi
          WHERE {' AND '.join(where)}) t
        WHERE ABS(grand_total - paid_amount) > 0.5
        ORDER BY supplier, due_date ASC LIMIT %(lim)s
    """
    rows = frappe.db.sql(sql, params, as_dict=True)
    # UX-V58-02: phần giấy báo nợ đã cấn trừ vào hóa đơn (phiếu chi đã ghi sổ đến ngày báo cáo)
    import json as _j
    inv_cred, dn_cred = {}, {}
    for raw in frappe.db.sql("""SELECT sc_credit_offsets FROM `tabSC Payment Entry`
            WHERE docstatus = 1 AND IFNULL(sc_credit_offsets, '') != '' AND payment_date <= %(asof)s""", params, pluck=True):
        for o in _j.loads(raw or "[]"):
            inv_cred[o["inv"]] = inv_cred.get(o["inv"], 0) + flt(o["amt"])
            dn_cred[o["dn"]] = dn_cred.get(o["dn"], 0) + flt(o["amt"])
    # UX-R4-G3-03 / R4-G3-02: tiền NCC đã hoàn cho giấy báo có (Có 331) đến ngày báo cáo
    refunded = dict(frappe.db.sql("""SELECT voucher_no, SUM(credit) FROM `tabSC GL Entry`
        WHERE voucher_type = 'SC Purchase Invoice' AND voucher_detail_no LIKE 'REFUND-%%' AND is_cancelled = 0 AND credit > 0
          AND posting_date <= %(asof)s
        GROUP BY voucher_no""", params))
    for r in rows:
        r["outstanding_amount"] = (flt(r["grand_total"]) - flt(r["paid_amount"]) - inv_cred.get(r["name"], 0)
                                   + dn_cred.get(r["name"], 0) + flt(refunded.get(r["name"], 0)))
    rows = [r for r in rows if abs(flt(r["outstanding_amount"])) > 0.5]
    rows += _unapplied_advances(params, supplier)  # UX-R5-G3-03

    # UX-V31-D20-02: hóa đơn trả thừa (còn lại âm) không ghi âm vào nhóm tuổi nợ — đưa sang "Ứng trước / chưa phân bổ"
    for r in rows:
        if not r.get("is_advance") and flt(r["outstanding_amount"]) < -0.5:
            # UX-R6-R6-G3-07: giấy báo nợ / có chưa cấn trừ cũng không tính tuổi — nhóm tuổi nợ không còn số âm
            desc = _("Giấy báo nợ / có chưa cấn trừ {0}") if r.get("is_debit_note") else _("Trả thừa hóa đơn {0}")
            r["bucket"], r["is_advance"], r["description"] = "unapplied", 1, desc.format(r["name"])
    buckets = {"current": 0, "0_30": 0, "31_60": 0, "61_90": 0, "over_90": 0, "unapplied": 0}
    for r in rows:
        if r.get("bucket") == "unapplied":
            buckets["unapplied"] += flt(r["outstanding_amount"])
            continue
        d = r.get("days_overdue") or 0
        if r.get("is_debit_note"):
            d = 0  # UX-V38-08: giấy báo nợ là khoản giảm trừ — không có tuổi quá hạn
        amt = flt(r["outstanding_amount"])
        if d <= 0:
            r["bucket"] = "current"; buckets["current"] += amt
        elif d <= 30:
            r["bucket"] = "0_30"; buckets["0_30"] += amt
        elif d <= 60:
            r["bucket"] = "31_60"; buckets["31_60"] += amt
        elif d <= 90:
            r["bucket"] = "61_90"; buckets["61_90"] += amt
        else:
            r["bucket"] = "over_90"; buckets["over_90"] += amt

    by_supplier = {}
    for r in rows:
        g = by_supplier.setdefault(r["supplier"], {"supplier": r["supplier"], "supplier_name": r["supplier_name"],
                                                   "current": 0, "0_30": 0, "31_60": 0, "61_90": 0, "over_90": 0,
                                                   "unapplied": 0, "total": 0})
        g[r["bucket"]] += flt(r["outstanding_amount"])
        g["total"] += flt(r["outstanding_amount"])
    return {
        "rows": rows,
        "buckets": buckets,
        "by_supplier": sorted(by_supplier.values(), key=lambda g: -g["total"]),
        "total_outstanding": sum(buckets.values()),
        "as_of_date": str(asof),
    }


@frappe.whitelist()
def period_cost_report(from_date: str, to_date: str,
                       item_group: str = None,
                       warehouse: str = None) -> dict:
    """Chi phí vật tư kỳ: PI grand_total + breakdown per item_group."""
    _require_report_access(bhyt=False)
    from_date, to_date = _date_range(from_date, to_date)  # UX-V31-D20-05

    # Total cost
    total = flt(frappe.db.sql("""
        SELECT COALESCE(SUM(CASE WHEN COALESCE(is_debit_note, 0) = 1 OR COALESCE(is_credit_note, 0) = 1 THEN -ABS(grand_total) ELSE grand_total END), 0)
        FROM `tabSC Purchase Invoice`
        WHERE invoice_date BETWEEN %s AND %s
          AND docstatus = 1 AND status != 'Cancelled'
    """, (from_date, to_date))[0][0])  # UX-V52-03: giấy báo nợ (trả hàng) trừ chi phí

    # Breakdown by item_group via PI Item
    where = ["pi.invoice_date BETWEEN %(fd)s AND %(td)s",
             "pi.docstatus = 1", "pi.status != 'Cancelled'"]
    params = {"fd": from_date, "td": to_date}
    if item_group:
        where.append("i.item_group = %(ig)s"); params["ig"] = item_group
    if warehouse:  # UX-V31-D20-03: lọc theo kho nhận của dòng hóa đơn (kho không tồn tại → 0)
        where.append("pii.warehouse = %(wh)s"); params["wh"] = warehouse

    # UX-R9-G3-02: VAT theo thuế suất của dòng (hóa đơn nhiều thuế suất), không theo thuế suất đầu phiếu
    from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import line_vat_rate_sql
    _line_vat = line_vat_rate_sql()
    breakdown = frappe.db.sql(f"""
        SELECT i.item_group, COUNT(DISTINCT CASE WHEN COALESCE(pi.is_debit_note, 0) = 0 AND COALESCE(pi.is_credit_note, 0) = 0 THEN pi.name END) AS pi_count,
               SUM(CASE WHEN COALESCE(pi.is_debit_note, 0) = 1 OR COALESCE(pi.is_credit_note, 0) = 1 THEN -ABS(pii.qty) ELSE pii.qty END) AS total_qty,
               SUM(CASE WHEN COALESCE(pi.is_debit_note, 0) = 1 OR COALESCE(pi.is_credit_note, 0) = 1 THEN -ABS(pii.amount) ELSE pii.amount END) AS subtotal,
               SUM((CASE WHEN COALESCE(pi.is_debit_note, 0) = 1 OR COALESCE(pi.is_credit_note, 0) = 1 THEN -ABS(pii.amount) ELSE pii.amount END)
                   * {_line_vat} / 100) AS vat
        FROM `tabSC PI Item` pii
        JOIN `tabSC Purchase Invoice` pi ON pi.name = pii.parent
        JOIN `tabSC Item` i ON i.name = pii.item
        WHERE {' AND '.join(where)}
        GROUP BY i.item_group
        ORDER BY subtotal DESC
    """, params, as_dict=True)

    fin = check_period_finalized(from_date, to_date)
    # UX-V50-03: tiêu đề và các dòng cùng cơ sở tiền hàng chưa VAT; VAT và tổng gồm VAT ghi riêng
    net = sum(flt(r.subtotal) for r in breakdown)
    if item_group or warehouse:  # UX-V31-D20-03: tổng = các dòng đã lọc + VAT của các dòng đó
        # UX-R10-G3-05 / D20-03: VAT làm tròn tới đồng theo TỪNG hóa đơn (round_vnd); hóa đơn lọt trọn vào bộ lọc thì
        # dùng đúng VAT đã ghi sổ của hóa đơn — không cộng VAT lẻ từng dòng (22.837.409,299)
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import round_vnd
        vat_total = 0
        for r in frappe.db.sql(f"""
                SELECT pi.name, MAX(CASE WHEN COALESCE(pi.is_debit_note, 0) = 1 OR COALESCE(pi.is_credit_note, 0) = 1 THEN -1 ELSE 1 END) sgn,
                       MAX(pi.subtotal) pi_sub, MAX(pi.vat_amount) pi_vat, SUM(ABS(pii.amount)) amt,
                       SUM(ABS(pii.amount) * {_line_vat} / 100) vat
                FROM `tabSC PI Item` pii
                JOIN `tabSC Purchase Invoice` pi ON pi.name = pii.parent
                JOIN `tabSC Item` i ON i.name = pii.item
                WHERE {' AND '.join(where)}
                GROUP BY pi.name""", params, as_dict=True):
            whole = abs(flt(r.amt) - abs(flt(r.pi_sub))) < 0.5
            vat_total += r.sgn * (abs(flt(r.pi_vat)) if whole else round_vnd(r.vat))
        total = net + vat_total
    for r in breakdown:
        r.pop("vat", None)
    return {
        "from_date": str(from_date),
        "to_date": str(to_date),
        "total_cost": total,
        "net_total": net,
        "vat_total": total - net,
        "by_item_group": breakdown,
        "period_finalized": fin["finalized"],
        "pending_drafts": fin["pending"],
    }


@frappe.whitelist()
@bhyt_api
def bhyt_settlement_report(from_date: str, to_date: str,
                            department: str = None,
                            bhyt_group: str = None) -> dict:
    """Quyết toán BHYT: aggregate SC PD Item theo (bhyt_group, ward)."""
    _require_report_access(bhyt=True)
    from_date, to_date = _date_range(from_date, to_date)  # UX-V31-D20-05

    where = ["pd.dispensing_date BETWEEN %(fd)s AND %(td)s",
             "pd.docstatus = 1"]
    params = {"fd": from_date, "td": to_date}
    if department:
        where.append("pd.ward = %(dept)s"); params["dept"] = department
    if bhyt_group:
        where.append("pdi.bhyt_group = %(bg)s"); params["bg"] = bhyt_group

    rows = frappe.db.sql(f"""
        SELECT COALESCE(pdi.bhyt_group, 'NoBHYT') AS bhyt_group,
               pd.ward,
               COUNT(DISTINCT pd.name) AS pd_count,
               COUNT(DISTINCT COALESCE(NULLIF(pd.encounter_id, ''), pd.patient)) AS patient_count,
               SUM(pdi.qty) AS total_qty,
               SUM(pdi.total_cost) AS total_cost,
               SUM(pdi.bhyt_amount) AS total_bhyt_covered,
               SUM(pdi.patient_pays) AS total_patient_pays,
               SUM(COALESCE(pdi.ceiling_overage, 0)) AS total_ceiling_overage
        FROM `tabSC PD Item` pdi
        JOIN `tabSC Patient Dispensing` pd ON pd.name = pdi.parent
        WHERE {' AND '.join(where)}
        GROUP BY pdi.bhyt_group, pd.ward
        ORDER BY pdi.bhyt_group, pd.ward
    """, params, as_dict=True)

    return {
        "from_date": str(from_date),
        "to_date": str(to_date),
        "rows": rows,
        "summary": {
            "total_cost": sum(flt(r["total_cost"]) for r in rows),
            "total_bhyt_covered": sum(flt(r["total_bhyt_covered"]) for r in rows),
            "total_patient_pays": sum(flt(r["total_patient_pays"]) for r in rows),
            "total_ceiling_overage": sum(flt(r["total_ceiling_overage"]) for r in rows),
        },
    }


@frappe.whitelist()
def get_voucher_details(voucher_type: str, voucher_no: str) -> dict:
    """UC-26 5a drill-down: header + items + linked vouchers."""
    if not frappe.db.exists(voucher_type, voucher_no):
        return {"exists": False}
    frappe.has_permission(voucher_type, "read", doc=voucher_no, throw=True)  # UX-V36-07
    doc = frappe.get_doc(voucher_type, voucher_no)
    header = {}
    for fld in doc.meta.fields:
        if fld.fieldtype in ("Table", "Section Break", "Column Break", "Tab Break"):
            continue
        header[fld.fieldname] = doc.get(fld.fieldname)
    data = {
        "doctype": voucher_type,
        "name": voucher_no,
        "exists": True,
        "header": header,
    }
    # Items child tables
    items = []
    for fld in doc.meta.get_table_fields():
        items_list = doc.get(fld.fieldname) or []
        items.append({
            "table": fld.fieldname,
            "options": fld.options,
            "rows": [{k: r.get(k) for k in r.as_dict().keys()
                      if not k.startswith("__")} for r in items_list],
        })
    data["items"] = items
    return data


@frappe.whitelist()
def check_period_finalized(from_date: str, to_date: str) -> dict:
    """UC-26 ngoại lệ: check có Draft document trong kỳ → chưa finalized."""
    pending_pi = frappe.db.count("SC Purchase Invoice", {
        "docstatus": 0,
        "invoice_date": ["between", [from_date, to_date]],
    })
    pending_pe = frappe.db.count("SC Payment Entry", {
        "docstatus": 0,
        "payment_date": ["between", [from_date, to_date]],
    })
    pending_pd = frappe.db.count("SC Patient Dispensing", {
        "docstatus": 0,
        "dispensing_date": ["between", [from_date, to_date]],
    })
    total = pending_pi + pending_pe + pending_pd
    return {
        "finalized": total == 0,
        "pending": {
            "purchase_invoice": pending_pi,
            "payment_entry": pending_pe,
            "patient_dispensing": pending_pd,
            "total": total,
        },
    }
