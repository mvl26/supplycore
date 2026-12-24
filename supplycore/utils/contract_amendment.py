"""F16 — Phụ lục và điều chỉnh hợp đồng (SC Contract Amendment), lịch sử giá theo thời gian."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, getdate, nowdate, today

FIXED = ("Trọn gói", "Theo đơn giá cố định")
SIZE_TYPE = "Thêm cỡ"  # F39: thêm mã cỡ vào dòng hợp đồng đã ký — không đổi khối lượng, đơn giá
VAT_TYPE = "Đổi thuế suất"  # HDND-D HT-24: luật thuế đổi — cập nhật thuế suất dòng hợp đồng từ ngày hiệu lực
LINE_TYPES = {"Đổi giá": "Đơn giá", "Đổi số lượng": "Số lượng", "Tùy chọn mua thêm": "Tùy chọn mua thêm", "Thay hàng": "Thay hàng",
              VAT_TYPE: "Thuế suất"}
VALID_VAT = (0, 5, 8, 10)
VAT_CHOICES = ("0%", "5%", "8%", "10%", "KCT", "KKKNT")  # UX-R12-G3-07
ADD_TYPE = "Thêm mặt hàng"  # FC-OPT-ADD: thêm vật tư mới vào hợp đồng đã ký — ngoài hạn mức giá trị gốc


def vat_on(fc_item, on_date=None):
    """HT-24: thuế suất dòng hợp đồng tại ngày theo các phụ lục "Đổi thuế suất" đã duyệt — phụ lục hiệu lực gần nhất
    (ngày hiệu lực ≤ ngày) → thuế suất mới; trước phụ lục đầu tiên → thuế suất cũ của phụ lục đó; không có phụ lục →
    thuế suất trên dòng hợp đồng."""
    cur = flt(frappe.db.get_value("FC Item", fc_item, "vat_pct"))
    if not on_date or not frappe.db.table_exists("SC Contract Amendment Line"):
        return cur
    rows = frappe.db.sql("""SELECT a.effective_date, l.old_value, l.new_value FROM `tabSC Contract Amendment Line` l
        JOIN `tabSC Contract Amendment` a ON a.name = l.parent
        WHERE a.docstatus = 1 AND a.amendment_type = %s AND l.fc_item = %s ORDER BY a.effective_date, a.creation""",
                         (VAT_TYPE, fc_item), as_dict=True)
    if not rows:
        return cur
    d = getdate(on_date)
    past = [r for r in rows if getdate(r.effective_date) <= d]
    return flt(past[-1].new_value) if past else flt(rows[0].old_value)


# ---------------------------------------------------------------------------
# Giá theo ngày (BR04, AC01)
# ---------------------------------------------------------------------------
def rate_on(fc_item, on_date=None):
    """Đơn giá dòng hợp đồng tại ngày: dòng lịch sử có valid_from ≤ ngày ≤ valid_to; không có lịch sử → unit_price.
    Nhiều dòng cùng phủ ngày (phụ lục đổi giá hiệu lực đúng ngày bắt đầu giá cũ) → dòng bắt đầu muộn nhất / lập sau
    cùng thắng: ngày hiệu lực ≤ ngày đơn → giá mới (so sánh bao gồm)."""
    on_date = getdate(on_date or nowdate())
    # UX-R10-G1-01: duyệt từ dòng mới nhất — giá cũ bị thay cùng ngày hiệu lực không còn thắng giá phụ lục
    rows = frappe.db.sql("""SELECT rate, valid_from, valid_to FROM `tabSC Contract Rate History`
        WHERE fc_item = %s ORDER BY valid_from DESC, idx DESC, creation DESC""", fc_item, as_dict=True)
    for r in rows:
        if getdate(r.valid_from) <= on_date and (not r.valid_to or on_date <= getdate(r.valid_to)):
            return flt(r.rate)
    return flt(frappe.db.get_value("FC Item", fc_item, "unit_price"))


def _ensure_history(fc, row, start=None):
    if not any(h.fc_item == row.name for h in fc.rate_history):
        h = fc.append("rate_history", {"fc_item": row.name, "item_code": row.item_code, "rate": row.unit_price,
                                       "valid_from": start or fc.valid_from or fc.contract_date})
        h.db_insert()


# ---------------------------------------------------------------------------
# Phiếu
# ---------------------------------------------------------------------------
@frappe.whitelist()
def make_amendment(framework_contract, amendment_type, amendment_no, reason):
    d = frappe.get_doc({"doctype": "SC Contract Amendment", "framework_contract": framework_contract, "amendment_type": amendment_type,
                        "amendment_no": amendment_no, "reason": reason, "effective_date": nowdate()})
    if amendment_type == "Gia hạn":
        d.new_end_date = add_days(frappe.db.get_value("Framework Contract", framework_contract, "valid_to"), 365)
    d.flags.skip_lines_check = True
    d.insert()
    if amendment_type in LINE_TYPES:
        load_lines(d)
    return d.name


def _line_rows(fc, amendment_type):
    """Dòng hợp đồng kèm giá trị cũ theo loại phụ lục — người dùng chỉ nhập giá trị mới (UX-V15-01)."""
    field = LINE_TYPES.get(amendment_type)
    if not field:
        return []
    out = []
    for r in fc.items:
        if amendment_type == "Tùy chọn mua thêm":
            base = flt(r.original_qty) or flt(r.contract_qty)
            old = flt(r.option_activated_qty)
            if not flt(r.option_pct):
                continue
        elif field == "Thuế suất":
            old = flt(r.vat_pct)
        else:
            old = flt(r.unit_price) if field in ("Đơn giá", "Thay hàng") else flt(r.contract_qty)
        out.append({"fc_item": r.name, "item_code": r.item_code, "field_changed": field, "old_value": old, "new_value": None})
    return out


@frappe.whitelist()
def preview_lines(framework_contract=None, amendment_type=None):
    """UX-V15-01: chọn hợp đồng + loại trên form mới → điền sẵn lưới dòng (chưa lưu)."""
    if not (framework_contract and amendment_type in LINE_TYPES):
        return {"lines": []}
    fc = frappe.get_doc("Framework Contract", framework_contract)
    fc.check_permission("read")
    return {"lines": _line_rows(fc, amendment_type)}


def load_lines(doc):
    """(1) Điền các dòng hợp đồng theo loại phụ lục."""
    fc = frappe.get_doc("Framework Contract", doc.framework_contract)
    doc.set("lines", _line_rows(fc, doc.amendment_type))
    if not doc.lines:
        return 0
    doc.flags.skip_lines_check = True
    doc.save()
    return len(doc.lines)


def validate(doc):
    fc = frappe.get_doc("Framework Contract", doc.framework_contract)
    if fc.docstatus != 1:
        frappe.throw(_("Chỉ lập phụ lục cho hợp đồng đã ký"))
    if fc.status == "Liquidated":
        frappe.throw(_("Hợp đồng đã thanh lý"))
    if fc.contract_date and getdate(doc.effective_date) < getdate(fc.contract_date):  # BR02
        frappe.throw(_("Ngày hiệu lực phụ lục phải từ ngày ký hợp đồng ({0})").format(getdate(fc.contract_date).strftime("%d/%m/%Y")),
                     title=_("Ngày hiệu lực"))
    rows = {r.name: r for r in fc.items}
    t = doc.amendment_type
    if t == "Gia hạn":
        if doc.docstatus == 0:  # UX-D6-07: mỗi hợp đồng chỉ một phụ lục gia hạn đang mở
            other = frappe.db.get_value("SC Contract Amendment", {"framework_contract": doc.framework_contract, "docstatus": 0,
                                                                  "amendment_type": "Gia hạn", "name": ["!=", doc.name or ""]}, "name")
            if other:
                frappe.throw(_("Hợp đồng {0} đã có phụ lục gia hạn {1} đang mở — xử lý (trình / xóa) phụ lục đó trước.").format(
                    doc.framework_contract, other), title=_("Trùng phụ lục gia hạn"))
            if any(r.approval_status == "Pending" for r in (fc.get("renewal_history") or [])):
                frappe.throw(_("Hợp đồng {0} còn yêu cầu gia hạn cũ chờ duyệt — xử lý yêu cầu đó trước.").format(doc.framework_contract),
                             title=_("Trùng yêu cầu gia hạn"))
        dmy = lambda d: getdate(d).strftime("%d/%m/%Y")  # HDND-B-14: ngày dd/mm/yyyy
        if not doc.new_end_date or getdate(doc.new_end_date) <= getdate(fc.valid_to):
            frappe.throw(_("Ngày hết hạn mới phải sau {0}").format(dmy(fc.valid_to)))
        if getdate(fc.valid_to) < getdate(today()):  # E4
            # HDND-B-02: hết hạn quá 90 ngày → chặn như request_renewal (SC-E-FC-EXPIRED-90D), không chỉ cảnh báo
            days_expired = date_diff(today(), fc.valid_to)
            if days_expired > 90 and doc.docstatus < 2:
                frappe.throw(_("Hợp đồng {0} đã hết hạn từ {1} ({2} ngày, quá 90 ngày) — không gia hạn lùi được, lập hợp đồng mới.").format(
                    fc.name, dmy(fc.valid_to), days_expired), title="SC-E-FC-EXPIRED-90D")
            frappe.msgprint(_("Hợp đồng đã hết hạn từ {0} — gia hạn khi chưa thanh lý").format(dmy(fc.valid_to)), indicator="orange", alert=True)
    if t in LINE_TYPES:
        if doc.docstatus == 1 and not doc.flags.sc_final_check:  # ghi sổ: bỏ dòng không đổi rồi kiểm đủ
            return final_check(doc)
        if not doc.lines and doc.flags.skip_lines_check:
            return
        if not doc.lines:
            frappe.throw(_("Chưa có dòng hợp đồng — chọn hợp đồng và loại phụ lục để điền sẵn các dòng"))
        for l in doc.lines:
            r = rows.get(l.fc_item) or next((x for x in fc.items if x.item_code == l.item_code), None)
            if not r:
                frappe.throw(_("Dòng {0}: không thuộc hợp đồng {1}").format(l.idx, fc.name))
            l.fc_item, l.item_code, l.field_changed = r.name, r.item_code, LINE_TYPES[t]
            # UX-V15-01: nháp được lưu khi chưa nhập hết giá trị mới — dòng để trống kiểm khi trình duyệt / ghi sổ
            if not doc.flags.sc_final_check and not flt(l.new_value) and not l.new_item:
                l.old_value = flt(r.option_activated_qty) if t == "Tùy chọn mua thêm" else \
                    flt(r.vat_pct) if t == VAT_TYPE else \
                    flt(r.unit_price) if t in ("Đổi giá", "Thay hàng") else flt(r.contract_qty)
                continue
            _validate_line(doc, fc, r, l)
    if t == SIZE_TYPE:
        _validate_size_lines(doc, fc)
    if t == ADD_TYPE:
        _validate_add_lines(doc, fc)
    if doc.docstatus == 0:
        doc.status = {"Chờ duyệt": "Chờ duyệt"}.get(doc.get("approval_status"), "Nháp")
    if t == "Đổi giá" and doc.apply_to_undelivered:
        doc.affected_pos = ", ".join(_open_pos(fc.name, [l.fc_item for l in doc.lines])) or None


def _validate_line(doc, fc, r, l):
    t = doc.amendment_type
    old = flt(r.unit_price) if t in ("Đổi giá", "Thay hàng") else flt(r.vat_pct) if t == VAT_TYPE else flt(r.contract_qty)
    l.old_value = old if t != "Tùy chọn mua thêm" else flt(r.option_activated_qty)
    if t == VAT_TYPE:  # HT-24: thuế suất mới hợp lệ; giá hợp đồng (đã gồm thuế) giữ nguyên
        if flt(l.new_value) not in VALID_VAT:
            frappe.throw(_("Dòng {0}: thuế suất mới {1}% không hợp lệ — chọn 5, 8 hoặc 10%.").format(l.idx, f"{flt(l.new_value):g}"),
                         title=_("Thuế suất không hợp lệ"))
    elif t == "Đổi giá":
        if flt(l.new_value) <= 0:
            frappe.throw(_("Dòng {0}: đơn giá mới phải lớn hơn 0").format(l.idx))
        if flt(l.new_value) > old and fc.contract_type in FIXED:  # E2
            frappe.throw(_("Dòng {0}: hợp đồng {1} không tăng giá").format(l.idx, fc.contract_type), title=_("F16-E2"))
        if flt(l.new_value) > old and not fc.contract_type:
            frappe.msgprint(_("Hợp đồng chưa ghi loại hợp đồng — kiểm tra điều khoản điều chỉnh giá"), indicator="orange", alert=True)
    elif t == "Đổi số lượng":
        # F39 / NT-12: SL đã đặt của dòng gồm mọi mã cỡ
        if flt(l.new_value) < flt(r.ordered_qty):
            frappe.throw(_("Dòng {0}: SL mới ({1:g}) nhỏ hơn SL đã đặt ({2:g}, tính mọi cỡ của dòng)").format(
                l.idx, flt(l.new_value), flt(r.ordered_qty)))
        # UX-R12-G1-06: dòng thêm theo phụ lục "Thêm mặt hàng" — ngoài hạn mức gốc, tăng được (không áp trần SL gốc)
        if cint(r.get("added_by_amendment")):
            return
        # Trần tạm (chờ BA): SL mới không vượt SL gốc × (1 + tùy chọn mua thêm %) của dòng
        base = flt(r.original_qty) or flt(r.contract_qty)
        cap = base * (1 + flt(r.option_pct) / 100)
        if flt(l.new_value) > cap + 1e-9:
            frappe.throw(_("Dòng {0}: SL mới {1:g} vượt trần {2:g} (SL gốc {3:g} + tùy chọn mua thêm {4:g}%) — dòng gốc của hợp đồng "
                           "không tăng quá trần; cần thêm nhiều hơn thì lập hợp đồng mới. (Mặt hàng thêm theo phụ lục \"Thêm mặt hàng\" "
                           "tăng được bằng phụ lục \"Đổi số lượng\".)")
                         .format(l.idx, flt(l.new_value), cap, base, flt(r.option_pct)), title=_("Vượt trần điều chỉnh khối lượng"))
    elif t == "Tùy chọn mua thêm":
        # HDND-B-08: cùng cách tính với kiểm đơn / báo cáo (% × SL sau phụ lục, không vượt trần gốc)
        from supplycore.utils.po_source import option_cap_total
        base = max(0.0, flt(r.contract_qty) - flt(r.option_activated_qty))
        cap = option_cap_total(r) - flt(r.option_qty_used) - flt(r.option_activated_qty)  # BR01
        if flt(l.new_value) <= 0 or flt(l.new_value) > cap + 1e-9:
            frappe.throw(_("Dòng {0}: mua thêm {1:g} vượt phần tùy chọn còn lại {2:g} ({3:g}% × {4:g})").format(
                l.idx, flt(l.new_value), max(cap, 0), flt(r.option_pct), base), title=_("F16-BR01"))
    elif t == "Thay hàng":  # E3
        if not l.new_item or l.new_item == r.item_code:
            frappe.throw(_("Dòng {0}: chọn vật tư thay thế").format(l.idx))
        if frappe.get_cached_value("SC Item", l.new_item, "item_group") != frappe.get_cached_value("SC Item", r.item_code, "item_group"):
            frappe.throw(_("Dòng {0}: vật tư thay thế phải cùng nhóm hàng").format(l.idx), title=_("F16-E3"))
        if flt(l.new_value) <= 0:
            l.new_value = old
        if flt(l.new_value) > old:
            frappe.throw(_("Dòng {0}: giá hàng thay thế không cao hơn giá cũ").format(l.idx), title=_("F16-E3"))
        from supplycore.utils import legal
        ok, why = legal.effective_status(l.new_item)
        miss = legal.missing_legal(frappe.get_doc("SC Item", l.new_item))
        problem = why if not ok else (", ".join(miss) if miss else None)
        if problem:
            frappe.throw(_("Dòng {0}: vật tư thay thế chưa đủ pháp lý: {1}").format(l.idx, problem), title=_("F16-E3"))


def _validate_size_lines(doc, fc):
    """F39: phụ lục "Thêm cỡ" — mỗi dòng: dòng hợp đồng + mã cỡ mới (cùng ĐVT, cùng nhóm hàng), mã chưa ở dòng nào."""
    from supplycore.utils.contract_rows import find_row_doc
    rows = {r.name: r for r in fc.items}
    if not doc.lines:
        if doc.flags.skip_lines_check or doc.docstatus == 0 and not doc.flags.sc_final_check:
            return
        frappe.throw(_("Thêm ít nhất một dòng: chọn dòng hợp đồng và mã cỡ mới"))
    seen = set()
    for l in doc.lines:
        r = rows.get(l.fc_item) or next((x for x in fc.items if x.item_code == l.item_code), None) \
            or (find_row_doc(fc, l.item_code) if l.item_code else None)
        if not r:
            frappe.throw(_("Dòng {0}: chọn dòng hợp đồng (mã gốc) của cỡ").format(l.idx))
        l.fc_item, l.item_code, l.field_changed = r.name, r.item_code, SIZE_TYPE
        l.old_value = flt(r.contract_qty)
        l.new_value = flt(r.contract_qty)  # NT: thêm cỡ không đổi khối lượng
        if not l.new_item:
            if doc.docstatus == 0 and not doc.flags.sc_final_check:
                continue
            frappe.throw(_("Dòng {0}: chọn mã cỡ mới").format(l.idx))
        if l.new_item in seen:
            frappe.throw(_("Dòng {0}: mã {1} khai hai lần").format(l.idx, l.new_item))
        seen.add(l.new_item)
        other = find_row_doc(fc, l.new_item)
        if other:
            frappe.throw(_("Dòng {0}: mã {1} đã thuộc dòng {2} của hợp đồng — một mã cỡ chỉ thuộc một dòng.").format(
                l.idx, l.new_item, other.idx), title=_("Mã cỡ trùng dòng"))
        it = frappe.get_cached_value("SC Item", l.new_item, ["uom", "item_group"], as_dict=True) or frappe._dict()
        b = frappe.get_cached_value("SC Item", r.item_code, ["uom", "item_group"], as_dict=True) or frappe._dict()
        if it.uom != b.uom or (it.item_group or "") != (b.item_group or ""):
            frappe.throw(_("Dòng {0}: mã cỡ {1} phải cùng ĐVT ({2}) và cùng nhóm hàng ({3}) với mã gốc {4}.").format(
                l.idx, l.new_item, b.uom or "—", b.item_group or "—", r.item_code), title=_("Cỡ không hợp lệ"))


def _validate_add_lines(doc, fc, strict=False):
    """FC-OPT-ADD: phụ lục "Thêm mặt hàng" — mỗi dòng: vật tư CHƯA có trong hợp đồng, SL, đơn giá, ĐVT, thuế suất.
    Giá trị các dòng này không bị chặn bởi / không tính vào hạn mức giá trị gốc của hợp đồng."""
    from supplycore.utils.contract_rows import find_row_doc
    from supplycore.utils.item_master import conversion_map
    strict = strict or doc.docstatus == 1 or doc.flags.sc_final_check
    if not doc.lines:
        if doc.flags.skip_lines_check or not strict:
            return
        frappe.throw(_("Thêm ít nhất một dòng: vật tư mới, số lượng, đơn giá"), title=_("Thiếu dòng thêm mặt hàng"))
    seen = {}
    for l in doc.lines:
        l.field_changed, l.old_value = ADD_TYPE, 0
        if not l.item_code:
            if strict:
                frappe.throw(_("Dòng {0}: chọn vật tư thêm vào hợp đồng").format(l.idx))
            continue
        it = frappe.db.get_value("SC Item", l.item_code, ["uom", "disabled", "item_name"], as_dict=True)
        if not it:
            frappe.throw(_("Dòng {0}: vật tư {1} không có trong danh mục").format(l.idx, l.item_code))
        if cint(it.disabled):
            frappe.throw(_("Dòng {0}: vật tư {1} đã ngừng sử dụng").format(l.idx, l.item_code))
        if l.item_code in seen:
            frappe.throw(_("Dòng {0}: vật tư {1} khai hai lần (trùng dòng {2})").format(l.idx, l.item_code, seen[l.item_code]))
        seen[l.item_code] = l.idx
        row = find_row_doc(fc, l.item_code)
        if row:
            # UX-R12-G1-06: hướng dẫn khớp với nhánh "Đổi số lượng" (dòng thêm theo phụ lục tăng được, dòng gốc theo trần)
            how = (_("dùng phụ lục \"Đổi số lượng\" để tăng / giảm khối lượng (mặt hàng thêm theo phụ lục không bị trần SL gốc)")
                   if cint(row.get("added_by_amendment")) else
                   _("dùng phụ lục \"Đổi số lượng\" (tối đa SL gốc + tùy chọn mua thêm %) hoặc \"Tùy chọn mua thêm\"; "
                     "tăng nhiều hơn cần hợp đồng mới"))
            frappe.throw(_("Dòng {0}: vật tư {1} đã có ở dòng {2} của hợp đồng {3} — không thêm dòng mới; {4}.").format(
                l.idx, l.item_code, row.idx, fc.contract_number or fc.name, how), title=_("Vật tư đã có trong hợp đồng"))
        l.uom = l.uom or it.uom
        if l.uom != it.uom and l.uom not in (conversion_map(l.item_code) or {}):
            frappe.throw(_("Dòng {0} ({1}): ĐVT {2} không thuộc vật tư (ĐVT gốc {3}).").format(l.idx, l.item_code, l.uom, it.uom or "—"),
                         title=_("Sai đơn vị tính"))
        # UX-R12-G3-07: thuế suất phải được CHỌN (0/5/8/10%, KCT, KKKNT) — để trống không tự thành 0%
        ch = (l.get("vat_choice") or "").strip()
        if not ch and l.vat_pct not in (None, "") and flt(l.vat_pct) in (5, 8, 10):
            ch = f"{flt(l.vat_pct):g}%"  # dữ liệu cũ / API đã ghi thuế suất > 0
        if ch:
            if ch not in VAT_CHOICES:
                frappe.throw(_("Dòng {0}: thuế suất \"{1}\" không hợp lệ — chọn 0, 5, 8, 10%, KCT hoặc KKKNT.").format(
                    l.idx, ch), title=_("Thuế suất không hợp lệ"))
            l.vat_choice = ch
            l.vat_pct = 0 if ch in ("KCT", "KKKNT") else flt(ch.rstrip("%"))
        elif strict:
            frappe.throw(_("Dòng {0} ({1}): chưa chọn thuế suất GTGT — chọn 0, 5, 8, 10%, KCT hoặc KKKNT theo hồ sơ "
                           "trúng thầu (không tự ghi 0%).").format(l.idx, l.item_code), title=_("Chưa chọn thuế suất"))
        if l.vat_pct is None or l.vat_pct == "":
            l.vat_pct = 0
        if flt(l.vat_pct) not in VALID_VAT:
            frappe.throw(_("Dòng {0}: thuế suất {1}% không hợp lệ — chọn 0, 5, 8 hoặc 10%.").format(l.idx, f"{flt(l.vat_pct):g}"),
                         title=_("Thuế suất không hợp lệ"))
        l.new_value = flt(l.qty)
        if not strict and (flt(l.qty) <= 0 or flt(l.unit_price) <= 0):
            continue  # nháp: cho lưu khi chưa nhập đủ — kiểm khi trình duyệt / ghi sổ
        if flt(l.qty) <= 0:
            frappe.throw(_("Dòng {0} ({1}): số lượng phải lớn hơn 0").format(l.idx, l.item_code))
        if flt(l.unit_price) <= 0:
            frappe.throw(_("Dòng {0} ({1}): đơn giá phải lớn hơn 0").format(l.idx, l.item_code))
        if strict:  # như "Thay hàng" (F16-E3): vật tư thêm vào hợp đồng phải đủ pháp lý
            from supplycore.utils import legal
            ok, why = legal.effective_status(l.item_code)
            miss = legal.missing_legal(frappe.get_doc("SC Item", l.item_code))
            problem = why if not ok else (", ".join(miss) if miss else None)
            if problem:
                frappe.throw(_("Dòng {0}: vật tư {1} chưa đủ pháp lý: {2}").format(l.idx, l.item_code, problem),
                             title=_("Vật tư chưa đủ pháp lý"))


def added_line_orders(doc):
    """FC-OPT-ADD: chứng từ đặt hàng (đơn mua chưa hủy, lệnh gọi hàng chưa hủy) trên các dòng hợp đồng phụ lục này đã thêm."""
    rows = [r for r in frappe.get_all("FC Item", filters={"source_amendment": doc.name, "parenttype": "Framework Contract"},
                                      pluck="name")]
    if not rows:
        return []
    t = tuple(rows)
    out = frappe.db.sql("""SELECT DISTINCT parent FROM `tabSC Purchase Order Item` poi
        WHERE poi.sc_fc_item IN %(t)s AND EXISTS (SELECT 1 FROM `tabSC Purchase Order` po WHERE po.name = poi.parent AND po.docstatus < 2)""",
                        {"t": t}, pluck=True)
    out += frappe.db.sql("""SELECT DISTINCT parent FROM `tabRO Item` roi
        WHERE roi.fc_item IN %(t)s AND EXISTS (SELECT 1 FROM `tabRelease Order` ro WHERE ro.name = roi.parent AND ro.docstatus < 2)""",
                         {"t": t}, pluck=True)
    return out


def before_cancel(doc):
    """Phụ lục đã hiệu lực không hủy — trừ "Thêm mặt hàng" khi các dòng thêm chưa đặt hàng (FC-OPT-ADD)."""
    if doc.amendment_type != ADD_TYPE:
        frappe.throw(_("Phụ lục đã có hiệu lực không hủy được — lập phụ lục khác để điều chỉnh"))
    used = added_line_orders(doc)
    if used:
        frappe.throw(_("Các mặt hàng phụ lục {0} thêm đã được đặt hàng ({1}) — không hủy được phụ lục. Xóa / hủy các chứng từ đó trước, "
                       "hoặc lập phụ lục \"Đổi số lượng\" để giảm khối lượng.").format(doc.amendment_no or doc.name, ", ".join(used[:10])),
                     title=_("Không hủy được phụ lục"))


def on_cancel(doc):
    """FC-OPT-ADD: hủy phụ lục "Thêm mặt hàng" → bỏ các dòng hợp đồng đã thêm, tính lại giá trị hợp đồng."""
    if doc.amendment_type != ADD_TYPE:
        return
    rows = frappe.get_all("FC Item", filters={"source_amendment": doc.name, "parenttype": "Framework Contract"}, pluck="name")
    for r in rows:
        frappe.db.delete("SC Contract Rate History", {"fc_item": r})
        frappe.db.delete("FC Item", {"name": r})
    if rows:
        fc = frappe.get_doc("Framework Contract", doc.framework_contract)
        for i, r in enumerate(fc.items, 1):
            if r.idx != i:
                r.db_set("idx", i, update_modified=False)
        _refresh_totals(fc)
        fc.add_comment("Info", _("Hủy phụ lục {0}: bỏ {1} mặt hàng đã thêm").format(doc.amendment_no or doc.name, len(rows)))
    doc.db_set("status", "Hủy")


def _refresh_totals(fc):
    """Giá trị gốc (hạn mức) / bổ sung theo phụ lục / còn lại sau phụ lục (FC-OPT-ADD: tách dòng thêm theo phụ lục)."""
    from supplycore.utils.po_source import recalc_fc, split_totals
    fc.reload()
    total, added, opt = split_totals(fc.items)
    fc.db_set({"total_value": total, "amendment_added_value": added, "option_max_value": opt,
               "remaining_value": total - flt(fc.used_value) - flt(fc.committed_value)})
    recalc_fc(fc.name)
    fc.reload()
    if fc.status in ("Active", "Exhausted"):  # dòng thêm còn SL → hợp đồng hết hạn mức gốc vẫn đặt được dòng thêm
        st = fc._compute_active_or_expired()
        if st != fc.status and st in ("Active", "Exhausted"):
            fc.db_set("status", st)


def _open_pos(fc_name, fc_items):
    """E1: PO đã gửi còn hàng chưa nhận trên các dòng đổi giá."""
    if not fc_items:
        return []
    return frappe.db.sql("""SELECT DISTINCT po.name FROM `tabSC Purchase Order Item` poi JOIN `tabSC Purchase Order` po ON po.name = poi.parent
        WHERE po.docstatus = 1 AND poi.sc_fc_item IN %(r)s AND IFNULL(poi.received_qty, 0) < poi.qty
          AND IFNULL(po.status, '') NOT IN ('Closed', 'Completed', 'Cancelled')""", {"r": tuple(fc_items)}, pluck=True)


def final_check(doc):
    """UX-V15-01: trước khi trình duyệt / ghi sổ — bỏ dòng không đổi, mọi dòng còn lại phải hợp lệ."""
    t = doc.amendment_type
    if t not in LINE_TYPES:
        return
    keep = [l for l in doc.lines if (flt(l.new_value) and flt(l.new_value) != flt(l.old_value)) or
            (t == "Thay hàng" and l.new_item)]
    if not keep:
        frappe.throw(_("Chưa có dòng nào thay đổi — nhập giá trị mới ở cột \"Mới\""), title=_("Thiếu dòng thay đổi"))
    if len(keep) != len(doc.lines):
        doc.set("lines", keep)
        for i, l in enumerate(doc.lines, 1):
            l.idx = i
    doc.flags.sc_final_check = True
    validate(doc)


def _require_liquidation_minutes(doc):
    """UX-V31-Q8 (BUG-D6-08, BA 22/12): phụ lục thanh lý bắt buộc đính kèm biên bản thanh lý."""
    if doc.amendment_type == "Thanh lý" and not (doc.get("attachment") or "").strip():
        frappe.throw(_("Phụ lục thanh lý phải đính kèm biên bản thanh lý hợp đồng."), title=_("Thiếu biên bản thanh lý"))


def _strict_add_check(doc):
    if doc.amendment_type == ADD_TYPE:
        fc = frappe.get_doc("Framework Contract", doc.framework_contract)
        _validate_add_lines(doc, fc, strict=True)
        _check_out_of_group(doc, fc)


def add_out_of_group(doc, fc=None):
    """UX-R12-G1-03 (Q3): mặt hàng phụ lục "Thêm mặt hàng" ngoài nhóm hàng NCC được duyệt → ["mã (nhóm)", …]."""
    if doc.amendment_type != ADD_TYPE:
        return []
    from supplycore.utils.supplier_onboarding import out_of_group_items
    supplier = (fc.supplier if fc else None) or frappe.db.get_value("Framework Contract", doc.framework_contract, "supplier")
    return out_of_group_items(supplier, [l.item_code for l in doc.lines or [] if l.item_code])


def _check_out_of_group(doc, fc):
    """UX-R12-G1-03 (Q3): cùng kiểm tra như hợp đồng mới (Framework Contract._check_out_of_group) — ngoài nhóm hàng
    NCC được duyệt thì chặn, trừ khi nhập "Lý do ngoại lệ nhóm hàng"; người duyệt thấy cảnh báo (approval_warnings)."""
    bad = add_out_of_group(doc, fc)
    if bad and not (doc.get("out_of_group_reason") or "").strip():
        frappe.throw(_("Vật tư ngoài nhóm hàng {0} được duyệt: {1}. Bỏ các dòng này, hoặc nhập \"Lý do ngoại lệ nhóm hàng\" "
                       "để Trưởng phòng VT xem xét khi duyệt.").format(fc.supplier_name or fc.supplier, ", ".join(bad[:10])),
                     title=_("Vật tư ngoài nhóm hàng NCC"))


def approval_warnings(doc):
    """UX-R12-G1-03 (Q3): cảnh báo cho người duyệt phụ lục thêm mặt hàng ngoài nhóm hàng NCC."""
    bad = add_out_of_group(doc)
    if not bad:
        return []
    return [_("Có vật tư ngoài nhóm hàng NCC được duyệt: {0}. Lý do ngoại lệ: {1}").format(
        ", ".join(bad[:10]), (doc.get("out_of_group_reason") or "").strip() or _("(chưa nhập)"))]


def after_approval_set(doc):
    """UX-R12-G1-05: bộ máy duyệt ghi approval_status bằng db_set (không qua validate) → đồng bộ status cho danh sách."""
    ap = doc.get("approval_status")
    if doc.docstatus != 0 or ap == "Đã duyệt":  # đã duyệt → ghi sổ ngay, on_submit ghi "Có hiệu lực"
        return
    st = "Chờ duyệt" if ap == "Chờ duyệt" else "Nháp"
    if doc.get("status") != st:
        doc.db_set("status", st, update_modified=False)


def before_approval_start(doc):
    _require_liquidation_minutes(doc)
    _strict_add_check(doc)  # FC-OPT-ADD
    final_check(doc)
    doc.db_update()
    doc.update_children()


def before_submit(doc):
    _strict_add_check(doc)  # FC-OPT-ADD
    if not doc.flags.sc_final_check:
        final_check(doc)
    if doc.amendment_type == "Thanh lý":
        _require_liquidation_minutes(doc)
        _liquidation_figures(doc)


def on_submit(doc):
    """(3) Cập nhật hợp đồng từ ngày hiệu lực; lịch sử giá; (4) thanh lý."""
    fc = frappe.get_doc("Framework Contract", doc.framework_contract)
    t = doc.amendment_type
    eff = getdate(doc.effective_date)
    if t == "Gia hạn":
        fc.append("renewal_history", {"request_date": frappe.utils.now(), "old_valid_to": fc.valid_to, "new_valid_to": doc.new_end_date,
                                      "renewed_by": frappe.session.user, "approval_status": "Approved",
                                      "reason": _("Phụ lục {0}: {1}").format(doc.amendment_no, doc.reason)}).db_insert()
        fc.db_set("valid_to", doc.new_end_date)
        if fc.status == "Expired":  # E4: gia hạn hợp đồng đã hết hạn chưa thanh lý
            fc.valid_to = doc.new_end_date
            fc.db_set("status", fc._compute_active_or_expired())
    elif t == "Đổi giá":
        for l in doc.lines:
            r = next(x for x in fc.items if x.name == l.fc_item)
            _ensure_history(fc, r)
            for h in fc.rate_history:
                if h.fc_item == r.name and getdate(h.valid_from) < eff and (not h.valid_to or getdate(h.valid_to) >= eff):
                    h.db_set("valid_to", add_days(eff, -1))
                elif h.fc_item == r.name and getdate(h.valid_from) >= eff and not h.valid_to:
                    h.db_set("valid_to", h.valid_from)  # UX-V44-05: giá cũ cùng ngày hiệu lực bị thay thế — đóng dòng
            fc.append("rate_history", {"fc_item": r.name, "item_code": r.item_code, "rate": l.new_value, "valid_from": eff,
                                       "amendment": doc.name}).db_insert()
            if eff <= getdate(today()):
                r.db_set("unit_price", l.new_value)
                r.db_set("total_amount", flt(r.contract_qty) * flt(l.new_value))
        if doc.affected_pos:
            _notify_buyers(doc, _("Phụ lục đổi giá {0}: xử lý giá các đơn chưa giao: {1}").format(doc.amendment_no, doc.affected_pos))
    elif t == VAT_TYPE:
        # HT-24: thuế suất dòng hợp đồng đổi từ ngày hiệu lực (đã đến ngày → cập nhật ngay; tương lai → daily_sync);
        # hóa đơn theo ngày hóa đơn lấy thuế suất tại ngày đó (vat_on)
        for l in doc.lines:
            r = next(x for x in fc.items if x.name == l.fc_item)
            if eff <= getdate(today()):
                r.db_set("vat_pct", flt(l.new_value))
        fc.add_comment("Info", _("Phụ lục {0}: đổi thuế suất từ {1}: {2}").format(
            doc.amendment_no, eff.strftime("%d/%m/%Y"),
            ", ".join(f"{l.item_code} {flt(l.old_value):g}% → {flt(l.new_value):g}%" for l in doc.lines)))
    elif t == "Đổi số lượng":
        for l in doc.lines:
            r = next(x for x in fc.items if x.name == l.fc_item)
            if cint(r.get("added_by_amendment")):  # UX-R12-G1-06: dòng thêm — SL gốc của dòng theo phụ lục mới
                r.db_set("original_qty", l.new_value)
            elif not flt(r.original_qty):
                r.db_set("original_qty", r.contract_qty)
            r.db_set({"contract_qty": l.new_value, "total_amount": flt(l.new_value) * flt(r.unit_price)})
    elif t == "Tùy chọn mua thêm":
        for l in doc.lines:
            r = next(x for x in fc.items if x.name == l.fc_item)
            if not flt(r.original_qty):
                r.db_set("original_qty", r.contract_qty)
            r.db_set({"contract_qty": flt(r.contract_qty) + flt(l.new_value),
                      "option_activated_qty": flt(r.option_activated_qty) + flt(l.new_value),
                      "total_amount": (flt(r.contract_qty) + flt(l.new_value)) * flt(r.unit_price)})
    elif t == "Thay hàng":
        for l in doc.lines:
            r = next(x for x in fc.items if x.name == l.fc_item)
            left = max(0.0, flt(r.contract_qty) - flt(r.ordered_qty))
            if not flt(r.original_qty):
                r.db_set("original_qty", r.contract_qty)
            r.db_set({"contract_qty": flt(r.ordered_qty), "total_amount": flt(r.ordered_qty) * flt(r.unit_price)})
            new = fc.append("items", {"item_code": l.new_item, "uom": frappe.get_cached_value("SC Item", l.new_item, "uom") or r.uom,
                                      "contract_qty": left, "original_qty": left, "unit_price": l.new_value,
                                      "total_amount": left * flt(l.new_value), "option_pct": r.option_pct, "award_row": r.award_row})
            if new.meta.has_field("row_key"):  # HDND-B (NT-15): dòng thêm bằng phụ lục Thay hàng cũng có khóa dòng F39
                new.row_key = frappe.generate_hash(length=10)
            new.db_insert()
    elif t == SIZE_TYPE:
        from supplycore.utils.contract_rows import ensure_row_keys
        if any(not r.get("row_key") for r in fc.items):
            ensure_row_keys(fc.items)
            for r in fc.items:
                r.db_set("row_key", r.row_key, update_modified=False)
        by_row = {}
        for l in doc.lines:
            r = next(x for x in fc.items if x.name == l.fc_item)
            if not l.new_item:
                continue
            fc.append("item_sizes", {"row_key": r.row_key, "row_ref": str(r.idx), "row_item": r.item_code,
                                     "item_code": l.new_item, "item_name": frappe.db.get_value("SC Item", l.new_item, "item_name"),
                                     "size_label": l.get("size_label"), "mfr_code": l.get("mfr_code")}).db_insert()
            by_row.setdefault(r.name, r)
        for r in by_row.values():
            lst = [s.size_label or s.item_code for s in fc.item_sizes if s.row_key == r.row_key]
            r.db_set("sizes_summary", (_("{0} cỡ: {1}").format(len(lst), ", ".join(lst)))[:140], update_modified=False)
        fc.add_comment("Info", _("Phụ lục {0}: thêm cỡ {1}").format(
            doc.amendment_no, ", ".join(f"{l.new_item} → dòng {next(x.idx for x in fc.items if x.name == l.fc_item)}"
                                        for l in doc.lines if l.new_item)))
    elif t == ADD_TYPE:
        # FC-OPT-ADD: thêm dòng hợp đồng mới — mua đặt hàng như dòng thường, ngoài hạn mức giá trị gốc
        from supplycore.utils.contract_rows import ensure_row_keys
        if any(not r.get("row_key") for r in fc.items):
            ensure_row_keys(fc.items)
            for r in fc.items:
                r.db_set("row_key", r.row_key, update_modified=False)
        for l in doc.lines:
            amt = flt(l.qty) * flt(l.unit_price)
            new = fc.append("items", {"item_code": l.item_code, "item_name": frappe.db.get_value("SC Item", l.item_code, "item_name"),
                                      "uom": l.uom or frappe.get_cached_value("SC Item", l.item_code, "uom"),
                                      "contract_qty": flt(l.qty), "original_qty": flt(l.qty), "remaining_qty": flt(l.qty),
                                      "unit_price": flt(l.unit_price), "vat_pct": flt(l.vat_pct), "total_amount": amt,
                                      "option_pct": 0, "added_by_amendment": 1, "source_amendment": doc.name,
                                      "row_key": frappe.generate_hash(length=10)})
            new.db_insert()
            fc.append("rate_history", {"fc_item": new.name, "item_code": new.item_code, "rate": new.unit_price,
                                       "valid_from": eff, "amendment": doc.name}).db_insert()
            l.db_set("fc_item", new.name, update_modified=False)
        fc.add_comment("Info", _("Phụ lục {0}: thêm mặt hàng (ngoài hạn mức giá trị gốc): {1}").format(
            doc.amendment_no, ", ".join(f"{l.item_code} × {flt(l.qty):g}" for l in doc.lines)))
    elif t == "Thanh lý":
        fc.db_set({"status": "Liquidated", "liquidated_on": doc.effective_date, "termination_date": doc.effective_date,
                   "termination_reason": _("Thanh lý theo {0}").format(doc.amendment_no)})
        for ro in frappe.get_all("Release Order", filters={"framework_contract": fc.name, "docstatus": 0}, pluck="name"):
            frappe.db.set_value("Release Order", ro, "status", "Cancelled")
    doc.db_set("status", "Có hiệu lực")
    if t in ("Đổi giá", "Đổi số lượng", "Tùy chọn mua thêm", "Thay hàng", SIZE_TYPE, ADD_TYPE):
        _refresh_totals(fc)


def _liquidation_figures(doc):
    """(4) Chốt SL đã nhận, giá trị đã thanh toán, công nợ còn lại."""
    from supplycore.utils.po_source import recalc_fc
    recalc_fc(doc.framework_contract)
    fc = frappe.get_doc("Framework Contract", doc.framework_contract)
    received = sum(flt(r.qty_received) * flt(r.unit_price) for r in fc.items)
    pos = frappe.db.sql("""SELECT DISTINCT po.name FROM `tabSC Purchase Order` po LEFT JOIN `tabSC Purchase Order Item` i ON i.parent = po.name
        WHERE po.docstatus = 1 AND (po.framework_contract = %(f)s OR i.sc_framework_contract = %(f)s)""", {"f": fc.name}, pluck=True)
    inv = paid = 0
    if pos:
        # UX-R9-G3-01: theo dòng hóa đơn thuộc các đơn mua của hợp đồng (hóa đơn HĐĐT gộp nhiều đơn mua không tính cả phiếu)
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import po_billed_by_line
        billed = po_billed_by_line(pos).values()
        inv, paid = sum(b["grand_total"] for b in billed), sum(b["paid"] for b in billed)
    doc.liq_received_value, doc.liq_invoiced_value, doc.liq_paid_value = received, flt(inv), flt(paid)
    doc.liq_outstanding = received - flt(paid)
    doc.liq_summary = "\n".join(f"{r.item_code}: nhận {flt(r.qty_received):g}/{flt(r.contract_qty):g}" for r in fc.items)


def _notify_buyers(doc, msg):
    from supplycore.utils.assign import role_recipients  # HDND-D-15 (UX-R11-G4-HDND-D-15): ưu tiên người được cấu hình phạm vi
    for u in role_recipients(["SupplyCore Purchaser", "Purchase Officer"], limit=3):
        frappe.get_doc({"doctype": "ToDo", "allocated_to": u, "reference_type": doc.doctype, "reference_name": doc.name,
                        "description": msg[:500]}).insert(ignore_permissions=True)


def daily_sync():
    """Đơn giá hiện hành trên dòng hợp đồng = giá lịch sử tại hôm nay (phụ lục có hiệu lực tương lai)."""
    for h in frappe.db.sql("""SELECT DISTINCT fc_item FROM `tabSC Contract Rate History` WHERE valid_from = %s""", today(), as_dict=True):
        rate = rate_on(h.fc_item, today())  # UX-R10-G1-01: nhiều dòng cùng ngày → giá phụ lục mới nhất
        qty = flt(frappe.db.get_value("FC Item", h.fc_item, "contract_qty"))
        frappe.db.set_value("FC Item", h.fc_item, {"unit_price": rate, "total_amount": qty * flt(rate)}, update_modified=False)
    # HT-24: phụ lục đổi thuế suất có hiệu lực hôm nay → cập nhật thuế suất dòng hợp đồng
    if frappe.db.table_exists("SC Contract Amendment Line"):
        for l in frappe.db.sql("""SELECT l.fc_item, l.new_value FROM `tabSC Contract Amendment Line` l
                JOIN `tabSC Contract Amendment` a ON a.name = l.parent
                WHERE a.docstatus = 1 AND a.amendment_type = %s AND a.effective_date <= %s""", (VAT_TYPE, today()), as_dict=True):
            if frappe.db.exists("FC Item", l.fc_item):
                frappe.db.set_value("FC Item", l.fc_item, "vat_pct", vat_on(l.fc_item, today()), update_modified=False)
