"""F33 — Nhận hóa đơn điện tử XML và đối chiếu ba chiều PO – phiếu nhận – hóa đơn.

Luồng: tải XML (hoặc job đọc hộp thư) → parse theo bộ đọc có phiên bản (BR03) → kiểm trùng (E1) và chữ ký (E2)
→ khớp NCC theo MST → khớp dòng với phiếu nhận chưa lập hóa đơn (bảng ánh xạ tên hàng NCC học dần, E5 nhiều phiếu)
→ kiểm SL ≤ SL nhận, đơn giá = đơn giá PO (sai số cấu hình), thuế suất → Đã khớp: tạo SC Purchase Invoice nháp (AC01);
Chênh lệch: KT chọn yêu cầu NCC điều chỉnh hoặc ghi nhận có duyệt KTT (E3, AC03).
"""

import hashlib
import json
import re
import unicodedata

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, now

from supplycore.utils.einvoice.parsers import parse_xml
from supplycore.utils.einvoice.xmldsig import verify

NEW, OK, DIFF, DONE, REJECTED = "Mới", "Đã khớp", "Chênh lệch", "Đã tạo hóa đơn", "Từ chối"
INVOICE_DOC_TYPE = "Hóa đơn GTGT hoặc phiếu giao hàng"
DECIDERS = {"SupplyCore Accountant", "SupplyCore Chief Accountant", "SupplyCore Manager", "System Manager"}  # UX-RT-G4-02: KTT
# UX-R11-G4-03: thời điểm bắt đầu áp quy tắc Q11 "chỉ Kế toán trưởng được Ghi nhận có duyệt KTT" (bản cập nhật 23/12/2026).
# Ghi nhận trước thời điểm này do Kế toán là hợp lệ theo quy tắc cũ. Ghi đè bằng site_config "sc_einvoice_ktt_only_since" nếu
# triển khai ở ngày khác.
KTT_ONLY_ACK_SINCE_DEFAULT = "2026-12-23 09:59:09"


def ktt_only_ack_since():
    import frappe as _f
    return _f.utils.get_datetime(_f.conf.get("sc_einvoice_ktt_only_since") or KTT_ONLY_ACK_SINCE_DEFAULT)


def norm_tax(v):
    return re.sub(r"[^0-9]", "", v or "")


def norm_inv(v):
    """UX-D10-04: số hóa đơn để so trùng — bỏ khoảng trắng, bỏ số 0 đầu."""
    v = re.sub(r"\s+", "", v or "")
    return v.lstrip("0") or ("0" if v else "")


