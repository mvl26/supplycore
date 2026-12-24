"""F27 — Báo cáo kho tính trực tiếp từ SC Stock Ledger Entry: R-01 Thẻ kho, R-02 Nhập xuất tồn, R-03 Sử dụng theo khoa,
R-04 Tồn theo hạn dùng. Giá trị theo giá vốn bình quân gia quyền đang ghi trên sổ (stock_value_difference — BR02)."""

import io

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, nowdate

from supplycore.utils.scope import warehouse_condition

# Phân loại dòng sổ cho R-02
CAT_SQL = """CASE
    WHEN sle.voucher_type = 'SC Purchase Receipt' AND sle.qty_change > 0 THEN 'in_purchase'
    WHEN sle.voucher_type = 'SC Purchase Receipt' THEN 'out_other'
    WHEN sle.voucher_type = 'SC Stock Entry' AND se.entry_type = 'Material Transfer' AND sle.qty_change > 0 THEN 'in_transfer'
    WHEN sle.voucher_type = 'SC Stock Entry' AND se.entry_type = 'Material Transfer' THEN 'out_transfer'
    WHEN sle.voucher_type = 'SC Stock Entry' AND sle.qty_change < 0 AND se.purpose LIKE 'Hủy%%' THEN 'out_disposal'
    WHEN sle.voucher_type IN ('SC Patient Dispensing', 'SC Dispensing Request') AND sle.qty_change < 0 THEN 'out_issue'
    WHEN sle.voucher_type = 'SC Stock Entry' AND se.entry_type = 'Material Issue' THEN 'out_issue'
    WHEN sle.qty_change > 0 OR (sle.qty_change = 0 AND sle.stock_value_difference > 0) THEN 'in_other'  -- dòng chỉ điều chỉnh giá trị tăng
    ELSE 'out_other' END"""
CATS = ("in_purchase", "in_transfer", "in_other", "out_issue", "out_transfer", "out_disposal", "out_other")
VOUCHER_LABEL = {"SC Purchase Receipt": "Phiếu nhập", "SC Stock Entry": "Phiếu kho", "SC Patient Dispensing": "Cấp phát BN",
                 "SC Stock Reconciliation": "Kiểm kê điều chỉnh", "Manual": "Số dư đầu",
                 "SC Consumption Record": "Tiêu hao HIS"}  # UX-R11-G4-04


def voucher_label(vt):
    """UX-R11-G4-04: nhãn tiếng Việt cột "Loại" — bảng riêng của thẻ kho, còn lại theo nhãn loại chứng từ chung (_dt_vi)."""
    if vt in VOUCHER_LABEL:
        return VOUCHER_LABEL[vt]
    from supplycore.api.frontend import _dt_vi
    return _dt_vi(vt) if vt else vt


def _wh_filter(warehouse, merge_temp, alias="sle"):
    """BR03: kho tạm hiển thị riêng; merge_temp gộp vào kho chính."""
    if not warehouse:
        return "", {}
    if cint(merge_temp):
        return (f" AND ({alias}.warehouse = %(wh)s OR {alias}.warehouse IN (SELECT name FROM `tabSC Warehouse` "
                f"WHERE sc_parent_store = %(wh)s))"), {"wh": warehouse}
    return f" AND {alias}.warehouse = %(wh)s", {"wh": warehouse}


def _check():
    # UX-V54-05: nói rõ vì sao không có số liệu
    if frappe.flags.get("sc_chem_report"):  # UX-V76-05: sổ hóa chất R-11 tự kiểm tra vai và chỉ trả dòng hóa chất
        return
    if not frappe.has_permission("SC Stock Ledger Entry", "read"):
        frappe.throw(_("Vai trò của anh/chị không được xem sổ kho nên không chạy được báo cáo kho. "
                       "Liên hệ quản trị viên nếu cần quyền này."), frappe.PermissionError, title=_("Không có quyền xem báo cáo kho"))


