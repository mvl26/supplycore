"""F17 — Kiểm soát đơn đặt hàng theo hợp đồng và báo giá.

Mỗi dòng PO có nguồn: Hợp đồng (dòng FC Item) / Báo giá (dòng SC Supplier Quotation Item) / Khẩn cấp.
- prepare_po (before_validate): gợi ý dòng hợp đồng, khóa đơn giá theo nguồn (BR02), tính phần tùy chọn (E1)
- validate_po (validate): cùng NCC (BR04, BR07), lượng còn lại (BR03, AC01), hiệu lực (E2), báo giá còn hạn (BR06)
- before_submit_po: không submit dòng thiếu nguồn (BR01)
- recalc_fc: ordered_qty / remaining_qty / qty_received / option_qty_used của dòng hợp đồng (AC02, AC04)
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, nowdate, now

from supplycore.utils import settings

CONTRACT, QUOTE, EMERGENCY, UNKNOWN = "Hợp đồng", "Báo giá", "Khẩn cấp", "Chưa xác định nguồn"
EMERGENCY_DAYS = 15
MAX_OPTION_PCT = 30


# ---------------------------------------------------------------------------
# Dòng hợp đồng
# ---------------------------------------------------------------------------
def option_cap_total(row):
    """HDND-B-08: tổng phần tùy chọn mua thêm của dòng (gồm phần đã dùng trên đơn và đã kích hoạt bằng phụ lục) —
    MỘT cách tính cho kiểm đơn, phụ lục và báo cáo: % × SL sau phụ lục (SL hợp đồng hiện tại trừ phần tùy chọn đã kích hoạt),
    không vượt trần gốc SL gốc × (1 + %). Phụ lục giảm SL → tùy chọn giảm theo."""
    pct = flt(row.get("option_pct")) / 100
    act = flt(row.get("option_activated_qty"))
    base_now = max(0.0, flt(row.get("contract_qty")) - act)
    total = base_now * pct
    orig = flt(row.get("original_qty"))
    if orig:
        total = min(total, max(0.0, orig * (1 + pct) - base_now))
    return total


def option_left(row):
    """FC-OPT-ADD: SL mua thêm còn được của dòng = tổng tùy chọn − đã dùng trên đơn − đã kích hoạt bằng phụ lục."""
    if not flt(row.get("option_pct")):
        return 0.0
    return max(0.0, option_cap_total(row) - flt(row.get("option_qty_used")) - flt(row.get("option_activated_qty")))


def added_rows(fc_name):
    """FC-OPT-ADD: dòng hợp đồng thêm bằng phụ lục "Thêm mặt hàng" — ngoài hạn mức giá trị gốc của hợp đồng."""
    if not fc_name:
        return set()
    return set(frappe.get_all("FC Item", filters={"parent": fc_name, "parenttype": "Framework Contract", "added_by_amendment": 1},
                              pluck="name"))


def split_totals(items):
    """FC-OPT-ADD: (giá trị gốc = hạn mức, giá trị bổ sung theo phụ lục, giá trị mua thêm tối đa theo % tùy chọn)."""
    base = added = opt = 0.0
    for r in items or []:
        amt = flt(r.get("contract_qty")) * flt(r.get("unit_price"))
        if cint(r.get("added_by_amendment")):
            added += amt
        else:
            base += amt
            opt += option_cap_total(r) * flt(r.get("unit_price"))
    return base, added, opt


def fc_row(name):
    if not name:
        return None
    r = frappe.db.sql("""SELECT fi.name, fi.parent fc, fi.idx, fi.item_code, fi.item_name, fi.uom, fi.contract_qty, fi.ordered_qty, fi.unit_price,
            IFNULL(fi.option_pct, 0) option_pct, IFNULL(fi.option_qty_used, 0) option_qty_used,
            IFNULL(fi.original_qty, 0) original_qty, IFNULL(fi.option_activated_qty, 0) option_activated_qty,
            IFNULL(fi.added_by_amendment, 0) added_by_amendment,
            fc.supplier, fc.status, fc.docstatus, fc.valid_from, fc.valid_to, fc.contract_number
        FROM `tabFC Item` fi JOIN `tabFramework Contract` fc ON fc.name = fi.parent WHERE fi.name = %s""", name, as_dict=True)
    return r[0] if r else None


def ordered_elsewhere(fc_item, exclude_po=None, lock=False):
    """SL đã đặt trên PO đã submit (không tính PO hủy, không tính PO đang sửa) + RO Approved chưa chuyển.
    lock=True: đọc có khóa (NT-05 — REPEATABLE-READ: đọc thường sau khi chờ khóa vẫn thấy ảnh chụp cũ)."""
    # HDND-A-05: SL đơn quy về ĐVT của dòng hợp đồng (dòng đơn khác ĐVT); dòng cũ chưa có hệ số coi như cùng ĐVT
    cf = _fc_cf(fc_item)
    q = frappe.db.sql("""SELECT COALESCE(SUM((poi.qty - IFNULL(poi.sc_closed_qty, 0)) * IFNULL(NULLIF(poi.conversion_factor, 0), %s) / %s), 0),
            COALESCE(SUM(poi.sc_option_qty), 0)
        FROM `tabSC Purchase Order Item` poi JOIN `tabSC Purchase Order` po ON po.name = poi.parent
        WHERE poi.sc_fc_item = %s AND po.docstatus = 1 AND po.name != %s""" + (" LOCK IN SHARE MODE" if lock else ""),
                      (cf, cf, fc_item, exclude_po or ""))[0]
    return flt(q[0]), flt(q[1])


def lock_fc_rows(names):
    """NT-05: khóa các dòng hợp đồng (FOR UPDATE, thứ tự tên cố định để tránh khóa chéo) và trả giá trị mới nhất."""
    names = sorted({n for n in names if n})
    if not names:
        return {}
    rows = frappe.db.sql("""SELECT name, contract_qty, IFNULL(option_pct, 0) option_pct, IFNULL(original_qty, 0) original_qty,
            IFNULL(option_activated_qty, 0) option_activated_qty FROM `tabFC Item` WHERE name IN %s ORDER BY name FOR UPDATE""",
                         (tuple(names),), as_dict=True)
    return {r.name: r for r in rows}


def suggest_fc_item(item, supplier, on_date, framework_contract=None, option=False):
    """Luồng chính (2): cùng vật tư (mã gốc hoặc mã cỡ của dòng — F39), NCC, còn hiệu lực, còn số lượng;
    nhiều HĐ thì hết hạn sớm hơn trước."""
    from supplycore.utils.contract_rows import resolve_fc_row
    return resolve_fc_row(item, supplier, on_date, framework_contract, option=option)


def _n(v):
    """Số lượng kiểu Việt Nam: 47.150 / 12,5."""
    v = flt(v)
    if abs(v - round(v)) < 1e-9:
        return "{:,.0f}".format(v).replace(",", ".")
    return "{:,.3f}".format(v).rstrip("0").replace(",", "X").replace(".", ",").replace("X", ".")


def quotation_row(name):
    if not name:
        return None
    r = frappe.db.sql("""SELECT qi.name, qi.parent quotation, qi.item, qi.rate, qi.qty, qi.uom, q.supplier, q.docstatus,
            q.approval_status, q.valid_till, q.status FROM `tabSC Supplier Quotation Item` qi
        JOIN `tabSC Supplier Quotation` q ON q.name = qi.parent WHERE qi.name = %s""", name, as_dict=True)
    return r[0] if r else None


def quotation_status(q):
    if q.docstatus == 2:
        return "Hủy"
    if q.docstatus == 1:
        return "Hết hạn" if q.valid_till and getdate(q.valid_till) < getdate(nowdate()) else "Đã duyệt"
    # UX-V47-09: báo giá nháp đã quá hạn hiệu lực → "Hết hạn" (không trình duyệt được)
    if q.valid_till and getdate(q.valid_till) < getdate(nowdate()):
        return "Hết hạn"
    return {"Chờ duyệt": "Chờ duyệt"}.get(q.get("approval_status"), "Nháp")


# ---------------------------------------------------------------------------
# PO
# ---------------------------------------------------------------------------
def _law():
    return settings.apply_procurement_law()


def fc_inactive_reason(fc_name, on=None):
    """HDND-B-07: lý do hợp đồng không dùng được để đặt hàng (None = đang hiệu lực)."""
    if not fc_name:
        return None
    fc = frappe.db.get_value("Framework Contract", fc_name, ["docstatus", "status", "valid_from", "valid_to", "contract_number"],
                             as_dict=True)
    if not fc:
        return None
    on = getdate(on or nowdate())
    dmy = lambda d: getdate(d).strftime("%d/%m/%Y")
    label = fc.contract_number or fc_name
    if fc.docstatus != 1:
        why = _("chưa ký / chưa duyệt") if fc.docstatus == 0 else _("đã hủy")
    elif fc.status == "Liquidated":
        why = _("đã thanh lý")
    elif fc.status == "Terminated":
        why = _("đã chấm dứt")
    elif fc.valid_to and getdate(fc.valid_to) < on:
        why = _("hết hạn từ {0}").format(dmy(fc.valid_to))
    elif fc.valid_from and getdate(fc.valid_from) > on:
        why = _("chưa đến ngày hiệu lực {0}").format(dmy(fc.valid_from))
    elif fc.status != "Active":
        why = _("không ở trạng thái hiệu lực ({0})").format(fc.status)
    else:
        return None
    return _("hợp đồng {0} không còn hiệu lực — {1} (F17-E2)").format(label, why)


def prepare_po(doc, method=None):
    if doc.docstatus != 0:
        return
    from supplycore.utils.item_master import rate_in_uom
    on = doc.transaction_date or nowdate()
    typed = {r.idx: flt(r.rate) for r in doc.get("items") or []}
    for r in doc.get("items") or []:
        if not r.item:
            continue
        if not r.sc_source_type or r.sc_source_type == UNKNOWN and doc.is_new():
            r.sc_source_type = QUOTE if r.sc_supplier_quotation else CONTRACT
        if r.sc_source_type == CONTRACT:
            from supplycore.utils.contract_rows import item_in_row, size_label
            row = fc_row(r.sc_fc_item)
            # F39: mã trên đơn là mã gốc hoặc một mã cỡ của dòng hợp đồng
            if not row or not item_in_row(row.name, r.item) or row.supplier != doc.supplier:
                r.sc_fc_item = suggest_fc_item(r.item, doc.supplier, on, doc.get("framework_contract"))
                if not r.sc_fc_item and r.get("sc_use_option"):  # UX-R12-G1-02
                    r.sc_fc_item = suggest_fc_item(r.item, doc.supplier, on, doc.get("framework_contract"), option=True)
                row = fc_row(r.sc_fc_item)
            elif fc_inactive_reason(row.fc, on) and not (
                    row.status == "Exhausted" and (cint(row.get("added_by_amendment")) or r.get("sc_use_option"))
                    and getdate(row.valid_from) <= getdate(on) <= getdate(row.valid_to)):  # UX-R12-G1-02 / FC-OPT-ADD
                # HDND-B-07: dòng gắn hợp đồng hết hạn / thanh lý → tìm hợp đồng khác còn hiệu lực và BÁO rõ (trước bỏ lặng lẽ)
                why = fc_inactive_reason(row.fc, on)
                r.sc_fc_item = suggest_fc_item(r.item, doc.supplier, on, None)
                row = fc_row(r.sc_fc_item)
                frappe.msgprint(_("Dòng {0} ({1}): {2}. {3}").format(
                    r.idx, r.item, why, _("Đã chuyển sang hợp đồng {0}.").format(row.contract_number) if row
                    else _("Dòng chưa có nguồn — chọn hợp đồng / báo giá khác hoặc nguồn Khẩn cấp kèm lý do.")),
                    title=_("Hợp đồng không còn hiệu lực"), indicator="orange")
            if r.meta.has_field("sc_size_label"):
                r.sc_size_label = size_label(row.name, r.item) if row else None
            if row:
                from supplycore.utils.contract_amendment import rate_on
                r.sc_framework_contract = row.fc
                r.sc_contract_rate = rate_on(row.name, on)  # F16-BR04: giá theo phụ lục có hiệu lực tại ngày PO
                # HDND-A-05: dòng đơn khác ĐVT của dòng hợp đồng → đơn giá theo ĐVT của dòng đơn
                r.sc_contract_rate = rate_in_uom(r.item, r.sc_contract_rate, row.uom, r.uom)
                r.rate = r.sc_contract_rate  # BR02: đơn giá = đơn giá nguồn
            else:
                r.sc_framework_contract = r.sc_contract_rate = None
        elif r.sc_source_type == QUOTE:
            r.sc_fc_item = r.sc_framework_contract = None
            if r.meta.has_field("sc_size_label"):
                r.sc_size_label = None
            q = quotation_row(r.sc_quotation_item)
            if not q or q.item != r.item or (r.sc_supplier_quotation and q.quotation != r.sc_supplier_quotation):
                r.sc_quotation_item = frappe.db.get_value("SC Supplier Quotation Item",
                                                          {"parent": r.sc_supplier_quotation, "item": r.item}) \
                    if r.sc_supplier_quotation else None
                q = quotation_row(r.sc_quotation_item)
            if q:
                r.sc_supplier_quotation = q.quotation
                r.sc_contract_rate = rate_in_uom(r.item, q.rate, q.uom, r.uom)  # HDND-A-05
                r.rate = r.sc_contract_rate
        else:
            r.sc_fc_item = r.sc_framework_contract = r.sc_quotation_item = None
            r.sc_contract_rate = None
    # UX-R03: báo khi đơn giá người dùng gõ bị trả về giá nguồn — trước đây đổi lặng lẽ
    reset = [r for r in doc.get("items") or [] if r.item and r.sc_contract_rate is not None and typed.get(r.idx)
             and abs(typed[r.idx] - flt(r.rate)) > 0.005]
    if reset:
        frappe.msgprint("<br>".join(_("Dòng {0} ({1}): đơn giá lấy theo {2}: {3} — không dùng {4} đã nhập").format(
            r.idx, r.item, _("hợp đồng") if r.sc_source_type == CONTRACT else _("báo giá"),
            frappe.format(r.rate, "Currency"), frappe.format(typed[r.idx], "Currency")) for r in reset),
            title=_("Đơn giá theo nguồn"), indicator="orange")
    # một hợp đồng duy nhất → điền header (tương thích báo cáo cũ dùng framework_contract)
    fcs = {r.sc_framework_contract for r in doc.items if r.sc_framework_contract}
    if len(fcs) == 1 and not doc.get("framework_contract") and _law():
        doc.framework_contract = fcs.pop()


def validate_po(doc, method=None):
    if doc.docstatus != 0:
        return
    on = getdate(doc.transaction_date or nowdate())
    law = _law()
    by_fc = {}
    for r in doc.get("items") or []:
        if not r.item:
            continue
        r.sc_option_qty = 0
        if r.sc_source_type == CONTRACT and r.sc_fc_item:
            row = fc_row(r.sc_fc_item)
            if row.supplier != doc.supplier:  # BR04 / BR07
                frappe.throw(_("Dòng {0}: NCC của hợp đồng {1} là {2}, khác NCC của đơn mua").format(r.idx, row.contract_number, row.supplier))
            # FC-OPT-ADD: dòng thêm theo phụ lục không bị hết hạn mức giá trị gốc (hợp đồng "Exhausted") chặn
            # UX-R12-G1-02: hết hạn mức gốc nhưng dòng còn phần mua thêm theo % (tích "Dùng tùy chọn mua thêm") → vẫn đặt được
            ok_status = ("Active", "Exhausted") if cint(row.get("added_by_amendment")) or (
                r.get("sc_use_option") and option_left(frappe.db.get_value("FC Item", r.sc_fc_item,
                    ["option_pct", "contract_qty", "original_qty", "option_activated_qty", "option_qty_used"], as_dict=True) or {}) > 0
            ) else ("Active",)
            if row.docstatus != 1 or row.status not in ok_status or not (getdate(row.valid_from) <= on <= getdate(row.valid_to)):
                frappe.throw(_("Dòng {0}: hợp đồng {1} không còn hiệu lực (F17-E2)").format(r.idx, row.contract_number))
            by_fc.setdefault(r.sc_fc_item, []).append(r)
        elif r.sc_source_type == QUOTE and r.sc_quotation_item:
            q = quotation_row(r.sc_quotation_item)
            if q.supplier != doc.supplier:
                frappe.throw(_("Dòng {0}: báo giá {1} của NCC khác").format(r.idx, q.quotation))
            if q.docstatus != 1:
                frappe.throw(_("Dòng {0}: báo giá {1} chưa được duyệt").format(r.idx, q.quotation))
            if q.valid_till and getdate(q.valid_till) < on:  # BR06
                frappe.throw(_("Dòng {0}: báo giá {1} hết hiệu lực từ {2}").format(
                    r.idx, q.quotation, getdate(q.valid_till).strftime("%d/%m/%Y")))
        elif r.sc_source_type == EMERGENCY and not (r.sc_emergency_reason or "").strip():
            frappe.throw(_("Dòng {0}: mua khẩn cấp phải nhập lý do").format(r.idx))
    # BR03 / E1 / AC01: gộp theo dòng hợp đồng — F39: mọi mã cỡ của dòng trừ vào khối lượng chung
    check_rows(doc, by_fc, law)
    doc.sc_requires_executive = 1 if any(flt(r.sc_option_qty) > 0 or r.sc_source_type == EMERGENCY
                                         for r in doc.items) else 0
    _warn_off_contract_limit(doc)


def _size_breakdown(rows):
    """"cỡ 6.5 (GT-65): 2.000; cỡ 7.0 (GT-70): 8.000" — số đang đặt theo từng mã trên đơn (NT-05 thông báo)."""
    from supplycore.utils.contract_rows import size_label
    per = {}
    for x in rows:
        per[x.item] = per.get(x.item, 0) + flt(x.qty)
    parts = []
    for item, q in per.items():
        lbl = size_label(rows[0].sc_fc_item, item)
        parts.append((_("cỡ {0} ({1})").format(lbl, item) if lbl else item) + ": " + _n(q))
    return "; ".join(parts)


def _in_fc_uom(x, row):
    """HDND-A-05: SL dòng đơn theo ĐVT của dòng hợp đồng (đơn đặt Hộp, hợp đồng tính Cái → × 100)."""
    if not row.get("uom") or not x.get("uom") or x.uom == row.uom:
        return flt(x.qty)
    from supplycore.utils.item_master import safe_factor
    return flt(x.qty) * safe_factor(x.item, x.uom) / safe_factor(x.item, row.uom)


def _fc_cf(fc_item):
    """HDND-A-05: hệ số quy đổi ĐVT của dòng hợp đồng (theo ĐVT gốc của vật tư)."""
    from supplycore.utils.item_master import safe_factor
    r = frappe.db.get_value("FC Item", fc_item, ["item_code", "uom"], as_dict=True)
    return safe_factor(r.item_code, r.uom) if r else 1.0


def check_rows(doc, by_fc=None, law=None, lock=True):
    """BR03 / E1 / AC01 / F39 NT-03..05: tổng SL mọi mã (gốc + cỡ) của cùng dòng hợp đồng trên đơn ≤ còn lại chung.
    Khóa các dòng hợp đồng liên quan (FOR UPDATE) rồi đọc SL đã đặt bằng đọc có khóa — hai đơn phát hành cùng lúc
    không cùng lọt khối lượng. Gọi khi lưu (validate_po) và khi trình duyệt / phát hành (sc_purchase_order)."""
    if law is None:
        law = _law()
    if by_fc is None:
        by_fc = {}
        for r in doc.get("items") or []:
            if r.item and r.sc_source_type == CONTRACT and r.sc_fc_item:
                by_fc.setdefault(r.sc_fc_item, []).append(r)
    locked = lock_fc_rows(by_fc.keys()) if lock else {}
    for fc_item, rows in by_fc.items():
        row = fc_row(fc_item)
        if not row:
            continue
        row.update({k: v for k, v in (locked.get(fc_item) or {}).items() if k != "name"})
        done, opt_used = ordered_elsewhere(fc_item, doc.name, lock=lock)
        base_left = max(0.0, flt(row.contract_qty) - (done - opt_used))
        # F16-BR01: phần tùy chọn tính trên SL gốc, trừ phần đã kích hoạt bằng phụ lục
        # HDND-B-08: cùng cơ sở với báo cáo thực hiện / phụ lục (SL sau phụ lục)
        opt_cap = option_cap_total(row) - opt_used - flt(row.option_activated_qty) if law else 0
        need = sum(_in_fc_uom(x, row) for x in rows)  # HDND-A-05: quy về ĐVT của dòng hợp đồng
        for x in rows:
            x.sc_remaining_before = base_left
            x.sc_option_qty = 0
        if need <= base_left + 1e-9:
            continue
        over = need - base_left
        what = _("{0} ({1}), dòng {2} của hợp đồng {3}").format(row.item_name or row.item_code, row.item_code, row.idx,
                                                               row.contract_number)
        multi = len({x.item for x in rows}) > 1 or any(x.item != row.item_code for x in rows)
        detail = (" " + _("Đang đặt theo cỡ: {0}.").format(_size_breakdown(rows))) if multi else ""
        if flt(row.option_pct) > 0 and law and any(x.sc_use_option for x in rows):
            if over > opt_cap + 1e-9:
                frappe.throw(_("Vật tư {0} vượt cả phần tùy chọn: còn {1} (còn lại chung của dòng), tùy chọn còn {2}, đơn này đặt {3}.{4}")
                             .format(what, _n(base_left), _n(max(opt_cap, 0)), _n(need), detail),
                             title=_("Vượt số lượng hợp đồng (F17-BR03)"))
            rows[-1].sc_option_qty = over
            continue
        frappe.throw(_("Vật tư {0}: còn {1} (còn lại chung của dòng, mọi cỡ), đơn này đặt {2}.{3}{4}").format(
            what, _n(base_left), _n(need), detail,
            (" " + _("Tích \"Dùng tùy chọn mua thêm\" để dùng phần tùy chọn {0:g}% (còn {1}).").format(
                flt(row.option_pct), _n(max(opt_cap, 0)))) if flt(row.option_pct) > 0 and law else ""),
            title=_("Vượt số lượng hợp đồng (F17-BR03)"))
    if any(flt(r.get("sc_option_qty")) > 0 for r in doc.get("items") or []):
        doc.sc_requires_executive = 1


def _warn_off_contract_limit(doc):
    """Ngoài thầu (4): cộng dồn giá trị mua theo báo giá của vật tư trong năm, cảnh báo vượt hạn mức."""
    limit = flt(settings.get("off_contract_annual_limit"))
    if not limit:
        return
    year = getdate(doc.transaction_date or nowdate()).year
    for r in doc.items:
        if r.sc_source_type not in (QUOTE, EMERGENCY):
            continue
        done = flt(frappe.db.sql("""SELECT COALESCE(SUM(poi.amount), 0) FROM `tabSC Purchase Order Item` poi
            JOIN `tabSC Purchase Order` po ON po.name = poi.parent WHERE poi.item = %s AND po.docstatus = 1
            AND poi.sc_source_type IN ('Báo giá', 'Khẩn cấp') AND YEAR(po.transaction_date) = %s AND po.name != %s""",
                                   (r.item, year, doc.name or ""))[0][0])
        if done + flt(r.amount) > limit:
            frappe.msgprint(_("Vật tư {0}: mua ngoài thầu năm {1} lên {2} ₫, vượt hạn mức {3} ₫").format(  # HDND-B-14
                r.item, year, _n(done + flt(r.amount)), _n(limit)), indicator="orange", alert=True)


def before_submit_po(doc, method=None):
    """BR01: không submit PO có dòng thiếu nguồn (trừ Khẩn cấp). E5 / F01-AC02: không áp Luật Đấu thầu (bệnh viện tư)
    → PO không gắn nguồn vẫn submit được."""
    if not _law():
        return
    bad = [r for r in doc.items if r.sc_source_type == UNKNOWN
           or (r.sc_source_type == CONTRACT and not r.sc_fc_item)
           or (r.sc_source_type == QUOTE and not r.sc_quotation_item)]
    if bad:
        # HDND-B-07: đầu đơn gắn hợp đồng hết hạn / thanh lý → nói rõ lý do thay vì "chưa có nguồn" chung chung
        head_why = fc_inactive_reason(doc.get("framework_contract"), doc.transaction_date)
        frappe.throw("<br>".join(_("Dòng {0} {1}: chưa có nguồn ({2})").format(
            r.idx, r.item, (head_why or _("không tìm thấy dòng hợp đồng còn hiệu lực, còn số lượng"))
            if r.sc_source_type == CONTRACT else r.sc_source_type) for r in bad)
            + ". <br>" + _("Chọn hợp đồng / báo giá cho dòng, hoặc đổi nguồn sang \"Khẩn cấp\" kèm lý do."),  # UX-V39-08
            title=_("Dòng đơn mua thiếu nguồn (F17-BR01)"))


def on_po_change(doc, method=None):
    """Submit / hủy PO → tính lại dòng hợp đồng (AC02, AC04) và SL đã đặt của báo giá."""
    for fc in {r.sc_framework_contract for r in doc.items if r.sc_framework_contract}:
        recalc_fc(fc)
    for q in {r.sc_supplier_quotation for r in doc.items if r.sc_supplier_quotation}:
        for qi in frappe.get_all("SC Supplier Quotation Item", filters={"parent": q}, pluck="name"):
            n = frappe.db.sql("""SELECT COALESCE(SUM(poi.qty), 0) FROM `tabSC Purchase Order Item` poi
                JOIN `tabSC Purchase Order` po ON po.name = poi.parent WHERE poi.sc_quotation_item = %s AND po.docstatus = 1""", qi)[0][0]
            frappe.db.set_value("SC Supplier Quotation Item", qi, "qty_ordered", flt(n), update_modified=False)


def on_pr_change(doc, method=None):
    fcs = set(frappe.db.sql_list("""SELECT DISTINCT poi.sc_framework_contract FROM `tabSC Purchase Order Item` poi
        WHERE poi.name IN %s AND IFNULL(poi.sc_framework_contract, '') != ''""",
                                 (tuple(r.po_item_ref for r in doc.items if r.get("po_item_ref")) or ("",),)))
    if doc.get("purchase_order"):
        fcs |= set(frappe.db.sql_list("""SELECT DISTINCT sc_framework_contract FROM `tabSC Purchase Order Item`
            WHERE parent = %s AND IFNULL(sc_framework_contract, '') != ''""", doc.purchase_order))
    for fc in fcs:
        recalc_fc(fc)


def used_at_current_price(fc_name, exclude_po=None, lock=False, added=False):
    """HDND-B-01 / NT-14: giá trị đã dùng của hợp đồng quy về giá hiện hành của dòng — cùng cơ sở với total_value
    (Σ SL hợp đồng × đơn giá hiện hành, phụ lục đổi giá tính lại theo cách này). Còn lại = total_value − kết quả
    = Σ (SL còn lại × giá mới); trước đây trừ phần đã dùng theo giá lúc đặt → sau phụ lục giảm giá còn lại bị hụt.
    Dòng đơn / lệnh gọi hàng không tìm được dòng hợp đồng → tính theo thành tiền. Trả (theo giá hiện hành, theo giá lúc đặt).
    UX-R12-G1-04: added=True → chỉ tính các dòng thêm theo phụ lục "Thêm mặt hàng" (cùng cách tính, cho giá trị bổ sung)."""
    from supplycore.utils.contract_rows import find_row
    rows = {r.name: r for r in frappe.get_all("FC Item", filters={"parent": fc_name, "parenttype": "Framework Contract"},
                                              fields=["name", "unit_price", "item_code", "uom", "added_by_amendment"])}
    # FC-OPT-ADD: dòng thêm theo phụ lục không trừ vào hạn mức giá trị gốc (total_value)
    extra = {k for k, r in rows.items() if cint(r.added_by_amendment)}
    cfs = {}

    def cf(row_name):
        if row_name not in cfs:
            cfs[row_name] = _fc_cf(row_name)
        return cfs[row_name]

    tail = " LOCK IN SHARE MODE" if lock else ""
    cur = at_order = 0.0
    for poi_row, item, qty, cfx, amount in frappe.db.sql("""SELECT IFNULL(poi.sc_fc_item, ''), poi.item,
            poi.qty - IFNULL(poi.sc_closed_qty, 0), poi.conversion_factor, poi.amount - IFNULL(poi.sc_closed_qty, 0) * poi.rate
        FROM `tabSC Purchase Order Item` poi JOIN `tabSC Purchase Order` po ON po.name = poi.parent
        WHERE po.docstatus = 1 AND po.name != %(me)s AND (poi.sc_framework_contract = %(fc)s
              OR (IFNULL(poi.sc_fc_item, '') = '' AND po.framework_contract = %(fc)s))""" + tail,
                                                         {"fc": fc_name, "me": exclude_po or ""}):
        key = poi_row if poi_row in rows else find_row(fc_name, item)
        if (key in extra) != bool(added):  # UX-R12-G1-04
            continue
        at_order += flt(amount)
        if key in rows:
            c = cf(key)
            cur += flt(qty) * (flt(cfx) or c) / c * flt(rows[key].unit_price)
        else:
            cur += flt(amount)
    for ro_row, item, qty, amount in frappe.db.sql("""SELECT IFNULL(roi.fc_item, ''), roi.item_code, roi.qty, roi.amount
        FROM `tabRO Item` roi JOIN `tabRelease Order` ro ON ro.name = roi.parent
        WHERE ro.framework_contract = %s AND ro.docstatus = 1 AND ro.status = 'Approved'""" + tail, fc_name):
        key = ro_row if ro_row in rows else find_row(fc_name, item)
        if (key in extra) != bool(added):  # UX-R12-G1-04
            continue
        at_order += flt(amount)
        cur += flt(qty) * flt(rows[key].unit_price) if key in rows else flt(amount)
    return cur, at_order


def amended_totals(fc_name, items, exclude_po=None, lock=False):
    """UX-R11-G1-01: giá trị hợp đồng sau phụ lục đổi giá = phần đã đặt theo giá đã đặt + SL còn lại × giá mới.
    = Σ SL hợp đồng × giá hiện hành (hạn mức gốc) + (đã dùng theo giá lúc đặt − đã dùng quy theo giá hiện hành).
    Trả (total_value, đã dùng theo giá lúc đặt, còn lại khả dụng = total − đã dùng = Σ SL còn lại × giá mới).
    Trước đây total_value = Σ SL × giá mới còn "đã sử dụng" theo giá cũ → vượt 100%, còn lại âm."""
    base = split_totals(items)[0]
    cur, at_order = used_at_current_price(fc_name, exclude_po, lock)
    # UX-R13-G1-02: phần mua thêm theo % tùy chọn (sc_option_qty) nằm trong option_max_value, không ăn vào hạn mức gốc →
    # còn lại = base − (đã dùng − phần tùy chọn); cùng cách _lock_and_check_fc (total − (đã dùng − option_value_used))
    opt = option_value_used(fc_name, exclude_po, lock) if fc_name else 0.0
    return base + (at_order - cur), at_order, base - cur + opt


def amended_added_totals(fc_name, items, exclude_po=None, lock=False):
    """UX-R12-G1-04: giá trị bổ sung theo phụ lục "Thêm mặt hàng" sau phụ lục đổi giá dòng thêm — cùng cách với
    amended_totals: phần đã đặt theo giá đã đặt + SL còn lại × giá mới. Trả (giá trị bổ sung, đã đặt theo giá lúc đặt)."""
    added = split_totals(items)[1]
    cur, at_order = used_at_current_price(fc_name, exclude_po, lock, added=True)
    return added + (at_order - cur), at_order


def option_value_used(fc_name, exclude_po=None, lock=False):
    """UX-R12-G1-02: giá trị phần mua thêm theo % tùy chọn (sc_option_qty) trên các đơn đã phát hành của các dòng gốc —
    theo giá lúc đặt (cùng cơ sở "đã dùng theo giá lúc đặt" của amended_totals). Phần này nằm trong option_max_value,
    không ăn vào hạn mức giá trị gốc."""
    extra = added_rows(fc_name)
    out = 0.0
    for fc_item, opt, rate, cfx in frappe.db.sql("""SELECT IFNULL(poi.sc_fc_item, ''), poi.sc_option_qty, poi.rate, poi.conversion_factor
            FROM `tabSC Purchase Order Item` poi JOIN `tabSC Purchase Order` po ON po.name = poi.parent
            WHERE po.docstatus = 1 AND po.name != %(me)s AND poi.sc_framework_contract = %(fc)s
              AND IFNULL(poi.sc_option_qty, 0) > 0""" + (" LOCK IN SHARE MODE" if lock else ""),
                                                  {"fc": fc_name, "me": exclude_po or ""}):
        if fc_item in extra:
            continue
        out += option_row_value(fc_item, opt, rate, cfx)
    return out


def option_row_value(fc_item, opt_qty, rate, cfx):
    """UX-R12-G1-02: giá trị SL tùy chọn (ĐVT dòng hợp đồng) theo đơn giá dòng đơn (ĐVT dòng đơn)."""
    if not flt(opt_qty):
        return 0.0
    c = _fc_cf(fc_item) if fc_item else 1.0
    return flt(opt_qty) * flt(rate) * c / (flt(cfx) or c or 1.0)


def recalc_fc(fc_name):
    """ordered_qty (PO submit + RO Approved), remaining_qty (phần cơ bản), qty_received, option_qty_used.
    F39: một dòng gồm mã gốc + mọi mã cỡ; đơn cũ / lệnh gọi hàng không có sc_fc_item cộng theo mọi mã của dòng."""
    from supplycore.utils.contract_rows import row_items
    fc = frappe.get_doc("Framework Contract", fc_name)
    for row in fc.items:
        codes = tuple(row_items(row.name) or [row.item_code])
        cf = _fc_cf(row.name)  # HDND-A-05: SL đơn / phiếu nhập quy về ĐVT của dòng hợp đồng
        po_qty, opt = frappe.db.sql("""SELECT COALESCE(SUM((poi.qty - IFNULL(poi.sc_closed_qty, 0)) * IFNULL(NULLIF(poi.conversion_factor, 0), %(cf)s) / %(cf)s), 0),
                COALESCE(SUM(poi.sc_option_qty), 0)
            FROM `tabSC Purchase Order Item` poi JOIN `tabSC Purchase Order` po ON po.name = poi.parent
            WHERE po.docstatus = 1 AND (poi.sc_fc_item = %(r)s OR (IFNULL(poi.sc_fc_item, '') = ''
                  AND po.framework_contract = %(fc)s AND poi.item IN %(items)s))""",
                                     {"r": row.name, "fc": fc_name, "items": codes, "cf": cf})[0]
        ro_qty = frappe.db.sql("""SELECT COALESCE(SUM(roi.qty), 0) FROM `tabRO Item` roi JOIN `tabRelease Order` ro
            ON ro.name = roi.parent WHERE ro.framework_contract = %(fc)s AND ro.docstatus = 1 AND ro.status = 'Approved'
            AND (roi.fc_item = %(r)s OR (IFNULL(roi.fc_item, '') = '' AND roi.item_code IN %(items)s))""",
                               {"fc": fc_name, "r": row.name, "items": codes})[0][0]
        recv = frappe.db.sql("""SELECT COALESCE(SUM(IF(IFNULL(pri.stock_qty, 0) > 0 AND IFNULL(pri.conversion_factor, 0) > 0,
                pri.stock_qty / %(cf)s, pri.qty)), 0) FROM `tabSC Purchase Receipt Item` pri
            JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
            JOIN `tabSC Purchase Order Item` poi ON poi.name = pri.po_item_ref
            WHERE pr.docstatus = 1 AND IFNULL(pr.is_return, 0) = 0 AND (poi.sc_fc_item = %(r)s OR (IFNULL(poi.sc_fc_item, '') = ''
                  AND poi.item IN %(items)s AND poi.parent IN (SELECT name FROM `tabSC Purchase Order` WHERE framework_contract = %(fc)s)))""",
                             {"r": row.name, "fc": fc_name, "items": codes, "cf": cf})[0][0]
        ordered = flt(po_qty) + flt(ro_qty)
        row.option_qty_used = flt(opt)
        # FC-OPT-ADD: SL mua thêm tối đa / còn được (đọc được ở danh sách, API, trợ lý)
        frappe.db.set_value("FC Item", row.name, {
            "ordered_qty": ordered, "option_qty_used": flt(opt), "qty_received": flt(recv),
            "remaining_qty": max(0.0, flt(row.contract_qty) - (ordered - flt(opt))),
            "option_cap_qty": option_cap_total(row) if flt(row.option_pct) else 0,
            "option_remaining_qty": option_left(row)}, update_modified=False)
    # FC-OPT-ADD: đã dùng / còn lại theo hạn mức gốc — không tính dòng thêm theo phụ lục
    extra = tuple(r.name for r in fc.items if cint(r.get("added_by_amendment"))) or ("",)
    used = frappe.db.sql("""SELECT COALESCE(SUM(poi.amount - IFNULL(poi.sc_closed_qty, 0) * poi.rate), 0) FROM `tabSC Purchase Order Item` poi
        JOIN `tabSC Purchase Order` po ON po.name = poi.parent WHERE po.docstatus = 1 AND (poi.sc_framework_contract = %(fc)s
        OR (IFNULL(poi.sc_fc_item, '') = '' AND po.framework_contract = %(fc)s))
        AND IFNULL(poi.sc_fc_item, '') NOT IN %(extra)s""", {"fc": fc_name, "extra": extra})[0][0]
    committed = frappe.db.sql("""SELECT COALESCE(SUM(total_amount), 0) FROM `tabRelease Order`
        WHERE framework_contract = %s AND docstatus = 1 AND status = 'Approved'""", fc_name)[0][0]
    # HDND-B-01: còn lại = Σ SL còn lại × giá hiện hành (cùng cơ sở)
    # UX-R11-G1-01: tổng giá trị = đã đặt theo giá đã đặt + phần còn lại × giá mới (đã dùng không vượt 100% do đổi giá)
    _base, _added_now, opt_total = split_totals(fc.items)
    total, _at_order, left = amended_totals(fc_name, fc.items)
    # UX-R12-G1-04: dòng thêm theo phụ lục đổi giá → phần đã đặt giữ giá đã đặt
    added_total = amended_added_totals(fc_name, fc.items)[0]
    # FC-OPT-ADD: hạn mức gốc (total_value) không gồm giá trị dòng thêm theo phụ lục
    # UX-R13-G1-02: "đã dùng" hạn mức gốc không gồm phần mua thêm theo % tùy chọn — ghi riêng option_used_value
    opt_used = option_value_used(fc_name)
    upd = {"used_value": flt(used) - opt_used, "committed_value": flt(committed), "remaining_value": left, "total_value": total,
           "amendment_added_value": added_total, "option_max_value": opt_total}
    if frappe.get_meta("Framework Contract").has_field("option_used_value"):
        upd["option_used_value"] = opt_used
    frappe.db.set_value("Framework Contract", fc_name, upd, update_modified=False)


def validate_fc(doc, method=None):
    for r in doc.get("items") or []:
        if flt(r.get("option_pct")) < 0 or flt(r.get("option_pct")) > MAX_OPTION_PCT:
            frappe.throw(_("Dòng {0}: tùy chọn mua thêm từ 0 đến {1}%").format(r.idx, MAX_OPTION_PCT))
        cap = flt(settings.get("option_purchase_max_pct")) or MAX_OPTION_PCT
        if flt(r.get("option_pct")) > cap:
            frappe.throw(_("Dòng {0}: tùy chọn vượt mức cấu hình {1}%").format(r.idx, cap))


# ---------------------------------------------------------------------------
# Báo giá, so sánh báo giá
# ---------------------------------------------------------------------------
def _quote_state(name):
    """'' nếu báo giá đã duyệt và còn hiệu lực; ngược lại lý do (chưa duyệt / hết hiệu lực dd/mm/yyyy)."""
    q = frappe.db.get_value("SC Supplier Quotation", name, ["docstatus", "status", "valid_till"], as_dict=True) if name else None
    # UX-V47-09: nêu đủ mọi lý do (chưa duyệt, hết hiệu lực)
    reasons = []
    if not q or q.docstatus != 1 or q.status == "Hủy":
        reasons.append(_("chưa được duyệt"))
    if q and ((q.valid_till and getdate(q.valid_till) < getdate(nowdate())) or q.status == "Hết hạn"):
        reasons.append(_("đã hết hiệu lực {0}").format(frappe.utils.formatdate(q.valid_till, "dd/MM/yyyy") if q.valid_till else "").strip())
    return ", ".join(reasons)


def validate_comparison(doc):
    rows = doc.quotations or []
    sel = [r for r in rows if r.selected]
    if len({r.supplier_quotation for r in rows}) != len(rows):
        frappe.throw(_("Một báo giá chỉ được đưa vào một lần"))
    threshold = flt(settings.get("quotation_compare_threshold"))
    top = max((flt(r.grand_total) for r in rows), default=0)
    if threshold and top > threshold and len({r.supplier for r in rows}) < 3:
        frappe.throw(_("Giá trị trên {0} ₫: cần ít nhất 3 báo giá của 3 NCC khác nhau").format(_n(threshold)))
    if doc.docstatus == 0 and len(sel) > 1:
        frappe.throw(_("Chỉ chọn một báo giá"))
    if sel:
        doc.selected_quotation, doc.selected_supplier = sel[0].supplier_quotation, sel[0].supplier
    else:
        doc.selected_quotation = doc.selected_supplier = None
    if doc.flags.in_submit or doc._action == "submit":
        if not sel:
            frappe.throw(_("Chọn một báo giá trước khi gửi"))
        # UX-V45-01 / V46-02 / V46-05 (F17): mọi báo giá trong phiếu phải đã duyệt và còn hiệu lực — nói đúng lý do
        bad = []
        for r in rows:
            st = _quote_state(r.supplier_quotation)
            if st:
                bad.append(f"{r.supplier_quotation} ({st})")
        if bad:
            frappe.throw(_("Chỉ so sánh báo giá đã duyệt, còn hiệu lực. Bỏ khỏi phiếu: {0}.").format("; ".join(bad)),
                         title=_("Báo giá không hợp lệ"))
    else:
        # UX-V48-05: báo ngay khi lưu nháp — báo giá chưa duyệt / hết hiệu lực sẽ chặn lúc gửi
        bad = [f"{r.supplier_quotation} ({st})" for r in rows for st in [_quote_state(r.supplier_quotation)] if st]
        if bad:
            frappe.msgprint(_("Phiếu có báo giá chưa dùng được để so sánh: {0}. Duyệt báo giá hoặc bỏ khỏi phiếu trước khi gửi.").format(
                "; ".join(bad)), indicator="orange", alert=True)
    # UX-V45-01: báo giá được chọn không phải giá thấp nhất → bắt buộc lý do chọn, có cảnh báo
    valid_rows = [r for r in rows if not _quote_state(r.supplier_quotation)]  # UX-V46-02: mốc giá chỉ từ báo giá hợp lệ
    if sel and valid_rows:
        rows = valid_rows
        low = min(flt(r.grand_total) for r in rows)
        if flt(sel[0].grand_total) > low + 0.5:
            cheapest = next(r for r in rows if flt(r.grand_total) <= low + 0.5)
            vnd = lambda v: "{:,.0f} ₫".format(flt(v)).replace(",", ".")  # HDND-B-14: dấu chấm nghìn
            msg = _("Báo giá được chọn ({0}: {1}) không phải giá thấp nhất ({2}: {3}).").format(
                sel[0].supplier_quotation, vnd(sel[0].grand_total), cheapest.supplier_quotation, vnd(low))
            if (doc.flags.in_submit or doc._action == "submit") and not (doc.selection_reason or "").strip():
                frappe.throw(msg + " " + _("Ghi lý do chọn (chất lượng, tiến độ, bảo hành…) trước khi gửi."), title=_("Thiếu lý do chọn"))
            if "thấp nhất" in (doc.selection_reason or "").lower():
                frappe.throw(msg + " " + _("Lý do \"giá thấp nhất\" không đúng — sửa lý do chọn."), title=_("Lý do chọn không khớp"))
            frappe.msgprint(msg, indicator="orange", alert=True)


def daily_check():
    """E3/AC05: PO khẩn cấp đã submit quá 15 ngày chưa gắn nguồn → SC Alert cho Trưởng phòng VT;
    báo giá hết hạn → Hết hạn."""
    created = 0
    cutoff = add_days(nowdate(), -EMERGENCY_DAYS)
    rows = frappe.db.sql("""SELECT DISTINCT po.name, po.supplier, po.transaction_date FROM `tabSC Purchase Order` po
        JOIN `tabSC Purchase Order Item` poi ON poi.parent = po.name
        WHERE po.docstatus = 1 AND poi.sc_source_type = 'Khẩn cấp' AND po.transaction_date <= %s""", cutoff, as_dict=True)
    managers = [u for u in frappe.get_all("Has Role", filters={"role": "SupplyCore Manager", "parenttype": "User"},
                                          pluck="parent", distinct=True)
                if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")] or [None]
    for po in rows:
        if frappe.db.exists("SC Alert", {"alert_type": "po_emergency_unsourced", "resolved": 0, "reference_name": po.name}):
            continue
        for u in managers[:10]:
            frappe.get_doc({"doctype": "SC Alert", "alert_type": "po_emergency_unsourced", "severity": "Warning",
                            "alert_date": now(), "reference_doctype": "SC Purchase Order", "reference_name": po.name,
                            "assigned_to": u, "title": _("Đơn mua khẩn cấp {0} quá {1} ngày chưa gắn hợp đồng / báo giá").format(
                                po.name, EMERGENCY_DAYS),
                            "message": _("Ngày đơn mua {0}, NCC {1}. Gắn nguồn cho các dòng Khẩn cấp.").format(
                                getdate(po.transaction_date).strftime("%d/%m/%Y"), po.supplier)}).insert(ignore_permissions=True)
            created += 1
    created += contract_low_alerts()
    for q in frappe.get_all("SC Supplier Quotation", filters={"docstatus": 1, "status": "Đã duyệt",
                                                               "valid_till": ["<", nowdate()]}, pluck="name"):
        frappe.db.set_value("SC Supplier Quotation", q, "status", "Hết hạn", update_modified=False)
    return created


def contract_low_alerts():
    """HĐ còn < 20% số lượng hoặc < 30 ngày hiệu lực → SC Alert contract_expiry (một cảnh báo mở mỗi HĐ)."""
    created = 0
    today = getdate(nowdate())
    for fc in frappe.get_all("Framework Contract", filters={"docstatus": 1, "status": "Active"},
                             fields=["name", "contract_number", "supplier_name", "valid_to", "owner"]):
        # F39: tính một lần cho cả dòng (mọi cỡ dùng chung khối lượng) — dòng nhiều cỡ ghi kèm số cỡ
        low = [r.item_code + (f" ({r.sizes_summary})" if r.sizes_summary else "") for r in frappe.db.sql(
            """SELECT item_code, sizes_summary FROM `tabFC Item` WHERE parent = %s AND contract_qty > 0
            AND IFNULL(remaining_qty, 0) < 0.2 * contract_qty ORDER BY idx""", fc.name, as_dict=True)]
        days = (getdate(fc.valid_to) - today).days if fc.valid_to else 999
        if not low and days >= 30:
            continue
        if frappe.db.exists("SC Alert", {"alert_type": "contract_expiry", "resolved": 0, "reference_name": fc.name}):
            continue
        parts = []
        if days < 30:
            parts.append(_("còn {0} ngày hiệu lực").format(max(days, 0)))
        if low:
            parts.append(_("{0} vật tư còn dưới 20% số lượng: {1}").format(len(low), ", ".join(low[:8])))
        frappe.get_doc({"doctype": "SC Alert", "alert_type": "contract_expiry", "severity": "Warning", "alert_date": now(),
                        "reference_doctype": "Framework Contract", "reference_name": fc.name, "due_date": fc.valid_to,
                        "assigned_to": fc.owner if fc.owner != "Administrator" else None,
                        "title": _("Hợp đồng {0} ({1}) sắp hết").format(fc.contract_number, fc.supplier_name),
                        "message": "; ".join(parts)}).insert(ignore_permissions=True)
        created += 1
    return created


def _rate_uom(r, rate, src_uom):
    from supplycore.utils.item_master import rate_in_uom
    return rate_in_uom(r.item, rate, src_uom, r.uom)


@frappe.whitelist(methods=["POST"])
def attach_source(po, row, sc_supplier_quotation=None, sc_fc_item=None):
    """E3: gắn nguồn cho dòng Khẩn cấp của PO đã submit (trong 15 ngày). Đóng cảnh báo khi đủ."""
    doc = frappe.get_doc("SC Purchase Order", po)
    if not frappe.has_permission("SC Purchase Order", "write", doc=doc):
        frappe.throw(_("Không có quyền"), frappe.PermissionError)
    r = next((x for x in doc.items if x.name == row), None)
    if not r or r.sc_source_type != EMERGENCY:
        frappe.throw(_("Chỉ gắn nguồn cho dòng Khẩn cấp"))
    if sc_fc_item:
        fr = fc_row(sc_fc_item)
        from supplycore.utils.contract_rows import item_in_row
        if not fr or not item_in_row(fr.name, r.item) or fr.supplier != doc.supplier:  # F39: mã cỡ của dòng
            frappe.throw(_("Dòng hợp đồng không khớp vật tư / NCC"))
        upd = {"sc_source_type": CONTRACT, "sc_fc_item": sc_fc_item, "sc_framework_contract": fr.fc,
               "sc_contract_rate": _rate_uom(r, fr.unit_price, fr.uom)}  # HDND-A-05
    elif sc_supplier_quotation:
        qi = frappe.db.get_value("SC Supplier Quotation Item", {"parent": sc_supplier_quotation, "item": r.item})
        q = quotation_row(qi)
        if not q or q.supplier != doc.supplier or q.docstatus != 1:
            frappe.throw(_("Báo giá không hợp lệ cho dòng này"))
        upd = {"sc_source_type": QUOTE, "sc_quotation_item": qi, "sc_supplier_quotation": sc_supplier_quotation,
               "sc_contract_rate": _rate_uom(r, q.rate, q.uom)}  # HDND-A-05
    else:
        frappe.throw(_("Chọn hợp đồng hoặc báo giá"))
    frappe.db.set_value("SC Purchase Order Item", r.name, upd)
    doc.add_comment("Info", _("Gắn nguồn cho dòng {0} {1}: {2}").format(r.idx, r.item, sc_fc_item or sc_supplier_quotation))
    doc.reload()
    on_po_change(doc)
    if not any(x.sc_source_type == EMERGENCY for x in doc.items):
        for a in frappe.get_all("SC Alert", filters={"alert_type": "po_emergency_unsourced", "resolved": 0,
                                                     "reference_name": po}, pluck="name"):
            frappe.db.set_value("SC Alert", a, {"resolved": 1, "resolution_action": "Acted Upon",
                                                "resolved_by": frappe.session.user, "resolved_at": now()})
    return True


@frappe.whitelist()
def contract_execution(framework_contract=None, supplier=None):
    """Báo cáo "Tình hình thực hiện hợp đồng" theo HĐ, vật tư."""
    if not frappe.has_permission("Framework Contract", "read"):
        frappe.throw(_("Không có quyền"), frappe.PermissionError)
    cond, params = ["fc.docstatus = 1", "IFNULL(fc.status, '') NOT IN ('Terminated', 'Liquidated')"], {}  # UX-V54-03: bỏ hợp đồng đã chấm dứt / thanh lý
    if framework_contract:
        cond.append("fc.name = %(fc)s"); params["fc"] = framework_contract
    if supplier:
        cond.append("fc.supplier = %(sup)s"); params["sup"] = supplier
    rows = frappe.db.sql(f"""SELECT fc.name framework_contract, fc.contract_number, fc.supplier_name, fc.valid_to, fc.status,
            fi.name fc_item, fi.idx, fi.item_code, fi.item_name, fi.uom, fi.contract_qty, IFNULL(fi.ordered_qty, 0) ordered_qty,
            fi.sizes_summary,
            IFNULL(fi.qty_received, 0) qty_received, IFNULL(fi.remaining_qty, 0) remaining_qty, fi.unit_price,
            IFNULL(fi.option_pct, 0) option_pct, IFNULL(fi.option_qty_used, 0) option_qty_used,
            IFNULL(fi.original_qty, 0) original_qty, IFNULL(fi.option_activated_qty, 0) option_activated_qty,
            IFNULL(fi.added_by_amendment, 0) added_by_amendment, fi.source_amendment
        FROM `tabFC Item` fi JOIN `tabFramework Contract` fc ON fc.name = fi.parent
        WHERE {' AND '.join(cond)} ORDER BY fc.valid_to, fc.name, fi.idx""", params, as_dict=True)
    today = getdate(nowdate())
    sizes = _execution_sizes([r.fc_item for r in rows])
    for r in rows:
        r.value_pct = round(100 * flt(r.ordered_qty) / flt(r.contract_qty), 1) if flt(r.contract_qty) else 0
        r.days_left = (getdate(r.valid_to) - today).days if r.valid_to else None  # HDND-B-14: = date_diff(valid_to, hôm nay)
        # HDND-B-08: phần tùy chọn đặt thẳng trên đơn (cùng cách tính với kiểm đơn)
        r.option_cap = max(0.0, option_cap_total(r) - flt(r.option_activated_qty)) if flt(r.option_pct) else 0
        r.option_cap_qty = option_cap_total(r) if flt(r.option_pct) else 0  # FC-OPT-ADD
        r.option_remaining_qty = option_left(r)
        r.low = flt(r.contract_qty) and flt(r.remaining_qty) < 0.2 * flt(r.contract_qty)
        # F39: dòng tổng mở ra từng cỡ (đã đặt / đã nhận theo mã)
        r.sizes = sizes.get(r.fc_item) or []
        r.is_multi_size = 1 if len(r.sizes) > 1 else 0
    return rows


def _execution_sizes(fc_items):
    """{fc_item: [{item_code, item_name, size_label, ordered_qty, qty_received}]} — mọi mã (gốc + cỡ) của dòng."""
    if not fc_items:
        return {}
    from supplycore.utils.contract_rows import ROW_ITEMS_SQL
    t = tuple(fc_items)
    codes = frappe.db.sql(f"""SELECT ri.fc_item, ri.item_code, ri.size_label, i.item_name FROM {ROW_ITEMS_SQL} ri
        LEFT JOIN `tabSC Item` i ON i.name = ri.item_code WHERE ri.fc_item IN %(t)s""", {"t": t}, as_dict=True)
    ordered = {(a, b): flt(c) for a, b, c in frappe.db.sql("""SELECT poi.sc_fc_item, poi.item,
            SUM(poi.qty - IFNULL(poi.sc_closed_qty, 0)) FROM `tabSC Purchase Order Item` poi
        JOIN `tabSC Purchase Order` po ON po.name = poi.parent
        WHERE po.docstatus = 1 AND poi.sc_fc_item IN %(t)s GROUP BY poi.sc_fc_item, poi.item""", {"t": t})}
    recv = {(a, b): flt(c) for a, b, c in frappe.db.sql("""SELECT poi.sc_fc_item, poi.item, SUM(pri.qty)
        FROM `tabSC Purchase Receipt Item` pri JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
        JOIN `tabSC Purchase Order Item` poi ON poi.name = pri.po_item_ref
        WHERE pr.docstatus = 1 AND IFNULL(pr.is_return, 0) = 0 AND poi.sc_fc_item IN %(t)s
        GROUP BY poi.sc_fc_item, poi.item""", {"t": t})}
    out = {}
    for c in codes:
        out.setdefault(c.fc_item, []).append(frappe._dict(
            item_code=c.item_code, item_name=c.item_name, size_label=c.size_label,
            ordered_qty=ordered.get((c.fc_item, c.item_code), 0), qty_received=recv.get((c.fc_item, c.item_code), 0)))
    for k, lst in out.items():  # mã đã đặt nhưng không còn trên dòng (đổi cỡ) vẫn hiện
        known = {x.item_code for x in lst}
        for (fi, item), q in ordered.items():
            if fi == k and item not in known:
                lst.append(frappe._dict(item_code=item, item_name=frappe.db.get_value("SC Item", item, "item_name"),
                                        size_label="", ordered_qty=q, qty_received=recv.get((fi, item), 0)))
    return out