def norm_name(v):
    s = unicodedata.normalize("NFD", (v or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9%.,/ ]", " ", s)).strip()


def _tol():
    return flt(frappe.db.get_single_value("SupplyCore Settings", "einvoice_price_tolerance") or 1)


def _file_bytes(file_url):
    f = frappe.get_doc("File", {"file_url": file_url})
    c = f.get_content()
    return c.encode() if isinstance(c, str) else c


# ---------------------------------------------------------------------------
# Nhập
# ---------------------------------------------------------------------------
def _fill(doc, content):
    data, root = parse_xml(content)
    doc.xml_sha256 = hashlib.sha256(content).hexdigest()
    lines = data.pop("lines")
    data.pop("currency", None)
    doc.update(data)
    for f in ("invoice_no", "invoice_series", "invoice_template", "seller_tax_id", "buyer_tax_id"):  # UX-D10-04
        doc.set(f, (doc.get(f) or "").strip() or None)
    doc.invoice_date = getdate(data["invoice_date"]) if data["invoice_date"] else None
    doc.set("lines", [{k: v for k, v in ln.items() if k != "nature"} | {"match_note": "" if ln["nature"] == "1" else
                       _("Dòng loại {0} (khuyến mại / chiết khấu / ghi chú) — không đối chiếu").format(ln["nature"])}
                      for ln in lines])
    doc.signature_present, doc.signature_valid, doc.signature_note = verify(root, doc.invoice_date, doc.seller_tax_id)


def _duplicate(doc):
    """E1: cùng MST người bán, ký hiệu mẫu + ký hiệu, số hóa đơn."""
    d = frappe.db.sql("""SELECT name FROM `tabSC E-Invoice Inbox` WHERE name != %s AND status != %s
        AND REPLACE(REPLACE(seller_tax_id, '-', ''), ' ', '') = %s AND invoice_template = %s AND invoice_series = %s
        AND TRIM(LEADING '0' FROM TRIM(invoice_no)) = %s LIMIT 1""", (doc.name or "", REJECTED, norm_tax(doc.seller_tax_id),
                                                                       doc.invoice_template or "", doc.invoice_series or "",
                                                                       norm_inv(doc.invoice_no).lstrip("0")))  # UX-D10-04
    if d:
        return d[0][0]
    if doc.matched_supplier:
        p = frappe.db.sql("""SELECT name FROM `tabSC Purchase Invoice` WHERE supplier = %s AND docstatus < 2
            AND TRIM(LEADING '0' FROM REPLACE(supplier_invoice_no, ' ', '')) = %s
            AND IFNULL(sc_invoice_series, '') IN (%s, '') AND IFNULL(sc_einvoice, '') != %s LIMIT 1""",
                          (doc.matched_supplier, norm_inv(doc.invoice_no).lstrip("0"), f"{doc.invoice_template}{doc.invoice_series}",
                           doc.name or ""))  # UX-D10-04
        return p[0][0] if p else None
    return None


def validate_inbox(doc):
    if doc.is_new() and not doc.xml_sha256:
        if not doc.xml_file:
            frappe.throw(_("Chọn tệp XML hóa đơn"))
        try:
            _fill(doc, _file_bytes(doc.xml_file))
        except ValueError as e:
            frappe.throw(str(e))
        except Exception as e:  # noqa: BLE001
            frappe.throw(_("Không đọc được XML hóa đơn: {0}").format(str(e)[:200]))
        # UX-D10-09: thiếu số hóa đơn / MST người bán → không nhận (không kiểm trùng được)
        # UX-RT-G4 D10-09: thiếu ký hiệu hóa đơn cũng không nhận (ký hiệu là một phần khóa kiểm trùng)
        if not doc.invoice_no or not norm_tax(doc.seller_tax_id) or not doc.invoice_series:
            frappe.throw(_("XML hóa đơn thiếu {0} — không nhận được.").format(
                ", ".join(x for x, ok in ((_("số hóa đơn"), doc.invoice_no), (_("MST người bán"), norm_tax(doc.seller_tax_id)),
                                          (_("ký hiệu hóa đơn"), doc.invoice_series)) if not ok)),
                title=_("Hóa đơn thiếu thông tin"))
        doc.matched_supplier = _supplier(doc.seller_tax_id)
        dup = _duplicate(doc)
        if dup:  # E1, AC02
            frappe.throw(_("Hóa đơn {0}{1} số {2} của MST {3} đã nhận ({4})").format(
                doc.invoice_template, doc.invoice_series, doc.invoice_no, doc.seller_tax_id, dup), title=_("Trùng hóa đơn"))
        rep_note = _link_replacement(doc)  # E4 trước khi khớp: giải phóng SL của hóa đơn gốc
        match(doc)
        if rep_note:
            doc.issues = "\n".join(filter(None, [doc.issues, rep_note]))
    elif not doc.is_new():
        old = doc.get_doc_before_save()
        if old and (old.xml_sha256 != doc.xml_sha256 or old.xml_file != doc.xml_file):  # BR01
            frappe.throw(_("F33-BR01: không sửa tệp XML gốc"))


def after_insert(doc):
    if doc.status == OK and not doc.purchase_invoice:
        make_pi(doc)


@frappe.whitelist(methods=["POST"])
def import_file(file_url, source="Tải lên"):
    """Tải một hoặc nhiều XML: SPA gọi sau khi upload từng tệp."""
    if not frappe.has_permission("SC E-Invoice Inbox", "create"):
        frappe.throw(_("Không có quyền nhận hóa đơn điện tử"), frappe.PermissionError)
    doc = frappe.get_doc({"doctype": "SC E-Invoice Inbox", "xml_file": file_url, "source": source})
    doc.insert()
    doc.reload()
    return {"name": doc.name, "status": doc.status, "purchase_invoice": doc.purchase_invoice, "issues": doc.issues}


# ---------------------------------------------------------------------------
# Khớp
# ---------------------------------------------------------------------------
def _supplier(tax_id):
    t = norm_tax(tax_id)
    if not t:
        return None
    r = frappe.db.sql("""SELECT name FROM `tabSC Supplier` WHERE REPLACE(REPLACE(IFNULL(tax_id, ''), '-', ''), ' ', '') = %s
        ORDER BY disabled, creation LIMIT 1""", t)
    return r[0][0] if r else None


def _open_receipt_items(supplier, exclude_pi=None):
    """Dòng phiếu nhận đã submit của NCC còn SL chưa lập hóa đơn."""
    rows = frappe.db.sql("""SELECT pri.name, pri.parent AS pr, pr.purchase_order, pri.item, i.item_name, pri.qty, pri.rate,
            pri.uom, pri.po_item_ref, pri.warehouse, pr.to_warehouse, pri.batch_no, pr.posting_date,
            (SELECT COALESCE(SUM(pii.qty), 0) FROM `tabSC PI Item` pii JOIN `tabSC Purchase Invoice` pi ON pi.name = pii.parent
             WHERE pii.pr_item_ref = pri.name AND pi.docstatus < 2 AND pi.name != %(x)s) AS invoiced
        FROM `tabSC Purchase Receipt Item` pri JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
        JOIN `tabSC Item` i ON i.name = pri.item
        WHERE pr.supplier = %(s)s AND pr.docstatus = 1 AND IFNULL(pr.is_return, 0) = 0
        ORDER BY pr.posting_date, pr.creation, pri.idx""", {"s": supplier, "x": exclude_pi or ""}, as_dict=True)
    from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import accepted_qty
    for r in rows:
        acc = accepted_qty(r.name)  # HDND-D-04: hàng hội đồng kiểm nhập không chấp nhận không lập hóa đơn
        r.remaining = (flt(r.qty) if acc is None else min(flt(r.qty), acc)) - flt(r.invoiced)
    return [r for r in rows if r.remaining > 1e-9]


def _own_receipts(doc, pool):
    """HDND-D-17: phiếu nhận của chính hóa đơn này — thủ kho đã ghi số hóa đơn ở khung Chứng từ nhận hàng."""
    no = norm_inv(doc.invoice_no)
    if not no or not pool:
        return set()
    prs = {r.pr for r in pool}
    own = set()
    for d in frappe.get_all("SC Receipt Doc Checklist", filters={"parent": ["in", list(prs)], "parenttype": "SC Purchase Receipt",
                                                                 "doc_no": ["is", "set"]}, fields=["parent", "doc_type", "doc_no"]):
        if "hóa đơn" not in (d.doc_type or "").lower():
            continue
        if norm_inv((d.doc_no or "").split("/")[-1]) == no:
            own.add(d.parent)
    return own


def _po_ref(r, cache):
    """(đơn giá đơn mua, hệ số thuế) của dòng phiếu nhận: dòng theo hợp đồng → giá đơn mua đã gồm VAT."""
    if r.name not in cache:
        from supplycore.utils.contract_rows import po_line_vat
        ref = flt(frappe.db.get_value("SC Purchase Order Item", r.po_item_ref, "rate")) if r.po_item_ref else flt(r.rate)
        fv = po_line_vat(r.po_item_ref, r.item) if r.po_item_ref else None
        cache[r.name] = (ref, fv is not None)
    return cache[r.name]


def _cmp_rate(ln, incl):
    """HDND-D-03: đơn giá XML (trước thuế) quy về cùng cơ sở với giá đơn mua — gồm VAT theo thuế suất CỦA DÒNG XML."""
    if not incl or ln.get("vat_category") in ("KCT", "KKKNT"):
        return flt(ln.rate)
    return flt(ln.rate) * (1 + flt(ln.vat_pct) / 100)


def _resolve_item(supplier, line, pool):
    if line.item:
        return line.item
    code, name = (line.seller_item_code or "").strip(), norm_name(line.item_name)
    if code:
        a = frappe.db.get_value("SC Supplier Item Alias", {"supplier": supplier, "seller_item_code": code}, "item")
        if a:
            return a
    a = frappe.db.get_value("SC Supplier Item Alias", {"supplier": supplier, "seller_item_name": name}, "item")
    if a:
        return a
    if code and frappe.db.exists("SC Item", code):
        return code
    cands = {}
    for r in pool:
        cands.setdefault(r.item, norm_name(r.item_name))
    exact = [i for i, n in cands.items() if n == name]
    if len(exact) == 1:
        return exact[0]
    part = [i for i, n in cands.items() if n and name and (n in name or name in n)]
    return part[0] if len(part) == 1 else None


def _learn(doc):
    for ln in doc.lines:
        if ln.item and doc.matched_supplier and ln.item_name:
            key = {"supplier": doc.matched_supplier, "seller_item_name": norm_name(ln.item_name)}
            name = frappe.db.get_value("SC Supplier Item Alias", key)
            if name:
                frappe.db.set_value("SC Supplier Item Alias", name, {"item": ln.item, "seller_item_code": ln.seller_item_code,
                                                                    "hits": cint(frappe.db.get_value("SC Supplier Item Alias", name, "hits")) + 1})
            else:
                frappe.get_doc(dict(key, doctype="SC Supplier Item Alias", item=ln.item, seller_item_code=ln.seller_item_code,
                                    hits=1)).insert(ignore_permissions=True)


def _ref_vat(po_item):
    if not po_item:
        return None
    sq = frappe.db.get_value("SC Purchase Order Item", po_item, "sc_quotation_item")
    if sq and frappe.db.exists("SC Supplier Quotation Item", sq):
        v = frappe.db.get_value("SC Supplier Quotation Item", sq, "vat_pct")
        return flt(v) if v is not None else None
    return None


def _money(v):
    return f"{flt(v):,.0f}".replace(",", ".") + " ₫"


def _stale_alloc(doc):
    """UX-R4-G4-03: phân bổ phiếu nhập tính lúc tải lên — hóa đơn khác (cùng lô tải) có thể đã lấy SL đó."""
    if not doc.matched_supplier:
        return False
    left = {r.name: r.remaining for r in _open_receipt_items(doc.matched_supplier, doc.purchase_invoice)}
    for ln in doc.lines:
        for a in json.loads(ln.allocations or "[]"):
            if flt(a.get("qty")) > flt(left.get(a.get("pr_item"))) + 1e-9:
                return True
            left[a.get("pr_item")] = flt(left.get(a.get("pr_item"))) - flt(a.get("qty"))
    return False


def match(doc, learn=False):
    """(3)(4): đối chiếu ba chiều theo dòng; cập nhật status / issues / matched_receipts."""
    if doc.status in (DONE, REJECTED):
        return doc.status
    issues = []
    doc.matched_supplier = doc.matched_supplier or _supplier(doc.seller_tax_id)
    if learn:
        _learn(doc)
    hard = False
    # E2: chữ ký không hợp lệ / thiếu, thiếu mã CQT → cảnh báo, không tự tạo hóa đơn — KT quyết định
    if doc.signature_present and not doc.signature_valid:
        issues.append(_("E2: {0}").format(doc.signature_note))
        hard = True
    elif not doc.signature_present:
        issues.append(_("E2: hóa đơn không có chữ ký số người bán"))
        hard = True
    elif "Chưa xác minh CA" in (doc.signature_note or ""):  # UX-RT-G4 D10-01: không tự tạo hóa đơn mua
        issues.append(_("E2: chứng thư chưa xác minh được tổ chức chứng thực (chưa cấu hình danh sách CA tin cậy — quản trị hệ thống khai báo trong cấu hình máy chủ, mục einvoice_trusted_ca) — kế toán kiểm tra chứng thư rồi xử lý chênh lệch"))
        hard = True
    if (doc.invoice_series or "")[:1].upper() == "C" and not doc.tax_authority_code:  # có mã CQT
        issues.append(_("E2: ký hiệu loại có mã của cơ quan thuế nhưng thiếu mã CQT"))
        hard = True
    if not doc.matched_supplier:
        issues.append(_("Không tìm thấy NCC có MST {0}").format(doc.seller_tax_id))
        hard = True
    # UX-D10-09: ngày lập tương lai, thiếu ký hiệu
    if doc.invoice_date and getdate(doc.invoice_date) > getdate(frappe.utils.today()):
        issues.append(_("Ngày lập {0} sau hôm nay").format(frappe.format(doc.invoice_date, {"fieldtype": "Date"})))
        hard = True
    if not doc.invoice_series:
        issues.append(_("Hóa đơn thiếu ký hiệu"))
        hard = True
    # UX-D10-03: MST người mua phải là MST bệnh viện (khi đã cấu hình)
    hosp = norm_tax(frappe.db.get_single_value("SupplyCore Settings", "hospital_tax_id"))
    if not hosp and not frappe.conf.get("einvoice_test_mode"):  # UX-RT-G4 D10-03: chưa cấu hình MST bệnh viện → không kiểm được người mua, báo rõ và không tự tạo
        issues.append(_("Chưa cấu hình MST bệnh viện (Cấu hình hệ thống → ô \"Mã số thuế\") — không kiểm được MST người mua {0}; "
                        "quản trị cần nhập MST bệnh viện").format(doc.buyer_tax_id or "—"))
        hard = True
    if hosp and norm_tax(doc.buyer_tax_id) != hosp:
        issues.append(_("MST người mua {0} ≠ MST bệnh viện {1}").format(doc.buyer_tax_id or "—", hosp))
        hard = True
    if doc.invoice_kind == "Điều chỉnh":
        issues.append(_("E4: hóa đơn điều chỉnh cho {0} — kế toán xử lý điều chỉnh hóa đơn mua tương ứng").format(doc.original_ref))
        hard = True
    pool = _open_receipt_items(doc.matched_supplier, doc.purchase_invoice) if doc.matched_supplier else []
    money = _money  # UX-R3-G4-10: VND không lẻ — cả dòng đơn giá
    tol = _tol()
    # HDND-D-17: chỉ phân bổ vào phiếu nhận / đơn mua của chính hóa đơn: (1) phiếu nhận đã ghi số hóa đơn này → chỉ các đơn
    # mua của các phiếu đó; (2) không có → ưu tiên đơn mua khớp giá nhiều dòng nhất, rồi theo thứ tự nhận (FIFO)
    ref_cache = {}
    own = _own_receipts(doc, pool)
    if own:
        own_pos = {r.purchase_order for r in pool if r.pr in own and r.purchase_order}
        pool = [r for r in pool if r.pr in own or (r.purchase_order and r.purchase_order in own_pos)]
    else:
        po_score = {}
        for ln in doc.lines:
            if ln.match_note and ln.match_note.startswith(_("Dòng loại")):
                continue
            item = ln.item or (_resolve_item(doc.matched_supplier, ln, pool) if doc.matched_supplier else None)
            hit = set()
            for r in pool:
                if r.item != item:
                    continue
                ref, incl = _po_ref(r, ref_cache)
                if abs(_cmp_rate(ln, incl) - ref) <= tol + 1e-9:
                    hit.add(r.purchase_order or r.pr)
            for k in hit:
                po_score[k] = po_score.get(k, 0) + 1
        order = {r.name: i for i, r in enumerate(pool)}
        pool = sorted(pool, key=lambda r: (-po_score.get(r.purchase_order or r.pr, 0), order[r.name]))
    left = {r.name: r.remaining for r in pool}
    recs = {}
    for ln in doc.lines:
        if ln.match_note and ln.match_note.startswith(_("Dòng loại")):
            continue
        ln.match_status, notes, alloc = None, [], []
        ln.item = _resolve_item(doc.matched_supplier, ln, pool) if doc.matched_supplier else ln.item
        if not ln.item:
            ln.match_status = "Chưa khớp vật tư"
            ln.match_note = _("Chọn vật tư tương ứng rồi bấm Đối chiếu lại (hệ thống ghi nhớ cho lần sau)")
            hard = True
            continue
        need = flt(ln.qty)
        cands = [p for p in pool if p.item == ln.item]
        # HDND-D-17: trong cùng vật tư, phiếu nhận khớp giá trước (giữ thứ tự đơn mua ưu tiên / FIFO)
        cands.sort(key=lambda p: 0 if abs(_cmp_rate(ln, _po_ref(p, ref_cache)[1]) - _po_ref(p, ref_cache)[0]) <= tol + 1e-9 else 1)
        for r in cands:
            if need <= 1e-9:
                break
            take = min(need, left[r.name])
            if take <= 1e-9:
                continue
            left[r.name] -= take
            need -= take
            alloc.append({"pr_item": r.name, "pr": r.pr, "po": r.purchase_order, "qty": take, "uom": r.uom,
                          "warehouse": r.warehouse or r.to_warehouse, "batch_no": r.batch_no, "po_item": r.po_item_ref})
            ref, incl = _po_ref(r, ref_cache)
            got = _cmp_rate(ln, incl)  # HDND-D-03: so cùng cơ sở (giá đơn mua theo hợp đồng đã gồm VAT)
            if abs(got - ref) > tol + 1e-9:
                if incl and abs(got - flt(ln.rate)) > 1e-9:
                    notes.append(_("Đơn giá HĐ {0} (gồm VAT {1}%: {2}) ≠ đơn giá {3} {4}").format(
                        money(ln.rate), f"{flt(ln.vat_pct):g}", money(got), "PO" if r.po_item_ref else _("phiếu nhận"), money(ref)))
                else:
                    notes.append(_("Đơn giá HĐ {0} ≠ đơn giá {1} {2}").format(money(ln.rate),
                                                                           "PO" if r.po_item_ref else _("phiếu nhận"),
                                                                           money(ref)))
            rv = _ref_vat(r.po_item_ref)
            if rv is not None and abs(rv - flt(ln.vat_pct)) > 1e-6:
                notes.append(_("Thuế suất HĐ {0}% ≠ báo giá {1}%").format(flt(ln.vat_pct), rv))
            recs.setdefault((r.pr, r.purchase_order), 0.0)
            recs[(r.pr, r.purchase_order)] += take * flt(ln.rate)
        if need > 1e-9:
            notes.append(_("SL hóa đơn {0:g} > SL đã nhận chưa lập hóa đơn {1:g}").format(flt(ln.qty), flt(ln.qty) - need))
        ln.allocations = json.dumps(alloc)
        ln.match_status = "Chênh lệch" if notes else "Khớp"
        ln.match_note = "; ".join(dict.fromkeys(notes))[:500]
        hard = hard or bool(notes)
    calc = sum(flt(ln.amount) for ln in doc.lines if not (ln.match_note or "").startswith(_("Dòng loại")))
    # UX-D10-02: so cả tiền trước thuế, tiền thuế, tổng thanh toán; lệch → Chênh lệch
    n_tol = tol * max(1, len(doc.lines))
    rows = [ln for ln in doc.lines if not (ln.match_note or "").startswith(_("Dòng loại"))]
    calc_tax = sum(flt(ln.amount) * flt(ln.vat_pct) / 100 for ln in rows)
    if doc.total_before_tax and abs(calc - flt(doc.total_before_tax)) > n_tol:
        issues.append(_("Tổng dòng {0} ≠ tiền trước thuế {1}").format(money(calc), money(doc.total_before_tax)))
        hard = True
    if (doc.vat_amount or calc_tax) and abs(calc_tax - flt(doc.vat_amount)) > n_tol:
        issues.append(_("Tiền thuế theo dòng {0} ≠ tiền thuế trên hóa đơn {1}").format(money(calc_tax), money(doc.vat_amount)))
        hard = True
    if doc.total and abs(flt(doc.total_before_tax) + flt(doc.vat_amount) - flt(doc.total)) > tol:
        issues.append(_("Tiền trước thuế + thuế {0} ≠ tổng thanh toán {1}").format(
            money(flt(doc.total_before_tax) + flt(doc.vat_amount)), money(doc.total)))
        hard = True
    multi_po = sorted({po for (_pr, po) in recs if po})
    if len(multi_po) > 1:  # UX-R4-G4-04: hóa đơn mua chỉ gắn được một PO → không tự tạo, KTT xem trước khi ghi nhận
        # UX-R5-G4 (R4-G4-04): hóa đơn mua gắn đơn mua đầu tiên và đối chiếu ba chiều theo từng dòng
        issues.append(_("Hóa đơn gồm hàng của nhiều đơn mua ({0}) — hóa đơn mua sẽ gắn đơn mua {1} và đối chiếu ba chiều theo từng "
                        "dòng (dòng đơn mua, dòng phiếu nhập). Kế toán kiểm tra rồi chọn \"Ghi nhận có duyệt KTT\" "
                        "(hoặc đề nghị NCC tách hóa đơn theo đơn mua).").format(", ".join(multi_po), multi_po[0]))
        hard = True
    doc.set("matched_receipts", [{"purchase_receipt": pr, "purchase_order": po, "amount": v} for (pr, po), v in recs.items()])
    bad = [f"#{ln.line_no} {ln.item_name[:40]}: {ln.match_note or ln.match_status}" for ln in doc.lines
           if ln.match_status in ("Chênh lệch", "Chưa khớp vật tư")]
    doc.issues = "\n".join(issues + bad)[:3000]
    doc.status = DIFF if hard else OK
    return doc.status


# ---------------------------------------------------------------------------
# Hóa đơn mua
# ---------------------------------------------------------------------------
def make_pi(doc, force=False, note=None):
    if doc.purchase_invoice:
        return doc.purchase_invoice
    if doc.status != OK and not force:
        frappe.throw(_("Hóa đơn còn chênh lệch — không tự tạo hóa đơn mua"))
    if _stale_alloc(doc):  # UX-R4-G4-03: đối chiếu lại theo SL phiếu nhập còn chưa lập hóa đơn hiện tại
        decision = (doc.decision, doc.decision_note, doc.decided_by)
        match(doc)
        doc.decision, doc.decision_note, doc.decided_by = decision
        doc.flags.ignore_permissions = True
        doc.save()
        if doc.status != OK and not force:
            frappe.throw(_("Phiếu nhập đã được hóa đơn khác lập — hệ thống đã đối chiếu lại, hóa đơn chuyển Chênh lệch:\n{0}").format(
                doc.issues or ""))
    items = []
    for ln in doc.lines:
        if (ln.match_note or "").startswith(_("Dòng loại")):
            continue
        if not ln.item:
            frappe.throw(_("Dòng {0}: chọn vật tư trước khi ghi nhận").format(ln.line_no))
        alloc = json.loads(ln.allocations or "[]")
        rest = flt(ln.qty) - sum(flt(a["qty"]) for a in alloc)
        # UX-R9-G3-02: thuế suất / loại thuế của dòng HĐĐT đi theo dòng hóa đơn mua
        _vat = {"vat_rate": 0 if ln.get("vat_category") in ("KCT", "KKKNT") else flt(ln.vat_pct),
                "vat_category": ln.get("vat_category") or None}
        for a in alloc:
            items.append({"item": ln.item, "qty": a["qty"], "uom": a["uom"], "rate": ln.rate, "warehouse": a["warehouse"],
                          "batch_no": a["batch_no"], "po_item_ref": a["po_item"], "pr_item_ref": a["pr_item"], **_vat})
        if rest > 1e-9:
            items.append({"item": ln.item, "qty": rest, "uom": frappe.db.get_value("SC Item", ln.item, "uom"), "rate": ln.rate,
                          **_vat})
    sub = sum(flt(i["qty"]) * flt(i["rate"]) for i in items)
    rates = {flt(ln.vat_pct) for ln in doc.lines if not (ln.match_note or "").startswith(_("Dòng loại"))}
    vat_rate = rates.pop() if len(rates) == 1 else (round(flt(doc.vat_amount) / sub * 100, 6) if sub else 0)
    # UX-V31-C1: mọi dòng hàng cùng KCT / KKKNT → hóa đơn mua mang đúng loại thuế suất (thuế = 0)
    cats = {(ln.get("vat_category") or "") for ln in doc.lines if not (ln.match_note or "").startswith(_("Dòng loại"))}
    vat_category = cats.pop() if len(cats) == 1 else ""
    # UX-R9-G3-02: HĐĐT nhiều thuế suất (vd 10% và KCT) → hóa đơn mua tính thuế theo từng dòng, không dùng số bình quân
    by_line = len({(i["vat_rate"], i["vat_category"] or "") for i in items}) > 1
    if by_line:
        vat_rate, vat_category = max(i["vat_rate"] for i in items), ""
    prs = [r.purchase_receipt for r in doc.matched_receipts]
    # UX-D10-06: các dòng cùng một PO → gắn PO để đối chiếu ba chiều
    pos = {a.get("po") for ln in doc.lines for a in json.loads(ln.allocations or "[]")}
    pos_all = set(pos)
    _pos = sorted(p for p in pos if p)
    # UX-R5-G4 (R4-G4-04): nhiều đơn mua → gắn đơn mua đầu tiên; hóa đơn đối chiếu theo từng dòng (po_item_ref / pr_item_ref)
    po = _pos[0] if _pos else None
    pi = frappe.get_doc({
        "doctype": "SC Purchase Invoice", "supplier": doc.matched_supplier, "supplier_invoice_no": doc.invoice_no,
        "sc_invoice_series": f"{doc.invoice_template}{doc.invoice_series}", "sc_tax_authority_code": doc.tax_authority_code,
        "sc_einvoice": doc.name, "sc_match_status": "Ghi nhận có duyệt KTT" if force else "Khớp",
        "invoice_date": doc.invoice_date, "purchase_receipt": prs[0] if prs else None, "vat_rate": vat_rate,
        "vat_category": vat_category or None, "sc_vat_by_line": 1 if by_line else 0,
        "purchase_order": po,
        "mismatch_explanation": note if force else None,
        "remarks": _("Tạo từ hóa đơn điện tử {0}{1} số {2} ({3})").format(doc.invoice_template, doc.invoice_series, doc.invoice_no,
                                                                          doc.name)
                   + (_(" — gồm phiếu nhập {0}; đơn mua {1}").format(", ".join(dict.fromkeys(prs)), ", ".join(sorted(p for p in pos_all if p)))
                      if len(set(prs)) > 1 or len(pos_all) > 1 else ""),  # UX-R4-G4-04
        "items": items})
    pi.flags.ignore_permissions = True
    pi.insert()
    if force:  # UX-D10-06: ghi nhận chênh lệch có duyệt KTT → giữ thanh toán đến khi KTT gỡ
        pi.db_set({"payment_hold": 1, "sc_einvoice_ack_by": frappe.session.user,  # UX-V31-Q11
                   "sc_einvoice_ack_on": frappe.utils.now_datetime()})
        # UX-R8-G3-06: KTT chỉ ghi nhận chênh lệch; người lập (trình duyệt) hóa đơn mua là Kế toán đã tải / nhận HĐĐT —
        # tránh KTT vừa lập vừa duyệt. Không có Kế toán phù hợp (HĐĐT nhận qua hộp thư, hoặc KTT tự tải) → giữ KTT là
        # người lập, Kế toán vẫn trình thay được (approval._owner_cannot_write).
        prep = _einvoice_preparer(doc)
        if prep:
            pi.db_set("owner", prep, update_modified=False)
            pi.add_comment("Info", _("Kế toán trưởng {0} ghi nhận chênh lệch HĐĐT {1}; người lập hóa đơn mua: {2} (người tải HĐĐT) — "
                                     "Kế toán kiểm tra rồi trình duyệt.").format(
                frappe.utils.get_fullname(frappe.session.user), doc.name, frappe.utils.get_fullname(prep)))
    doc.db_set({"purchase_invoice": pi.name, "status": DONE})
    doc.purchase_invoice, doc.status = pi.name, DONE
    _tick_receipt_docs(doc, prs)
    return pi.name


KTT_ROLES = {"SupplyCore Chief Accountant", "System Manager"}


def _einvoice_preparer(doc):
    """UX-R8-G3-06: Kế toán đã tải / nhận HĐĐT (owner của hộp thư HĐĐT) — có quyền sửa hóa đơn mua, không phải KTT."""
    u = doc.get("owner")
    if not u or u in ("Administrator", "Guest", frappe.session.user) or not frappe.db.get_value("User", u, "enabled"):
        return None
    if KTT_ROLES & set(frappe.get_roles(u)):
        return None
    try:
        return u if frappe.has_permission("SC Purchase Invoice", "write", user=u) else None
    except Exception:
        return None


def _tick_receipt_docs(doc, prs):
    """F20: tích dòng chứng từ "Hóa đơn GTGT" trên các phiếu nhận đã khớp."""
    for pr in set(prs):
        for row in frappe.get_all("SC Receipt Doc Checklist", filters={"parent": pr, "parenttype": "SC Purchase Receipt",
                                                                        "doc_type": INVOICE_DOC_TYPE, "received": 0}, pluck="name"):
            frappe.db.set_value("SC Receipt Doc Checklist", row, {"received": 1, "doc_no": f"{doc.invoice_series}/{doc.invoice_no}",
                                                                  "attachment": doc.xml_file, "note": _("Từ hóa đơn điện tử {0}").format(doc.name)})
        try:
            from supplycore.utils import receipt_docs
            p = frappe.get_doc("SC Purchase Receipt", pr)
            receipt_docs.refresh_rows(p)
            frappe.db.set_value("SC Purchase Receipt", pr, "sc_doc_complete", p.sc_doc_complete)
        except Exception:
            frappe.log_error(title="F33 tick F20", message=frappe.get_traceback())


def _link_replacement(doc):
    """E4: hóa đơn thay thế / điều chỉnh — gắn hóa đơn gốc; thay thế: gốc chuyển Từ chối, hóa đơn mua nháp của gốc bị xóa,
    đã submit thì nhắc hủy / điều chỉnh. Trả ghi chú bổ sung vào issues."""
    if doc.invoice_kind == "Gốc" or not doc.original_ref:
        return None
    tpl_series, _sep, no = doc.original_ref.partition("/")
    orig = frappe.db.sql("""SELECT name, purchase_invoice FROM `tabSC E-Invoice Inbox`
        WHERE CONCAT(invoice_template, invoice_series) = %s AND invoice_no = %s
          AND REPLACE(seller_tax_id, '-', '') = %s LIMIT 1""", (tpl_series, no, norm_tax(doc.seller_tax_id)), as_dict=True)
    if not orig:
        return _("E4: chưa nhận hóa đơn gốc {0}").format(doc.original_ref)
    o = orig[0]
    doc.original_inbox = o.name
    if doc.invoice_kind != "Thay thế":
        return None
    out, keep_pi = None, o.purchase_invoice
    if o.purchase_invoice:
        ds = frappe.db.get_value("SC Purchase Invoice", o.purchase_invoice, "docstatus")
        if ds == 0:
            frappe.db.set_value("SC E-Invoice Inbox", o.name, "purchase_invoice", None)
            frappe.delete_doc("SC Purchase Invoice", o.purchase_invoice, ignore_permissions=True, force=True)
            keep_pi = None
        elif ds == 1:
            out = _("E4: hóa đơn mua {0} của hóa đơn gốc đã ghi sổ — cần hủy hoặc điều chỉnh").format(o.purchase_invoice)
    frappe.db.set_value("SC E-Invoice Inbox", o.name, {"status": REJECTED, "purchase_invoice": keep_pi,
                                                       "issues": _("Bị thay thế bởi hóa đơn {0}{1} số {2}").format(
                                                           doc.invoice_template, doc.invoice_series, doc.invoice_no)})
    return out


def apply_decision(doc, decision, note=None):
    """E3: KT chọn cách xử lý chênh lệch."""
    if not (DECIDERS & set(frappe.get_roles())):
        frappe.throw(_("Kế toán xử lý chênh lệch hóa đơn"), frappe.PermissionError)
    if doc.status != DIFF:
        frappe.throw(_("Chỉ xử lý hóa đơn đang Chênh lệch"))
    if not (note or "").strip():
        frappe.throw(_("Ghi chú xử lý bắt buộc"))
    doc.decision, doc.decision_note, doc.decided_by = decision, note, frappe.session.user
    if decision == "Yêu cầu NCC điều chỉnh":
        doc.save()
        to = frappe.db.get_value("SC Supplier", doc.matched_supplier, ["sc_order_email", "email_id"]) if doc.matched_supplier else None
        to = next((x for x in (to or []) if x), None)
        if to:
            # HDND-D-11: chưa cấu hình email gửi đi → vẫn lưu quyết định, báo tiếng Việt (không lỗi OutgoingEmailError tiếng Anh)
            frappe.db.savepoint("f33_decision_mail")
            try:
                frappe.sendmail(recipients=[to], subject=_("Đề nghị điều chỉnh hóa đơn {0}{1} số {2}").format(
                    doc.invoice_template, doc.invoice_series, doc.invoice_no),
                    message=_("Kính gửi {0},<br>Bệnh viện đề nghị điều chỉnh hóa đơn do chênh lệch:<br><pre>{1}</pre><br>{2}").format(
                        doc.seller_name, frappe.utils.escape_html(doc.issues or ""), frappe.utils.escape_html(note)),
                    reference_doctype=doc.doctype, reference_name=doc.name)
            except Exception:
                frappe.db.rollback(save_point="f33_decision_mail")
                frappe.clear_last_message()
                frappe.log_error(title="F33 gửi email đề nghị điều chỉnh", message=frappe.get_traceback())
                frappe.msgprint(_("Đã lưu quyết định \"Yêu cầu NCC điều chỉnh\" nhưng chưa gửi được email cho NCC ({0}) — hệ thống "
                                  "chưa cấu hình tài khoản email gửi đi. Liên hệ NCC trực tiếp hoặc nhờ quản trị cấu hình email.").format(to),
                                title=_("Chưa gửi được email"), indicator="orange")
        else:
            frappe.msgprint(_("Đã lưu quyết định. NCC chưa có email — liên hệ NCC trực tiếp để đề nghị điều chỉnh."),
                            indicator="orange", alert=True)
        return doc.status
    if decision == "Ghi nhận có duyệt KTT":
        # UX-V31-Q11 (BUG-D10-05, BA chốt 22/12): chỉ Kế toán trưởng được ghi nhận chênh lệch; lưu tên người ghi nhận trên hóa đơn mua
        if not ({"SupplyCore Chief Accountant", "System Manager"} & set(frappe.get_roles())):
            frappe.throw(_("Chỉ Kế toán trưởng được \"Ghi nhận có duyệt KTT\" cho hóa đơn điện tử chênh lệch. "
                           "Kế toán chọn \"Yêu cầu NCC điều chỉnh\" hoặc chuyển Kế toán trưởng xử lý."),
                         frappe.PermissionError, title=_("Cần Kế toán trưởng"))
        doc.save()
        return make_pi(doc, force=True, note=note)
    frappe.throw(_("Cách xử lý không hợp lệ"))


@frappe.whitelist(methods=["POST"])
def reject(name, reason=None):
    """UX-D10-09: kế toán từ chối hóa đơn điện tử (sai / giả / không thuộc BV) — có lý do; xóa hóa đơn mua nháp đi kèm."""
    if not (DECIDERS & set(frappe.get_roles())):
        frappe.throw(_("Kế toán từ chối hóa đơn điện tử"), frappe.PermissionError)
    if not (reason or "").strip():
        frappe.throw(_("Nhập lý do từ chối"))
    doc = frappe.get_doc("SC E-Invoice Inbox", name)
    doc.check_permission("write")
    if doc.status == REJECTED:
        return doc.status
    if doc.purchase_invoice:
        ds = frappe.db.get_value("SC Purchase Invoice", doc.purchase_invoice, "docstatus")
        if ds == 1:
            frappe.throw(_("Hóa đơn mua {0} đã ghi sổ — hủy hóa đơn mua trước khi từ chối hóa đơn điện tử").format(doc.purchase_invoice))
        if ds == 0:
            pi = doc.purchase_invoice
            frappe.db.set_value("SC E-Invoice Inbox", doc.name, "purchase_invoice", None)
            frappe.delete_doc("SC Purchase Invoice", pi, ignore_permissions=True, force=True)
    frappe.db.set_value("SC E-Invoice Inbox", doc.name, {
        "status": REJECTED, "purchase_invoice": None, "decided_by": frappe.session.user, "decision_note": reason.strip(),
        "issues": "\n".join(filter(None, [_("Từ chối: {0}").format(reason.strip()), doc.issues]))[:3000]})
    frappe.get_doc("SC E-Invoice Inbox", doc.name).add_comment("Info", _("Từ chối hóa đơn điện tử: {0}").format(reason.strip()))
    return REJECTED


# ---------------------------------------------------------------------------
# Hóa đơn mua: BR02, chặn submit khi còn chênh lệch
# ---------------------------------------------------------------------------
def pi_before_submit(doc, method=None):
    if doc.get("sc_match_status") == "Chênh lệch":
        frappe.throw(_("Hóa đơn điện tử còn chênh lệch — xử lý trước khi ghi sổ"))
    pi_receipt_check(doc)


def pi_receipt_check(doc, at_submit=True):
    """F33-BR02 / UX-V31-Q9: hóa đơn hàng hóa phải có phiếu nhập; hóa đơn dịch vụ không qua kho phải có lý do và chỉ KTT
    ghi sổ. UX-R6-R6-G3-05: gọi cả khi trình duyệt (at_submit=False — chưa kiểm người duyệt KTT) để báo ngay cho người lập."""
    if not cint(frappe.db.get_single_value("SupplyCore Settings", "require_receipt_for_invoice")):
        return
    if doc.get("is_credit_note") or doc.get("is_debit_note") or doc.purchase_receipt or any(r.pr_item_ref for r in doc.items):
        return
    if frappe.session.user == "Administrator" and not cint(doc.get("service_invoice")):
        return  # UX-V31-Q9: script quản trị / bộ test nhập dữ liệu — người dùng nghiệp vụ luôn bị kiểm
    # UX-V31-Q9 (BUG-D4-14, BA chốt 22/12): hóa đơn dịch vụ không qua kho là ngoại lệ — đánh dấu + lý do, chỉ Kế toán trưởng duyệt
    if cint(doc.get("service_invoice")):
        _goods = service_invoice_goods(doc)  # UX-R6-R6-G3-04
        if _goods:
            frappe.throw(_("Hóa đơn có dòng hàng quản lý kho ({0}) — không phải hóa đơn dịch vụ không qua kho: bỏ đánh dấu "
                           "và gắn phiếu nhập.").format(", ".join(_goods[:5])), title=_("Không phải hóa đơn dịch vụ"))
        if len((doc.get("service_invoice_reason") or "").strip()) < 5:
            frappe.throw(_("Hóa đơn dịch vụ không qua kho: nhập lý do (tối thiểu 5 ký tự)."), title=_("Thiếu lý do"))
        if at_submit and not _ktt_ok(doc):
            frappe.throw(_("Hóa đơn {0} không có phiếu nhập (hóa đơn dịch vụ không qua kho) — chỉ Kế toán trưởng duyệt ghi sổ.").format(doc.name),
                         frappe.PermissionError, title=_("Cần Kế toán trưởng duyệt"))
        return
    service = {g.strip() for g in (frappe.db.get_single_value("SupplyCore Settings", "einvoice_service_groups") or "").splitlines()
               if g.strip()}
    goods = [r.item for r in doc.items if frappe.get_cached_value("SC Item", r.item, "item_group") not in service]
    if goods:
        frappe.throw(_("F33-BR02: hóa đơn mua hàng hóa phải gắn phiếu nhận ({0}). Hóa đơn dịch vụ không qua kho: đánh dấu "
                       "\"Hóa đơn dịch vụ không qua kho\", nhập lý do và trình Kế toán trưởng duyệt.").format(", ".join(goods[:5])))


def service_invoice_goods(doc):
    """UX-R6-R6-G3-04 (tạm, chờ BA xác nhận): dòng là hàng quản lý kho (SC Item.is_stock_item = 1) và không thuộc nhóm
    dịch vụ cấu hình (einvoice_service_groups) — không được đánh dấu "Hóa đơn dịch vụ không qua kho"."""
    service = {g.strip() for g in (frappe.db.get_single_value("SupplyCore Settings", "einvoice_service_groups") or "").splitlines()
               if g.strip()}
    out = []
    for r in doc.get("items") or []:
        if not r.get("item"):
            continue
        it = frappe.get_cached_value("SC Item", r.item, ["is_stock_item", "item_group"], as_dict=True) or {}
        if cint(it.get("is_stock_item")) and it.get("item_group") not in service:
            out.append(r.item)
    return out


def validate_service_invoice(doc):
    """UX-R6-R6-G3-04/05: kiểm khi lưu hóa đơn nháp có đánh dấu dịch vụ không qua kho."""
    if doc.docstatus != 0 or not cint(doc.get("service_invoice")) or doc.get("purchase_receipt"):
        return
    goods = service_invoice_goods(doc)
    if goods:
        frappe.throw(_("Chỉ đánh dấu \"Hóa đơn dịch vụ không qua kho\" khi mọi dòng là dịch vụ / vật tư không quản lý kho. "
                       "Dòng hàng quản lý kho: {0} — bỏ đánh dấu và gắn phiếu nhập.").format(", ".join(goods[:5])),
                     title=_("Không phải hóa đơn dịch vụ"))
    if len((doc.get("service_invoice_reason") or "").strip()) < 5:
        frappe.throw(_("Hóa đơn dịch vụ không qua kho: nhập lý do (tối thiểu 5 ký tự)."), title=_("Thiếu lý do"))


def _ktt_ok(doc):
    """UX-V31-Q9: người ghi sổ là KTT, hoặc lịch sử duyệt có một dòng "Duyệt" của KTT (kể cả duyệt thay theo ủy quyền)."""
    ktt = {"SupplyCore Chief Accountant", "System Manager"}
    if frappe.session.user == "Administrator" or ktt & set(frappe.get_roles()):
        return True
    users = {u for r in (doc.get("approval_log") or []) if r.get("action") == "Duyệt"
             for u in (r.get("user"), r.get("on_behalf_of")) if u}
    return any(ktt & set(frappe.get_roles(u)) for u in users)


# ---------------------------------------------------------------------------
# Hộp thư (tùy chọn)
# ---------------------------------------------------------------------------
def poll_mailbox():
    acct = frappe.db.get_single_value("SupplyCore Settings", "einvoice_email_account")
    if not acct:
        return 0
    n = 0
    for f in frappe.db.sql("""SELECT f.file_url FROM `tabFile` f JOIN `tabCommunication` c
            ON f.attached_to_doctype = 'Communication' AND f.attached_to_name = c.name
        WHERE c.email_account = %s AND c.sent_or_received = 'Received' AND LOWER(f.file_name) LIKE '%%.xml'
          AND f.creation > DATE_SUB(NOW(), INTERVAL 30 DAY)""", acct, as_dict=True):
        try:
            content = _file_bytes(f.file_url)
            if frappe.db.exists("SC E-Invoice Inbox", {"xml_sha256": hashlib.sha256(content).hexdigest()}):
                continue
            frappe.db.savepoint("f33_mail")  # HDND-D-06: savepoint tường minh (không dùng with)
            try:
                frappe.get_doc({"doctype": "SC E-Invoice Inbox", "xml_file": f.file_url, "source": "Hộp thư"}).insert(
                    ignore_permissions=True)
            except Exception:
                frappe.db.rollback(save_point="f33_mail")
                raise
            n += 1
        except Exception:
            frappe.log_error(title="F33 hộp thư hóa đơn", message=frappe.get_traceback())
    return n