# ---------------------------------------------------------------------------
# R-01 Thẻ kho
# ---------------------------------------------------------------------------
def value_negative(rows, qty="qty", value="value"):
    """UX-D5-13: dòng tồn âm mà sổ ghi giá trị 0 (xuất lúc âm kho không có giá) → ước theo đơn giá nhập gần nhất
    của lô (hoặc vật tư), để mọi dòng âm đều có giá trị như nhau trên các báo cáo. Đánh dấu value_estimated."""
    for r in rows:
        if flt(r.get(qty)) < -1e-9 and abs(flt(r.get(value))) < 0.5:
            rate = 0
            for col in ("batch", "item"):
                if rate or not r.get(col):
                    continue
                x = frappe.db.sql(f"""SELECT valuation_rate FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0
                    AND {col} = %s AND qty_change > 0 AND valuation_rate > 0 ORDER BY posting_date DESC, creation DESC LIMIT 1""",
                    r[col])
                rate = flt(x[0][0]) if x else 0
            if rate:
                r[value] = flt(r.get(qty)) * rate
                r["value_estimated"] = 1
    return rows


def net_loose(rows, qty="qty", value="value", expiry="expiry_date"):
    """UX-V13-01: dòng sổ kho xuất KHÔNG ghi lô (xuất âm, dữ liệu trước khi bật quản lý lô) làm tồn theo lô lệch tồn sổ.
    Trừ phần âm không lô vào các lô cùng vật tư-kho theo FEFO (giá trị theo tỷ lệ); còn dư thì giữ một dòng "không rõ lô".
    Trả các dòng có tồn ≠ 0 — tổng số lượng / giá trị bằng tổng sổ kho (khớp R-02)."""
    from collections import defaultdict
    groups = defaultdict(list)
    for r in rows:
        groups[(r.get("item"), r.get("warehouse"))].append(r)
    out = []
    for grp in groups.values():
        loose = [r for r in grp if not r.get("batch")]
        lots = sorted([r for r in grp if r.get("batch")], key=lambda r: (str(r.get(expiry) or "9999-12-31"), r.get("batch")))
        lq = sum(flt(r.get(qty)) for r in loose)
        lv = sum(flt(r.get(value)) for r in loose)
        if lq < -1e-9:
            need = -lq
            for r in lots:
                q = flt(r.get(qty))
                if q <= 1e-9 or need <= 1e-9:
                    continue
                take = min(q, need)
                unit = flt(r.get(value)) / q if q else 0
                r[qty], r[value] = q - take, flt(r.get(value)) - unit * take
                lv += unit * take  # phần giá trị đã chuyển vào lô
                need -= take
            lq = -need
        out.extend(lots)
        if abs(lq) > 1e-9 or abs(lv) > 0.5:
            base = frappe._dict(loose[0]) if loose else frappe._dict(grp[0], batch=None)
            base.update({qty: lq, value: lv, "batch": None, "loose": 1})
            out.append(base)
    return [r for r in out if abs(flt(r.get(qty))) > 1e-9 or abs(flt(r.get(value))) > 0.5]


# UX-V17-05: diễn giải điều chỉnh kiểm kê cũ ghi tiếng Anh
_SR_REASON = {"Theft": "Mất cắp", "Damage": "Hư hỏng", "System Error": "Lỗi hệ thống", "Counting Error": "Đếm sai",
              "Expired/Discarded": "Hết hạn / loại bỏ", "Receiving Error": "Sai khi nhận hàng", "Other": "Khác",
              "unspecified": "chưa rõ nguyên nhân"}


def sr_remark(reason):
    return _("Điều chỉnh kiểm kê: {0}").format(_SR_REASON.get(reason or "unspecified", reason))


