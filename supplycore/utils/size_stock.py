"""F39 — Chuyển tồn từ mã chung (mã gốc của dòng hợp đồng) sang mã cỡ, giữ lô, hạn dùng, giá trị.

Dùng khi hàng đã nhập bằng một mã chung trước khi tách cỡ: kiểm đếm thực tế theo cỡ rồi chuyển.
Ghi bằng chứng từ kho hiện có (SC Stock Entry): một phiếu Xuất (mã chung) + một phiếu Nhập (mã cỡ) cùng kho, cùng
đơn giá vốn lô nguồn → giá trị tồn không đổi. Lô đích cùng số lô NCC, hạn dùng, ngày SX, NCC, KCS với lô nguồn;
mã lô đích = <lô nguồn>-<cỡ>. Chỉ quản lý kho / kế toán dùng.
"""

import json

import frappe
from frappe import _
from frappe.utils import flt, nowdate, nowtime

ALLOWED_ROLES = {"SupplyCore Manager", "SupplyCore Accountant", "SupplyCore Chief Accountant", "System Manager"}


def _guard():
    if frappe.session.user != "Administrator" and not (ALLOWED_ROLES & set(frappe.get_roles())):
        frappe.throw(_("Chỉ Trưởng phòng VT (quản lý kho) / Kế toán được chuyển tồn sang mã cỡ."), frappe.PermissionError)


def _same_row(source, target):
    """Mã cỡ đích phải cùng một dòng hợp đồng với mã chung (mã gốc hoặc cỡ của dòng)."""
    from supplycore.utils.contract_rows import ROW_ITEMS_SQL
    return bool(frappe.db.sql(f"""SELECT 1 FROM {ROW_ITEMS_SQL} a JOIN {ROW_ITEMS_SQL} b ON b.fc_item = a.fc_item
        WHERE a.item_code = %s AND b.item_code = %s LIMIT 1""", (source, target)))


def _batch_qty(item, warehouse, batch):
    return flt(frappe.db.sql("""SELECT COALESCE(SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry`
        WHERE is_cancelled = 0 AND item = %s AND warehouse = %s AND IFNULL(batch, '') = %s""",
                             (item, warehouse, batch or ""))[0][0])


def _target_batch(src_batch, target, label):
    """Lô của mã cỡ: <lô nguồn>-<cỡ>, sao chép hạn dùng, ngày SX, NCC, số lô NCC, hãng, xuất xứ, KCS."""
    if not src_batch:
        return None
    import re
    suffix = re.sub(r"[^0-9A-Za-z._-]+", "-", str(label or target)).strip("-") or "SIZE"
    bid = f"{src_batch}-{suffix}"[:140]  # mã lô không chứa "/" (SC-E020) — số lô NCC giữ nguyên ở supplier_batch_no
    if frappe.db.exists("SC Batch", bid):
        if frappe.db.get_value("SC Batch", bid, "item") != target:
            frappe.throw(_("Mã lô {0} đã dùng cho vật tư khác").format(bid))
        return bid
    src = frappe.get_doc("SC Batch", src_batch)
    b = frappe.get_doc({"doctype": "SC Batch", "batch_id": bid, "item": target,
                        **{f: src.get(f) for f in ("expiry_date", "manufacturing_date", "supplier", "manufacturer",
                                                   "country_of_origin", "coa_attachment", "expiry_warning_ack")},
                        "supplier_batch_no": src.get("supplier_batch_no") or src.name})
    b.flags.ignore_permissions = True
    b.insert()
    for f in ("qc_status", "sc_batch_status", "is_short_expiry"):
        if src.get(f):
            b.db_set(f, src.get(f), update_modified=False)
    return b.name


