"""F39 — Vật tư nhiều cỡ dùng chung khối lượng hợp đồng (cách C).

Một dòng hợp đồng (FC Item) có một mã gốc (item_code) và có thể gắn thêm nhiều mã cỡ (bảng con thứ hai
"FC Item Size" trên Framework Contract, nối với dòng bằng khóa ổn định FC Item.row_key). Khối lượng, đơn giá,
thuế suất, tùy chọn mua thêm chỉ khai ở dòng; mọi mã cỡ trừ vào khối lượng chung của dòng.

Dòng không khai cỡ = hành vi cũ: mã của dòng là mã duy nhất (NT-15).

Mọi chỗ trước đây tìm dòng hợp đồng bằng `fi.item_code = <mã>` dùng các hàm / đoạn SQL ở đây.
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

SIZE_DT = "FC Item Size"

# Bảng ảo (dòng hợp đồng, mã vật tư): mã gốc của dòng + mọi mã cỡ gắn với dòng (không lặp mã gốc).
# Cột: fc_item (name dòng FC Item), fc (hợp đồng), item_code, size_label, mfr_code
# Chuỗi rỗng nhánh 1 = LEFT(cột, 0) để mang collation của bảng (CAST('' AS CHAR) theo collation kết nối → MariaDB trên
# Frappe 16 báo "Illegal mix of collations for operation 'UNION'").
ROW_ITEMS_SQL = """(SELECT ri0.name AS fc_item, ri0.parent AS fc, ri0.item_code AS item_code,
        LEFT(ri0.name, 0) AS size_label, LEFT(ri0.name, 0) AS mfr_code
    FROM `tabFC Item` ri0 WHERE ri0.parenttype = 'Framework Contract'
  UNION ALL
  SELECT ri1.name, ri1.parent, ris.item_code, IFNULL(ris.size_label, ''), IFNULL(ris.mfr_code, '')
    FROM `tabFC Item Size` ris JOIN `tabFC Item` ri1 ON ri1.parent = ris.parent AND ri1.row_key = ris.row_key
    WHERE ris.parenttype = 'Framework Contract' AND IFNULL(ris.row_key, '') != '' AND ris.item_code != ri1.item_code)"""


def match_sql(alias="fi", param="item", many=False):
    """Điều kiện SQL: dòng FC Item `alias` có chứa mã %(param)s (mã gốc hoặc mã cỡ). many=True → IN %(param)s."""
    op = "IN" if many else "="
    return (f"({alias}.item_code {op} %({param})s OR EXISTS (SELECT 1 FROM `tabFC Item Size` _sz "
            f"WHERE _sz.parent = {alias}.parent AND _sz.parenttype = 'Framework Contract' AND IFNULL(_sz.row_key, '') != '' "
            f"AND _sz.row_key = {alias}.row_key AND _sz.item_code {op} %({param})s))")


def has_size_table():
    return bool(frappe.db.table_exists(SIZE_DT)) and frappe.db.has_column("FC Item", "row_key")


# ---------------------------------------------------------------------------
# Tra cứu
# ---------------------------------------------------------------------------
def row_items(fc_item):
    """Mã gốc + các mã cỡ của dòng hợp đồng (thứ tự: mã gốc trước, cỡ theo idx)."""
    if not fc_item:
        return []
    base = frappe.db.get_value("FC Item", fc_item, ["item_code", "parent", "row_key"], as_dict=True)
    if not base:
        return []
    out = [base.item_code]
    if base.row_key and has_size_table():
        for c in frappe.get_all(SIZE_DT, filters={"parent": base.parent, "parenttype": "Framework Contract",
                                                   "row_key": base.row_key}, pluck="item_code", order_by="idx asc"):
            if c and c not in out:
                out.append(c)
    return out


def size_rows(fc_item):
    """[{item_code, size_label, mfr_code, reg_no}] — gồm mã gốc nếu chưa được khai như một cỡ."""
    base = frappe.db.get_value("FC Item", fc_item, ["item_code", "parent", "row_key"], as_dict=True)
    if not base:
        return []
    rows = []
    if base.row_key and has_size_table():
        rows = frappe.get_all(SIZE_DT, filters={"parent": base.parent, "parenttype": "Framework Contract",
                                                 "row_key": base.row_key},
                              fields=["item_code", "size_label", "mfr_code", "reg_no"], order_by="idx asc")
    if not any(r.item_code == base.item_code for r in rows):
        rows.insert(0, frappe._dict(item_code=base.item_code, size_label="", mfr_code="", reg_no=""))
    return rows


def is_multi_size(fc_item):
    return len(row_items(fc_item)) > 1


def item_in_row(fc_item, item):
    return bool(item) and item in row_items(fc_item)


def size_label(fc_item, item):
    if not (fc_item and item) or not has_size_table():
        return ""
    base = frappe.db.get_value("FC Item", fc_item, ["parent", "row_key"], as_dict=True)
    if not base or not base.row_key:
        return ""
    return frappe.db.get_value(SIZE_DT, {"parent": base.parent, "parenttype": "Framework Contract",
                                         "row_key": base.row_key, "item_code": item}, "size_label") or ""


def find_row(fc, item):
    """Dòng FC Item của hợp đồng `fc` chứa mã `item` (mã gốc trước, rồi mã cỡ)."""
    if not (fc and item):
        return None
    r = frappe.db.sql("""SELECT name FROM `tabFC Item` WHERE parent = %s AND parenttype = 'Framework Contract'
        AND item_code = %s ORDER BY idx LIMIT 1""", (fc, item))
    if r:
        return r[0][0]
    if not has_size_table():
        return None
    r = frappe.db.sql("""SELECT fi.name FROM `tabFC Item Size` s JOIN `tabFC Item` fi
            ON fi.parent = s.parent AND fi.row_key = s.row_key
        WHERE s.parent = %s AND s.parenttype = 'Framework Contract' AND s.item_code = %s AND IFNULL(s.row_key, '') != ''
        ORDER BY fi.idx LIMIT 1""", (fc, item))
    return r[0][0] if r else None


def find_row_doc(fc_doc, item):
    """Như find_row nhưng trên đối tượng Framework Contract đang có trong bộ nhớ (nháp chưa lưu)."""
    for r in fc_doc.get("items") or []:
        if r.item_code == item:
            return r
    keys = {s.row_key for s in fc_doc.get("item_sizes") or [] if s.item_code == item and s.row_key}
    for r in fc_doc.get("items") or []:
        if r.get("row_key") and r.row_key in keys:
            return r
    return None


def row_info(fc_item):
    """Dòng hợp đồng + header (như po_source.fc_row) kèm tên vật tư và số thứ tự dòng."""
    if not fc_item:
        return None
    r = frappe.db.sql("""SELECT fi.name, fi.parent fc, fi.idx, fi.item_code, fi.item_name, fi.uom, fi.contract_qty,
            IFNULL(fi.ordered_qty, 0) ordered_qty, IFNULL(fi.remaining_qty, 0) remaining_qty, fi.unit_price,
            IFNULL(fi.vat_pct, 0) vat_pct, fc.contract_number, fc.supplier
        FROM `tabFC Item` fi JOIN `tabFramework Contract` fc ON fc.name = fi.parent WHERE fi.name = %s""", fc_item, as_dict=True)
    return r[0] if r else None


_ACTIVE_ROW = "(fc.status = 'Active' OR (fc.status = 'Exhausted' AND IFNULL(fi.added_by_amendment, 0) = 1))"


def resolve_fc_row(item, supplier=None, on_date=None, fc=None, need_left=True, active=True, option=False):
    """Dòng hợp đồng (name FC Item) cho mã `item` (mã gốc hoặc mã cỡ): cùng NCC, hợp đồng đã ký đang hiệu lực tại ngày,
    còn số lượng (hoặc có tùy chọn mua thêm); nhiều hợp đồng → hết hạn sớm hơn trước (F17 luồng chính)."""
    if not item:
        return None
    cond = ["fc.docstatus = 1"]
    params = {"item": item, "d": getdate(on_date or nowdate()), "sup": supplier, "fc": fc}
    if active:
        # FC-OPT-ADD: hết hạn mức gốc (Exhausted) vẫn đặt được dòng thêm theo phụ lục
        # UX-R12-G1-02: dòng đơn tích "Dùng tùy chọn mua thêm" — hết hạn mức gốc vẫn dùng được phần tùy chọn còn lại
        act = (f"({_ACTIVE_ROW} OR (fc.status = 'Exhausted' AND IFNULL(fi.option_remaining_qty, 0) > 0))" if option
               else _ACTIVE_ROW)
        cond += [act, "fc.valid_from <= %(d)s", "fc.valid_to >= %(d)s"]
    if supplier:
        cond.append("fc.supplier = %(sup)s")
    if fc:
        cond.append("fc.name = %(fc)s")
    if need_left:
        cond.append("(fi.contract_qty - IFNULL(fi.ordered_qty, 0) > 0 OR IFNULL(fi.option_pct, 0) > 0)")
    m = match_sql("fi") if has_size_table() else "fi.item_code = %(item)s"
    rows = frappe.db.sql(f"""SELECT fi.name FROM `tabFC Item` fi JOIN `tabFramework Contract` fc ON fc.name = fi.parent
        WHERE {m} AND {' AND '.join(cond)} ORDER BY fc.valid_to ASC, fc.name ASC, fi.idx ASC LIMIT 1""", params)
    return rows[0][0] if rows else None


def contract_rows_for_item(item, on_date=None, supplier=None, order_by="fi.unit_price ASC", active_only=True,
                           check_dates=True):
    """Mọi dòng hợp đồng (đã ký) chứa mã: [{fc, supplier, fc_item, unit_price, remaining_qty, valid_to, contract_number}]."""
    if not item:
        return []
    cond = ["fc.docstatus = 1"]
    params = {"item": item, "d": getdate(on_date or nowdate()), "sup": supplier}
    if active_only:
        cond.append(_ACTIVE_ROW)  # FC-OPT-ADD
    if check_dates:
        cond.append("fc.valid_from <= %(d)s AND fc.valid_to >= %(d)s")
    if supplier:
        cond.append("fc.supplier = %(sup)s")
    m = match_sql("fi") if has_size_table() else "fi.item_code = %(item)s"
    return frappe.db.sql(f"""SELECT fc.name fc, fc.supplier, fc.contract_number, fc.valid_to, fi.name fc_item, fi.unit_price,
            IFNULL(fi.remaining_qty, 0) remaining_qty, IFNULL(fi.vat_pct, 0) vat_pct, fi.item_code base_item
        FROM `tabFC Item` fi JOIN `tabFramework Contract` fc ON fc.name = fi.parent
        WHERE {m} AND {' AND '.join(cond)} ORDER BY {order_by}""", params, as_dict=True)


def items_with_contract(items, supplier=None, submitted_only=True):
    """Tập mã (trong `items`, hoặc mọi mã nếu items=None) có trên dòng hợp đồng (mã gốc hoặc mã cỡ)."""
    cond, params = ["1 = 1"], {"sup": supplier}
    if submitted_only:
        cond.append("fc.docstatus = 1")
    if supplier:
        cond.append("fc.supplier = %(sup)s")
    if items is not None:
        if not items:
            return set()
        params["items"] = tuple(items)
        cond.append("ri.item_code IN %(items)s")
    return set(frappe.db.sql_list(f"""SELECT DISTINCT ri.item_code FROM {ROW_ITEMS_SQL} ri
        JOIN `tabFramework Contract` fc ON fc.name = ri.fc WHERE {' AND '.join(cond)}""", params))


def po_line_vat(po_item_ref, item=None, on_date=None):
    """NT-11: thuế suất của dòng hợp đồng mà dòng PO trỏ tới (sc_fc_item); PO cũ không có sc_fc_item → tìm dòng theo
    hợp đồng của dòng PO + mã (gốc / cỡ). None = dòng PO không theo hợp đồng."""
    if not po_item_ref:
        return None
    p = frappe.db.get_value("SC Purchase Order Item", po_item_ref, ["sc_fc_item", "sc_framework_contract", "item", "parent"],
                            as_dict=True)
    if not p:
        return None
    fc_item = p.sc_fc_item if p.sc_fc_item and frappe.db.exists("FC Item", p.sc_fc_item) else None
    if not fc_item:
        fc = p.sc_framework_contract or frappe.db.get_value("SC Purchase Order", p.parent, "framework_contract")
        fc_item = find_row(fc, item or p.item) if fc else None
    if not fc_item:
        return None
    if on_date:  # HT-24: thuế suất tại ngày hóa đơn theo phụ lục "Đổi thuế suất"
        from supplycore.utils.contract_amendment import vat_on
        return vat_on(fc_item, on_date)
    return flt(frappe.db.get_value("FC Item", fc_item, "vat_pct"))


# ---------------------------------------------------------------------------
# Kiểm tra khi lưu hợp đồng / quyết định trúng thầu
# ---------------------------------------------------------------------------
def ensure_row_keys(rows):
    """Khóa ổn định cho từng dòng (không đổi khi sửa nháp / sắp xếp lại); trùng khóa (nhân bản dòng) → cấp khóa mới."""
    seen = set()
    for r in rows or []:
        if not r.get("row_key") or r.row_key in seen:
            r.row_key = frappe.generate_hash(length=10)
        seen.add(r.row_key)


def _row_ref_of(parent_doc, r):
    return str(r.get("lot_no") or r.idx) if parent_doc.doctype == "SC Award Decision" else str(r.idx)


def link_sizes(doc, rows_field, sizes_field, item_field="item_code"):
    """Gắn từng dòng cỡ với dòng chính: theo row_key (ổn định) hoặc theo "Dòng" người dùng nhập (STT / Phần).
    Dòng cỡ mới hoặc vừa đổi "Dòng" → theo "Dòng"; còn lại → theo row_key (sắp xếp lại dòng không làm lệch)."""
    rows = doc.get(rows_field) or []
    ensure_row_keys(rows)
    by_key = {r.row_key: r for r in rows}
    by_ref = {}
    for r in rows:
        by_ref.setdefault(_row_ref_of(doc, r), r)
    before = {}
    if not doc.is_new():
        old = doc.get_doc_before_save()
        if old:
            before = {s.name: s for s in old.get(sizes_field) or []}
    for s in doc.get(sizes_field) or []:
        ref = str(s.get("row_ref") or "").strip()
        if ref.endswith(".0"):
            ref = ref[:-2]
        prev = before.get(s.name)
        ref_changed = not prev or str(prev.get("row_ref") or "").strip() != ref
        target = None
        if s.get("row_key") in by_key and not (ref_changed and ref and ref in by_ref):
            target = by_key[s.row_key]
        elif ref in by_ref:
            target = by_ref[ref]
        if not target:
            frappe.throw(_("Bảng Cỡ, dòng {0} ({1}): không tìm thấy dòng {2} \"{3}\" — nhập đúng số thứ tự dòng.").format(
                s.idx, s.item_code or "", _("phần") if doc.doctype == "SC Award Decision" else _("hợp đồng"), ref or "—"),
                title=_("Cỡ chưa gắn dòng"))
        s.row_key = target.row_key
        s.row_ref = _row_ref_of(doc, target)
        s.row_item = target.get(item_field)
    return rows


def validate_sizes(doc, rows_field="items", sizes_field="item_sizes", item_field="item_code", strict=False):
    """NT-09 / quy tắc mã cỡ: cùng ĐVT, cùng nhóm hàng với mã gốc của dòng; một mã chỉ thuộc một dòng."""
    if not doc.meta.has_field(sizes_field):
        return
    rows = link_sizes(doc, rows_field, sizes_field, item_field)
    by_key = {r.row_key: r for r in rows}
    where = {}  # mã → dòng (idx / phần)
    for r in rows:
        code = r.get(item_field)
        if code:
            where.setdefault(code, _row_ref_of(doc, r))
    label = _("phần") if doc.doctype == "SC Award Decision" else _("dòng")
    seen_pair = set()
    for s in doc.get(sizes_field) or []:
        if not s.item_code:
            frappe.throw(_("Bảng Cỡ, dòng {0}: chưa chọn mã vật tư").format(s.idx), title=_("Cỡ chưa đủ"))
        r = by_key[s.row_key]
        base = r.get(item_field)
        if not base:
            continue
        if (s.row_key, s.item_code) in seen_pair:
            frappe.throw(_("Mã {0} khai hai lần cho {1} {2}").format(s.item_code, label, s.row_ref), title=_("Cỡ trùng"))
        seen_pair.add((s.row_key, s.item_code))
        if s.item_code != base:
            other = where.get(s.item_code)
            if other and other != s.row_ref:  # NT-09
                frappe.throw(_("Mã {0} đang ở {1} {2} và {1} {3} — một mã cỡ chỉ thuộc một dòng hợp đồng.").format(
                    s.item_code, label, other, s.row_ref), title=_("Mã cỡ trùng dòng"))
            where[s.item_code] = s.row_ref
        it = frappe.get_cached_value("SC Item", s.item_code, ["uom", "item_group", "item_name"], as_dict=True)
        if not it:
            frappe.throw(_("Bảng Cỡ, dòng {0}: vật tư {1} không tồn tại").format(s.idx, s.item_code), title=_("Cỡ chưa đủ"))
        s.item_name = it.item_name
        b = frappe.get_cached_value("SC Item", base, ["uom", "item_group"], as_dict=True) or frappe._dict()
        if it.uom != b.uom:
            frappe.throw(_("Mã cỡ {0} có ĐVT {1}, khác ĐVT {2} của mã gốc {3} ({4} {5}) — các cỡ của một dòng phải cùng đơn vị tính.")
                         .format(s.item_code, it.uom or "—", b.uom or "—", base, label, s.row_ref), title=_("Cỡ khác ĐVT"))
        if (it.item_group or "") != (b.item_group or ""):
            frappe.throw(_("Mã cỡ {0} thuộc nhóm {1}, khác nhóm {2} của mã gốc {3} ({4} {5}) — các cỡ của một dòng phải cùng nhóm hàng.")
                         .format(s.item_code, it.item_group or "—", b.item_group or "—", base, label, s.row_ref),
                         title=_("Cỡ khác nhóm hàng"))
    # tóm tắt cỡ trên dòng chính
    if any(r.meta.has_field("sizes_summary") for r in rows[:1]):
        by_row = {}
        for s in doc.get(sizes_field) or []:
            by_row.setdefault(s.row_key, []).append(s.size_label or s.item_code)
        for r in rows:
            lst = by_row.get(r.row_key) or []
            r.sizes_summary = (_("{0} cỡ: {1}").format(len(lst), ", ".join(lst)))[:140] if lst else None
    if doc.doctype == "Framework Contract":
        _check_other_contracts(doc, strict)


def _check_other_contracts(doc, strict):
    """Quyết định tạm: một mã cỡ không nằm ở dòng của hợp đồng khác cùng NCC đang hiệu lực trùng thời gian."""
    codes = {s.item_code for s in doc.get("item_sizes") or []
             if s.item_code and s.item_code != (s.get("row_item") or "")}
    if not codes or not (doc.supplier and doc.valid_from and doc.valid_to):
        return
    rows = frappe.db.sql(f"""SELECT DISTINCT ri.item_code, fc.name, fc.contract_number FROM {ROW_ITEMS_SQL} ri
        JOIN `tabFramework Contract` fc ON fc.name = ri.fc
        WHERE ri.item_code IN %(codes)s AND fc.name != %(me)s AND fc.supplier = %(sup)s AND fc.docstatus = 1
          AND fc.status = 'Active' AND fc.valid_from <= %(to)s AND fc.valid_to >= %(fr)s""",
                         {"codes": tuple(codes), "me": doc.name or "", "sup": doc.supplier,
                          "fr": doc.valid_from, "to": doc.valid_to}, as_dict=True)
    if not rows:
        return
    msg = _("Mã cỡ đã có ở hợp đồng khác của cùng NCC đang hiệu lực trùng thời gian: {0}.").format(
        "; ".join(f"{r.item_code} ({r.contract_number or r.name})" for r in rows[:8]))
    if strict:
        frappe.throw(msg + " " + _("Bỏ mã cỡ khỏi một trong hai hợp đồng."), title=_("Mã cỡ trùng hợp đồng"))
    frappe.msgprint(msg, indicator="orange", alert=True)


# ---------------------------------------------------------------------------
# API cho giao diện
# ---------------------------------------------------------------------------
@frappe.whitelist()
def row_summary(fc_item=None, item=None, supplier=None, fc=None, on_date=None, exclude_po=None):
    """"Còn lại chung" của dòng hợp đồng chứa mã cỡ: {fc_item, fc, contract_number, base_item, item_name, size_label,
    contract_qty, ordered_qty, remaining_qty, unit_price, vat_pct, sizes: [{item_code, size_label, ordered}]}."""
    if not fc_item:
        fc_item = resolve_fc_row(item, supplier, on_date, fc, need_left=False) if item else None
    if not fc_item:
        return None
    info = row_info(fc_item)
    if not info:
        return None
    frappe.has_permission("Framework Contract", "read", doc=info.fc, throw=True)
    ordered = dict(frappe.db.sql("""SELECT poi.item, SUM(poi.qty - IFNULL(poi.sc_closed_qty, 0))
        FROM `tabSC Purchase Order Item` poi JOIN `tabSC Purchase Order` po ON po.name = poi.parent
        WHERE poi.sc_fc_item = %s AND po.docstatus = 1 AND po.name != %s GROUP BY poi.item""", (fc_item, exclude_po or "")))
    from supplycore.utils.contract_amendment import rate_on
    info.fc_item = info.name
    info.unit_price = rate_on(fc_item, on_date)
    info.base_item = info.item_code
    info.size_label = size_label(fc_item, item) if item else ""
    info.sizes = [{"item_code": s.item_code, "size_label": s.size_label, "ordered": flt(ordered.get(s.item_code))}
                  for s in size_rows(fc_item)]
    return info


@frappe.whitelist(methods=["POST"])
def copy_reg_no(framework_contract, fc_item=None, row=None):
    """Sao chép số lưu hành của dòng (hoặc mã gốc) sang mọi mã cỡ của dòng (một dòng — fc_item / STT row — hoặc mọi dòng)."""
    fc = frappe.get_doc("Framework Contract", framework_contract)
    if not fc_item and row not in (None, ""):
        fc_item = next((r.name for r in fc.items if str(r.idx) == str(int(flt(row)))), None) or "-"
    if not frappe.has_permission("SC Item", "write"):
        frappe.throw(_("Vai trò của anh/chị không được sửa danh mục vật tư"), frappe.PermissionError)
    fc.check_permission("read")
    done = []
    for r in fc.items:
        if fc_item and r.name != fc_item:
            continue
        base = frappe.db.get_value("SC Item", r.item_code, ["registration_no", "registration_type", "registration_holder",
                                                             "registration_expiry", "registration_doc"], as_dict=True) or {}
        reg = (r.reg_no or base.get("registration_no") or "").strip()
        if not reg:
            continue
        for s in fc.get("item_sizes") or []:
            if s.row_key != r.row_key or s.item_code == r.item_code:
                continue
            upd = {"registration_no": reg}
            for f in ("registration_type", "registration_holder", "registration_expiry", "registration_doc"):
                if base.get(f):
                    upd[f] = base[f]
            frappe.db.set_value("SC Item", s.item_code, upd)
            frappe.db.set_value(SIZE_DT, s.name, "reg_no", reg, update_modified=False)
            done.append(s.item_code)
    return {"updated": done, "count": len(done)}


def _parse_sizes(sizes):
    """sizes: list dict, hoặc chuỗi "6.5, 7.0; 7.5 | MÃ-HÃNG" (mỗi cỡ cách nhau bởi dấu phẩy / chấm phẩy / xuống dòng;
    sau "|" là mã hãng)."""
    import json
    import re
    if isinstance(sizes, str):
        t = sizes.strip()
        if t.startswith("["):
            return json.loads(t)
        out = []
        for part in re.split(r"[,;\n]+", t):
            if not part.strip():
                continue
            lbl, _sep, mfr = part.partition("|")
            out.append({"size_label": lbl.strip(), "mfr_code": mfr.strip() or None})
        return out
    return sizes or []


# UX-R11-G1-02: mức tồn riêng từng mã — mã cỡ tạo tự động không kế thừa của mã gốc
SIZE_LEVEL_FIELDS = ("safety_stock", "reorder_level", "max_stock", "reorder_levels", "sc_max_storage", "sc_safety_stock_days")


@frappe.whitelist(methods=["POST"])
def make_size_items(framework_contract=None, fc_item=None, sizes=None, award_decision=None, row=None, attach=0):
    """Tạo mã cỡ kế thừa từ mã gốc của dòng (nhóm hàng, ĐVT, hãng, xuất xứ, tên thương mại, số lưu hành…).
    sizes: [{size_label, item_code?, mfr_code?}] hoặc chuỗi "6.5, 7.0, 7.5" — item_code trống → <mã gốc>-<cỡ>.
    row: STT dòng hợp đồng (thay cho fc_item). attach=1: gắn luôn các mã vào bảng Cỡ của hợp đồng nháp.
    Trả về danh sách [{item_code, size_label, mfr_code, created}] (attach=1: dict {sizes, attached})."""
    sizes = _parse_sizes(sizes)
    if not frappe.has_permission("SC Item", "create"):
        frappe.throw(_("Vai trò của anh/chị không được tạo mã vật tư"), frappe.PermissionError)
    base_code = None
    if framework_contract:
        frappe.has_permission("Framework Contract", "read", doc=framework_contract, throw=True)
        if not fc_item and row:
            fc_item = frappe.db.get_value("FC Item", {"parent": framework_contract, "idx": int(flt(row))}, "name")
        base_code = frappe.db.get_value("FC Item", {"name": fc_item, "parent": framework_contract}, "item_code")
    elif award_decision:
        frappe.has_permission("SC Award Decision", "read", doc=award_decision, throw=True)
        if not fc_item and row:
            fc_item = frappe.db.get_value("SC Award Decision Item", {"parent": award_decision, "lot_no": str(row).strip()}, "name")
        base_code = frappe.db.get_value("SC Award Decision Item", {"name": fc_item, "parent": award_decision}, "item")
    if not base_code:
        frappe.throw(_("Chọn dòng có mã vật tư gốc (STT dòng hợp đồng / phần)"))
    if framework_contract:
        # HDND-B-12: hợp đồng đang chờ duyệt / đã duyệt / đã ký — nội dung đã khóa, thêm cỡ bằng phụ lục "Thêm cỡ"
        st = frappe.db.get_value("Framework Contract", framework_contract, ["docstatus", "approval_status"], as_dict=True) or {}
        if st.get("docstatus") == 0 and st.get("approval_status") in ("Chờ duyệt", "Đã duyệt"):
            frappe.throw(_("Hợp đồng {0} đang trình duyệt — nội dung đã khóa. Rút lại / trả về để sửa, hoặc thêm cỡ bằng phụ lục \"Thêm cỡ\" sau khi ký.").format(
                framework_contract), title=_("Hợp đồng đang duyệt"))
    base = frappe.get_doc("SC Item", base_code)
    out = []
    for s in sizes or []:
        lbl = (s.get("size_label") or "").strip()
        code = (s.get("item_code") or "").strip() or (f"{base_code}-{lbl}" if lbl else "")
        if not code:
            continue
        if frappe.db.exists("SC Item", code):
            out.append({"item_code": code, "size_label": lbl, "mfr_code": s.get("mfr_code"), "created": 0})
            continue
        new = frappe.copy_doc(base)
        new.item_code = code
        new.item_name = f"{base.item_name} - {_('cỡ')} {lbl}" if lbl else f"{base.item_name} ({code})"
        if s.get("mfr_code"):
            new.model = s.get("mfr_code")
        elif lbl and new.get("specification") and new.get("model"):
            # UX-R7-F39: không có mã NSX của cỡ → ghi cỡ vào quy cách, tránh trùng F09-BR01 với mã gốc (cùng hãng/model/quy cách)
            new.specification = f"{new.specification} - {_('cỡ')} {lbl}"
        # HDND-B-11: mã cỡ là cùng sản phẩm khác cỡ — kế thừa nhóm, VEN, BHYT (mã BHYT / mã dùng chung theo sản phẩm) của mã gốc;
        # chỉ bỏ mã vạch, mã HIS, phiếu đề nghị mã (riêng từng mã)
        new.flags.sc_inherit_ven = True
        for f in ("barcodes", "his_code", "sc_item_request"):
            if new.meta.has_field(f):
                new.set(f, [] if new.meta.get_field(f).fieldtype == "Table" else None)
        # UX-R11-G1-02: không chép mức tồn của mã gốc (tồn an toàn / tái đặt / tối đa, theo kho) — mỗi cỡ chép nguyên
        # 120 / 240 sinh cảnh báo dưới tồn an toàn cho từng cỡ và PO khẩn đặt cả mức của mã gốc cho một cỡ.
        # BA: để 0 — cảnh báo / gợi ý xét tồn gộp các cỡ theo mức của mã gốc; cần mức riêng thì nhập ở mã cỡ.
        for f in SIZE_LEVEL_FIELDS:
            if new.meta.has_field(f):
                new.set(f, [] if new.meta.get_field(f).fieldtype == "Table" else 0)
        if new.meta.has_field("has_bhyt") and not (new.get("bhyt_code") and new.get("common_code") and new.get("bhyt_name")):
            new.has_bhyt = 0  # mã gốc thiếu thông tin BHYT bắt buộc → mã cỡ chưa bật BHYT (bổ sung sau)
        new.insert()
        out.append({"item_code": code, "size_label": lbl, "mfr_code": s.get("mfr_code"), "created": 1})
    if not int(flt(attach)):
        return out
    dt, name, field = ("Framework Contract", framework_contract, "item_sizes") if framework_contract else \
        ("SC Award Decision", award_decision, "award_sizes")
    doc = frappe.get_doc(dt, name)
    if doc.docstatus != 0:
        return {"sizes": out, "attached": 0,
                "note": _("Hợp đồng đã ký — thêm cỡ bằng phụ lục \"Thêm cỡ\" với các mã vừa tạo.")}
    doc.check_permission("write")
    parent_row = next(r for r in doc.get("awards" if award_decision else "items") if r.name == fc_item)
    ref = str(parent_row.get("lot_no") or parent_row.idx) if award_decision else str(parent_row.idx)
    have = {(x.row_key, x.item_code) for x in doc.get(field) or []}
    n = 0
    for s in out:
        if (parent_row.get("row_key"), s["item_code"]) in have:
            continue
        doc.append(field, {"row_ref": ref, "row_key": parent_row.get("row_key"), "item_code": s["item_code"],
                           "size_label": s["size_label"], "mfr_code": s.get("mfr_code")})
        n += 1
    doc.save()
    return {"sizes": out, "attached": n}