def _describe(r):
    """Diễn giải thẻ kho: chứng từ cũ ghi "Transfer Request …" / "Đổi trạng thái lô" chung chung → dùng lời tiếng Việt / ghi chú cụ thể."""
    p = r.purpose or ""
    if p.startswith("Transfer Request "):
        return _("Chuyển kho theo yêu cầu {0}").format(p[len("Transfer Request "):])
    # UX-R11-G4-04: mục đích phiếu kho cũ ghi tiếng Anh
    if p.startswith("Dispensing Request "):
        return _("Yêu cầu cấp phát {0}").format(p[len("Dispensing Request "):])
    if p.startswith("Write Off — Recall "):
        return _("Hủy theo lệnh thu hồi {0}").format(p[len("Write Off — Recall "):])
    # UX-R13-G2-04: phiếu xếp kệ / lấy hàng nhanh cũ ghi "Quick Putaway (UC-13)" → nhãn Việt, bỏ mã nội bộ
    if p.startswith("Quick Putaway"):
        return _("Xếp kệ nhanh")
    if p.startswith("Quick Picking"):
        return _("Lấy hàng nhanh")
    if p == "Material Issue":
        return _("Xuất kho")
    if p == "Đổi trạng thái lô" and r.remarks:
        return r.remarks
    rm = r.remarks or ""
    if rm.startswith("Stocktake adjustment: "):
        rm = sr_remark(rm[len("Stocktake adjustment: "):])
    if r.get("voucher_type") == "SC Consumption Record":
        rm = his_remark_vi(rm)
    return p or rm


def his_remark_vi(rm):
    """UX-R11-G4-04: diễn giải tiêu hao HIS cũ "HIS HIS lượt LK…" (nguồn tên "HIS" bị lặp) → "HIS lượt LK…"."""
    import re
    m = re.match(r"^HIS (\S+) lượt (.*)$", rm or "", re.S)
    if not m:
        return rm
    from supplycore.utils.his_consumption import his_remark
    return his_remark(m.group(1), m.group(2))


def _merge_bin_rows(rows):
    """UX-R12-G2-06: một dòng phiếu xuất / chuyển ghi sổ thành nhiều dòng sổ kho theo ô kệ (UX-R11-G2-01) → thẻ kho gộp lại
    theo dòng chứng từ (voucher_detail_no + kho + lô, cùng chiều nhập / xuất), ô liệt kê ở cột "Ô kệ": "B-01: 5, B-02: 1"."""
    merged, order = {}, []
    for r in rows:
        code = (frappe.get_cached_value("Bin Location", r.bin_location, "bin_code") or r.bin_location) if r.get("bin_location") else ""
        k = (r.voucher_type, r.voucher_no, r.voucher_detail_no, r.warehouse, r.batch, flt(r.qty_change) < 0) \
            if r.get("voucher_detail_no") else id(r)
        if k not in merged:
            merged[k] = frappe._dict(r, qty_change=0, stock_value_difference=0, _bins=[])
            order.append(k)
        m = merged[k]
        m.qty_change += flt(r.qty_change)
        m.stock_value_difference += flt(r.stock_value_difference)
        m._bins.append((code, abs(flt(r.qty_change))))
    out = []
    for k in order:
        m = merged[k]
        if any(c for c, _q in m._bins):
            m.bins = ", ".join(f"{c or _('chưa xếp ô')}: {_fq_vi(q)}" for c, q in m._bins) if len(m._bins) > 1 \
                else (m._bins[0][0] or "")
        out.append(m)
    return out


def _fq_vi(v):
    from supplycore.utils.printing import fmt_qty
    return fmt_qty(v)