@frappe.whitelist(methods=["POST"])
def convert_to_sizes(source_item, warehouse, lines, posting_date=None, remarks=None):
    """lines: [{batch, target_item, qty}] (SL theo ĐVT gốc). Trả {issue, receipt, lines}."""
    _guard()
    if isinstance(lines, str):
        t = lines.strip()
        if t.startswith("["):
            lines = json.loads(t)
        else:  # nhập tay trên giao diện: mỗi dòng "LÔ | MÃ CỠ | SL" (vật tư không lô: "| MÃ CỠ | SL")
            lines = []
            for ln in t.splitlines():
                parts = [x.strip() for x in ln.split("|")]
                if len(parts) == 3 and parts[1]:
                    lines.append({"batch": parts[0] or None, "target_item": parts[1],
                                  "qty": flt(parts[2].replace(".", "").replace(",", "."))})
                elif ln.strip():
                    frappe.throw(_("Dòng \"{0}\": nhập theo mẫu LÔ | MÃ CỠ | SỐ LƯỢNG").format(ln.strip()))
    lines = [l for l in lines or [] if flt(l.get("qty")) > 0 and l.get("target_item")]
    if not (source_item and warehouse and lines):
        frappe.throw(_("Chọn mã chung, kho và ít nhất một dòng cỡ có số lượng"))
    src = frappe.get_cached_value("SC Item", source_item, ["uom", "item_group", "has_batch_no"], as_dict=True)
    if not src:
        frappe.throw(_("Vật tư {0} không tồn tại").format(source_item))
    from supplycore.utils.contract_rows import ROW_ITEMS_SQL
    need = {}
    for l in lines:
        t = l["target_item"]
        if t == source_item:
            frappe.throw(_("Mã cỡ đích phải khác mã chung {0}").format(source_item))
        it = frappe.get_cached_value("SC Item", t, ["uom", "item_group"], as_dict=True)
        if not it or it.uom != src.uom or (it.item_group or "") != (src.item_group or ""):
            frappe.throw(_("Mã cỡ {0} phải cùng ĐVT và cùng nhóm hàng với mã chung {1}").format(t, source_item))
        if not _same_row(source_item, t):
            frappe.throw(_("Mã {0} không cùng dòng hợp đồng với mã chung {1} — khai cỡ trên hợp đồng trước.").format(t, source_item))
        if src.has_batch_no and not l.get("batch"):
            frappe.throw(_("{0} quản lý theo lô — chọn lô nguồn cho dòng {1}").format(source_item, t))
        need[l.get("batch") or ""] = need.get(l.get("batch") or "", 0) + flt(l["qty"])
    for b, q in need.items():
        have = _batch_qty(source_item, warehouse, b)
        if q > have + 1e-9:
            frappe.throw(_("Lô {0} của {1} tại {2} còn {3:g}, chuyển {4:g}").format(b or _("(không lô)"), source_item, warehouse, have, q))
    from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import _source_valuation
    labels = dict(frappe.db.sql(f"""SELECT ri.item_code, MAX(ri.size_label) FROM {ROW_ITEMS_SQL} ri
        WHERE ri.item_code IN %s GROUP BY ri.item_code""", (tuple({l["target_item"] for l in lines}),)))
    pdate, ptime = posting_date or nowdate(), nowtime()
    note = (remarks or "").strip() or _("Chuyển tồn mã chung {0} sang mã cỡ (F39)").format(source_item)
    issue = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Issue", "from_warehouse": warehouse,
                            "posting_date": pdate, "posting_time": ptime, "purpose": _("Chuyển mã cỡ: xuất mã chung"),
                            "remarks": note, "items": []})
    receipt = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Receipt", "to_warehouse": warehouse,
                              "posting_date": pdate, "posting_time": ptime, "purpose": _("Chuyển mã cỡ: nhập mã cỡ"),
                              "remarks": note, "items": []})
    out = []
    for l in lines:
        rate = _source_valuation(source_item, warehouse, l.get("batch") or None)
        tb = _target_batch(l.get("batch"), l["target_item"], labels.get(l["target_item"]))
        issue.append("items", {"item": source_item, "uom": src.uom, "qty": flt(l["qty"]), "valuation_rate": rate,
                               "batch": l.get("batch") or None})
        receipt.append("items", {"item": l["target_item"], "uom": src.uom, "qty": flt(l["qty"]), "valuation_rate": rate,
                                 "batch": tb})
        out.append({"source_batch": l.get("batch"), "target_item": l["target_item"], "target_batch": tb,
                    "qty": flt(l["qty"]), "rate": rate})
    for d in (issue, receipt):
        d.flags.ignore_permissions = True
        d.flags.sc_status_change = True  # chuyển mã nội bộ — không áp thứ tự FEFO
        d.flags.keep_rates = True
        d.insert()
        d.submit()
    return {"issue": issue.name, "receipt": receipt.name, "lines": out}