@frappe.whitelist()
def stock_card(item, warehouse=None, batch=None, from_date=None, to_date=None, merge_temp=0):
    _check()
    from_date = getdate(from_date or add_days(nowdate(), -30))
    to_date = getdate(to_date or nowdate())
    wcond, params = _wh_filter(warehouse, merge_temp)
    params.update({"item": item, "f": from_date, "t": to_date})
    bcond = ""
    if batch:
        bcond = " AND sle.batch = %(b)s"
        params["b"] = batch
    from supplycore.utils.stock_count import blind_condition
    base = (f"sle.is_cancelled = 0 AND sle.item = %(item)s{wcond}{bcond}{warehouse_condition('sle.warehouse')}"
            + blind_condition("sle.warehouse"))  # UX-D4-12: không lộ tồn sổ kho đang đếm mù
    o = frappe.db.sql(f"""SELECT COALESCE(SUM(qty_change), 0), COALESCE(SUM(stock_value_difference), 0)
        FROM `tabSC Stock Ledger Entry` sle WHERE {base} AND sle.posting_date < %(f)s""", params)[0]
    rows = frappe.db.sql(f"""SELECT sle.posting_date, sle.posting_time, sle.voucher_type, sle.voucher_no, sle.warehouse, sle.batch,
            sle.qty_change, sle.valuation_rate, sle.stock_value_difference, sle.remarks, se.purpose, se.entry_type,
            sle.voucher_detail_no, sle.bin_location
        FROM `tabSC Stock Ledger Entry` sle LEFT JOIN `tabSC Stock Entry` se
            ON sle.voucher_type = 'SC Stock Entry' AND se.name = sle.voucher_no
        WHERE {base} AND sle.posting_date BETWEEN %(f)s AND %(t)s
        ORDER BY sle.posting_date, sle.posting_time, sle.creation, sle.name""", params, as_dict=True)  # UX-R7-G3-05: thứ tự ổn định
    rows = _merge_bin_rows(rows)  # UX-R12-G2-06
    if cint(merge_temp):
        # UX-V53-06: gộp kho tạm vào kho chính — bút toán chuyển nội bộ kho chính ↔ kho con triệt tiêu, kho hiện là kho chính
        parent = {w.name: (w.sc_parent_store or w.name) for w in frappe.get_all(
            "SC Warehouse", fields=["name", "sc_parent_store"], filters={"name": ["in", list({r.warehouse for r in rows}) or [""]]})}
        merged, order = {}, []
        for r in rows:
            k = (r.voucher_type, r.voucher_no, parent.get(r.warehouse, r.warehouse), r.batch)
            if k not in merged:
                merged[k] = frappe._dict(r, warehouse=k[2], qty_change=0, stock_value_difference=0)
                order.append(k)
            merged[k].qty_change += flt(r.qty_change)
            merged[k].stock_value_difference += flt(r.stock_value_difference)
        rows = [merged[k] for k in order if abs(flt(merged[k].qty_change)) > 1e-9 or abs(flt(merged[k].stock_value_difference)) > 0.5]
    bal_q, bal_v = flt(o[0]), flt(o[1])
    out = []
    for r in rows:
        bal_q += flt(r.qty_change)
        bal_v += flt(r.stock_value_difference)
        out.append({"date": r.posting_date, "voucher_type": r.voucher_type, "voucher_no": r.voucher_no,
                    "type": voucher_label(r.voucher_type), "warehouse": r.warehouse, "batch": r.batch,
                    "bins": r.get("bins") or "",  # UX-R12-G2-06: cột "Ô kệ" — "B-01: 5, B-02: 1"
                    "description": _describe(r), "in_qty": flt(r.qty_change) if r.qty_change > 0 else 0,
                    "out_qty": -flt(r.qty_change) if r.qty_change < 0 else 0, "balance_qty": bal_q,
                    "rate": flt(r.valuation_rate), "value": flt(r.stock_value_difference), "balance_value": bal_v})
    return {"item": item, "item_name": frappe.db.get_value("SC Item", item, "item_name"),
            "uom": frappe.db.get_value("SC Item", item, "uom"), "warehouse": warehouse, "batch": batch,
            "from_date": from_date, "to_date": to_date, "opening_qty": flt(o[0]), "opening_value": flt(o[1]),
            "in_qty": sum(r["in_qty"] for r in out), "out_qty": sum(r["out_qty"] for r in out),
            "closing_qty": bal_q, "closing_value": bal_v, "rows": out}


# ---------------------------------------------------------------------------
# R-02 Nhập xuất tồn
# ---------------------------------------------------------------------------
@frappe.whitelist()
def stock_movement(from_date, to_date, warehouse=None, item_group=None, by_batch=0, merge_temp=0, item=None):
    _check()
    wcond, params = _wh_filter(warehouse, merge_temp)
    params.update({"f": getdate(from_date), "t": getdate(to_date)})
    from supplycore.utils.stock_count import blind_condition
    cond = (f"sle.is_cancelled = 0 AND sle.posting_date <= %(t)s{wcond}{warehouse_condition('sle.warehouse')}"
            + blind_condition("sle.warehouse"))  # UX-D4-12
    if item_group:
        cond += " AND i.item_group = %(g)s"
        params["g"] = item_group
    if item:
        cond += " AND sle.item = %(item)s"
        params["item"] = item
    wh_col = "IFNULL(w.sc_parent_store, sle.warehouse)" if cint(merge_temp) else "sle.warehouse"
    group = f"sle.item, {wh_col}" + (", sle.batch" if cint(by_batch) else "")
    cat_cols = ",\n".join(
        f"SUM(CASE WHEN sle.posting_date >= %(f)s AND {CAT_SQL} = '{c}' THEN ABS(sle.qty_change) ELSE 0 END) {c}_qty, "
        f"SUM(CASE WHEN sle.posting_date >= %(f)s AND {CAT_SQL} = '{c}' THEN ABS(sle.stock_value_difference) ELSE 0 END) {c}_value"
        for c in CATS)
    rows = frappe.db.sql(f"""SELECT sle.item, i.item_name, i.uom, i.item_group, {wh_col} warehouse,
            {'sle.batch' if cint(by_batch) else 'NULL'} batch, IFNULL(w.sc_warehouse_role, 'Bình thường') warehouse_role,
            SUM(CASE WHEN sle.posting_date < %(f)s THEN sle.qty_change ELSE 0 END) opening_qty,
            SUM(CASE WHEN sle.posting_date < %(f)s THEN sle.stock_value_difference ELSE 0 END) opening_value,
            {cat_cols},
            SUM(sle.qty_change) closing_qty, SUM(sle.stock_value_difference) closing_value
        FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Item` i ON i.name = sle.item
        LEFT JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        LEFT JOIN `tabSC Stock Entry` se ON sle.voucher_type = 'SC Stock Entry' AND se.name = sle.voucher_no
        WHERE {cond} GROUP BY {group} ORDER BY i.item_name, warehouse LIMIT 20000""", params, as_dict=True)
    out = []
    for r in rows:
        r.in_qty = sum(flt(r[f"{c}_qty"]) for c in CATS if c.startswith("in_"))
        r.in_value = sum(flt(r[f"{c}_value"]) for c in CATS if c.startswith("in_"))
        r.out_qty = sum(flt(r[f"{c}_qty"]) for c in CATS if c.startswith("out_"))
        r.out_value = sum(flt(r[f"{c}_value"]) for c in CATS if c.startswith("out_"))
        # UX-V10-05: hết hàng mà còn giá trị (xuất âm / ghi lùi ngày tính theo đơn giá khác đơn giá nhập) → tách thành
        # "chênh lệch định giá" để tồn cuối = 0 ₫, vẫn giữ đầu + nhập − xuất + chênh lệch = cuối
        # Đầu kỳ cũng vậy, để tồn cuối kỳ trước = tồn đầu kỳ sau (AC02)
        # UX-V13-04: giữ số theo sổ để chân bảng đối chiếu được (đầu + nhập − xuất = cuối theo sổ = báo cáo Tồn kho — giá trị)
        r.ledger_opening_value, r.ledger_closing_value = flt(r.opening_value), flt(r.closing_value)
        gap = 0.0
        if abs(flt(r.opening_qty)) < 1e-9 and abs(flt(r.opening_value)) > 0.5:
            gap -= flt(r.opening_value)
            r.opening_value = 0
        r.closing_value = flt(r.closing_value) + gap
        if abs(flt(r.closing_qty)) < 1e-9 and abs(flt(r.closing_value)) > 0.5:
            gap -= flt(r.closing_value)
            r.closing_value = 0
        r.value_gap = gap
        if any(abs(flt(r[k])) > 1e-9 for k in ("opening_qty", "in_qty", "out_qty", "closing_qty")):
            out.append(r)
    return out


# ---------------------------------------------------------------------------
# R-03 Sử dụng theo khoa, R-04 Tồn theo hạn dùng
# ---------------------------------------------------------------------------
@frappe.whitelist()
def department_usage(from_date, to_date, department=None, item_group=None):
    _check()
    return usage_rows(from_date, to_date, department, item_group)


def usage_rows(from_date, to_date, department=None, item_group=None, scoped=True):
    """R-03 lõi (F18 dùng cùng số liệu cho cột "Sử dụng kỳ trước").
    HDND-XS-11: tiêu hao HIS (SC Consumption Record trừ kho khoa) cũng là sử dụng của khoa."""
    params = {"f": getdate(from_date), "t": getdate(to_date)}
    cond = "sle.is_cancelled = 0 AND sle.posting_date BETWEEN %(f)s AND %(t)s AND IFNULL(w.department, '') != ''"
    if department:
        cond += " AND w.department = %(d)s"
        params["d"] = department
    if item_group:
        cond += " AND i.item_group = %(g)s"
        params["g"] = item_group
    # HDND-XS-11: tiêu hao HIS tính ròng (bút toán đảo khi HIS hủy khác kỳ là dòng dương — trừ lại vào tiêu hao, không là "nhận")
    return frappe.db.sql(f"""SELECT w.department, sle.item, i.item_name, i.uom,
            SUM(CASE WHEN sle.qty_change > 0 AND sle.voucher_type != 'SC Consumption Record' THEN sle.qty_change ELSE 0 END) received_qty,
            SUM(CASE WHEN sle.voucher_type = 'SC Consumption Record' THEN -sle.qty_change
                     WHEN sle.qty_change < 0 AND sle.voucher_type IN ('SC Patient Dispensing', 'SC Stock Entry')
                     AND IFNULL(se.entry_type, '') != 'Material Transfer' THEN -sle.qty_change ELSE 0 END) consumed_qty,
            SUM(CASE WHEN sle.voucher_type = 'SC Consumption Record' THEN -sle.stock_value_difference
                     WHEN sle.qty_change < 0 AND sle.voucher_type IN ('SC Patient Dispensing', 'SC Stock Entry')
                     AND IFNULL(se.entry_type, '') != 'Material Transfer' THEN -sle.stock_value_difference ELSE 0 END) consumed_value,
            SUM(CASE WHEN sle.qty_change > 0 AND sle.voucher_type != 'SC Consumption Record' THEN sle.stock_value_difference ELSE 0 END) received_value
        FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        JOIN `tabSC Item` i ON i.name = sle.item
        LEFT JOIN `tabSC Stock Entry` se ON sle.voucher_type = 'SC Stock Entry' AND se.name = sle.voucher_no
        WHERE {cond}{warehouse_condition('sle.warehouse') if scoped else ''}
        GROUP BY w.department, sle.item ORDER BY w.department, consumed_value DESC""", params, as_dict=True)


@frappe.whitelist()
def stock_by_expiry(days=180, warehouse=None):
    _check()
    from supplycore.utils.stock_count import blind_condition
    wcond, params = _wh_filter(warehouse, 1)
    params["d"] = cint(days)
    rows = frappe.db.sql(f"""SELECT sle.item, i.item_name, i.uom, sle.batch, b.expiry_date, b.sc_batch_status, sle.warehouse,
            DATEDIFF(b.expiry_date, CURDATE()) days_left, SUM(sle.qty_change) qty, SUM(sle.stock_value_difference) value
        FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Batch` b ON b.name = sle.batch JOIN `tabSC Item` i ON i.name = sle.item
        WHERE sle.is_cancelled = 0 AND b.expiry_date <= DATE_ADD(CURDATE(), INTERVAL %(d)s DAY){wcond}{warehouse_condition('sle.warehouse')}{blind_condition('sle.warehouse')}
        GROUP BY sle.item, sle.batch, sle.warehouse HAVING qty > 0 ORDER BY b.expiry_date""", params, as_dict=True)
    # UX-V54-02: trạng thái theo vị trí — phần ở kho tạm (Chờ hủy, Biệt trữ…) ghi trạng thái của kho tạm
    from supplycore.utils.batch_status import status_at
    for r in rows:
        r.sc_batch_status = status_at(r.batch, r.warehouse)
    return rows


# ---------------------------------------------------------------------------
# In (PF-07, PF-17) và Excel
# ---------------------------------------------------------------------------
@frappe.whitelist()
def print_html(report, **filters):
    filters.pop("cmd", None)
    if report == "stock_card":
        data = stock_card(**filters)
        tpl = "templates/sc_print/pf07_stock_card.html"
    else:
        data = {"rows": stock_movement(**filters), **filters}
        tpl = "templates/sc_print/pf17_stock_movement.html"
    return frappe.render_template(tpl, {"data": data, "frappe": frappe})


# UX-R10-G4-07: Excel R-01..R-04 như R-05..R-07 — ngày là ô Date dd/mm/yyyy, tiền làm tròn đồng, số định dạng #,##0
def _vnd(v):
    return round(flt(v)) if v not in (None, "") else None


def _xdate(d):
    if not d:
        return None
    try:
        return getdate(d)
    except Exception:
        return str(d)


def _fmt_ws(ws):
    import datetime
    import decimal
    for row in ws.iter_rows(min_row=2):
        for c in row:
            if isinstance(c.value, decimal.Decimal):
                c.value = float(c.value)
            v = c.value
            if isinstance(v, bool):
                continue
            if isinstance(v, (datetime.date, datetime.datetime)):
                c.number_format = "dd/mm/yyyy"
            elif isinstance(v, float) and v == int(v):
                c.value = int(v)
                c.number_format = "#,##0"
            elif isinstance(v, int):
                c.number_format = "#,##0"
            elif isinstance(v, float):
                c.value = round(v, 3)
                c.number_format = "#,##0.###"


@frappe.whitelist()
def export_xlsx(report, **filters):
    filters.pop("cmd", None)
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    if report == "stock_card":
        if not filters.get("item"):
            frappe.throw(_("Chọn vật tư trước khi xuất thẻ kho"), title=_("Thiếu vật tư"))  # UX-V34-04
        d = stock_card(**filters)
        ws.title = "The kho"
        ws.append([f"THẺ KHO — {d['item']} {d['item_name'] or ''}", "", "", f"Kho: {d['warehouse'] or 'Tất cả'}"])
        ws.append(["Ngày", "Loại", "Số chứng từ", "Kho", "Lô", "Diễn giải", "Nhập", "Xuất", "Tồn", "Đơn giá", "Giá trị PS", "Giá trị tồn",
                   "Ô kệ"])  # UX-R12-G2-06
        ws.append(["", "", "", "", "", "Tồn đầu kỳ", "", "", d["opening_qty"], "", "", _vnd(d["opening_value"])])
        for r in d["rows"]:
            ws.append([_xdate(r["date"]), r["type"], r["voucher_no"], r["warehouse"], r["batch"] or "", r["description"],
                       r["in_qty"], r["out_qty"], r["balance_qty"], _vnd(r["rate"]), _vnd(r["value"]), _vnd(r["balance_value"]),
                       r.get("bins") or ""])
    elif report == "stock_movement":
        ws.title = "Nhap xuat ton"
        head = ["Mã", "Tên", "ĐVT", "Kho", "Lô", "Tồn đầu SL", "Tồn đầu GT", "Nhập mua SL", "Nhập chuyển SL", "Nhập khác SL",
                "Nhập SL", "Nhập GT", "Cấp phát SL", "Xuất chuyển SL", "Hủy SL", "Xuất khác SL", "Xuất SL", "Xuất GT",
                "Tồn cuối SL", "Tồn cuối GT"]
        ws.append(head)
        tot = [0] * 15
        for r in stock_movement(**filters):
            vals = [r.opening_qty, _vnd(r.opening_value), r.in_purchase_qty, r.in_transfer_qty, r.in_other_qty, r.in_qty,
                    _vnd(r.in_value), r.out_issue_qty, r.out_transfer_qty, r.out_disposal_qty, r.out_other_qty, r.out_qty,
                    _vnd(r.out_value), r.closing_qty, _vnd(r.closing_value)]
            ws.append([r.item, r.item_name, r.uom, r.warehouse, r.batch or ""] + vals)
            tot = [a + flt(b) for a, b in zip(tot, vals)]
        ws.append(["", "Cộng", "", "", ""] + tot)  # UX-V34-13: dòng tổng như trên màn hình
    elif report == "department_usage":  # UX-V34-13
        ws.title = "Su dung theo khoa"
        ws.append(["Khoa", "Mã", "Tên vật tư", "SL nhận", "SL tiêu hao", "Giá trị tiêu hao"])
        for r in department_usage(**filters):
            ws.append([r.get("department"), r.get("item"), r.get("item_name"), r.get("received_qty"), r.get("consumed_qty"),
                       _vnd(r.get("consumed_value"))])
    elif report == "stock_by_expiry":  # UX-V34-13
        ws.title = "Ton theo han dung"
        ws.append(["Mã", "Tên vật tư", "Lô", "Hạn dùng", "Còn (ngày)", "Trạng thái", "Kho", "Tồn", "Giá trị"])
        for r in stock_by_expiry(**filters):
            ws.append([r.get("item"), r.get("item_name"), r.get("batch"), _xdate(r.get("expiry_date")), r.get("days_left"),
                       r.get("sc_batch_status"), r.get("warehouse"), r.get("qty"), _vnd(r.get("value"))])
    else:
        frappe.throw(_("Báo cáo không hỗ trợ xuất Excel"))
    _fmt_ws(ws)  # UX-R10-G4-07
    from supplycore.utils.safe_export import harden_wb
    harden_wb(wb)  # UX-V31-D19-01
    buf = io.BytesIO()
    wb.save(buf)
    frappe.response["filename"] = f"{report}_{nowdate()}.xlsx"
    frappe.response["filecontent"] = buf.getvalue()
    frappe.response["type"] = "binary"


@frappe.whitelist()
def report_warehouses():
    """UX-V53-07: kho cho ô chọn của báo cáo kho — theo phạm vi người dùng (None trong scope = toàn viện)."""
    from supplycore.utils.scope import allowed_warehouses
    whs = allowed_warehouses()
    filters = {"is_group": 0, "disabled": 0}
    if whs is not None:
        if not whs:
            return {"warehouses": [], "restricted": True, "empty": True}
        filters["name"] = ["in", whs + [w.name for w in frappe.get_all("SC Warehouse", filters={"sc_parent_store": ["in", whs]})]]
    return {"warehouses": frappe.get_all("SC Warehouse", filters=filters, fields=["name"], limit=500, ignore_permissions=True),
            "restricted": whs is not None, "empty": False}
