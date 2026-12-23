"""F34 — Đề nghị thanh toán và lịch thanh toán.

Đề nghị (SC Payment Request) từ hóa đơn đến hạn, kèm hồ sơ thanh toán tự gom; duyệt F03 (KTT → GĐ); KT tạo phiếu chi
(SC Payment Entry) từ đề nghị đã duyệt, phân bổ vào hóa đơn; thanh toán một phần giữ phần còn lại (E4).
Tạm ứng theo hợp đồng (E2) khấu trừ dần bằng phiếu "Khấu trừ tạm ứng" (không phát sinh tiền).
"""

import csv
import io
import json

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, now, nowdate

OPEN_EXCLUDE = ("Đã chi", "Hủy")
DEDUCT = "Khấu trừ tạm ứng"
NET = {"Net 30": 30, "Net 60": 60, "Net 90": 90, "COD": 0}


# ---------------------------------------------------------------------------
# Hạn thanh toán hóa đơn
# ---------------------------------------------------------------------------
def contract_of_pi(pi):
    po_items = [r.po_item_ref for r in pi.items if r.get("po_item_ref")]
    fc = None
    if po_items:
        fc = frappe.db.get_value("SC Purchase Order Item", {"name": ["in", po_items], "sc_framework_contract": ["is", "set"]},
                                 "sc_framework_contract")
    if not fc and pi.get("purchase_order"):
        fc = frappe.db.get_value("SC Purchase Order Item", {"parent": pi.purchase_order, "sc_framework_contract": ["is", "set"]},
                                 "sc_framework_contract")
    return fc


def due_date_for(pi):
    """Hạn = ngày hóa đơn + thời hạn thanh toán của hợp đồng (mặc định 90) / điều khoản NCC / 30 ngày."""
    fc = contract_of_pi(pi)
    days = None
    if fc:
        days = frappe.db.get_value("Framework Contract", fc, "sc_payment_terms_days")
        days = cint(days) if days is not None else 90
    if days is None and pi.supplier:
        days = NET.get(frappe.db.get_value("SC Supplier", pi.supplier, "payment_terms") or "")
    return add_days(pi.invoice_date or nowdate(), 30 if days is None else days)


# ---------------------------------------------------------------------------
# Hóa đơn được chọn
# ---------------------------------------------------------------------------
def _receipts_of(pi_name):
    rows = frappe.db.sql("""SELECT DISTINCT pri.parent FROM `tabSC PI Item` pii
        JOIN `tabSC Purchase Receipt Item` pri ON pri.name = pii.pr_item_ref WHERE pii.parent = %s""", pi_name)
    out = [r[0] for r in rows]
    hdr = frappe.db.get_value("SC Purchase Invoice", pi_name, "purchase_receipt")
    if hdr and hdr not in out:
        out.append(hdr)
    return out


def blockers(pi_name):
    """E1: hóa đơn còn chênh lệch (F33) / bị giữ thanh toán / phiếu nhận thiếu chứng từ (F20)."""
    pi = frappe.db.get_value("SC Purchase Invoice", pi_name, ["payment_hold", "sc_match_status", "docstatus",
                                                             "three_way_match_status"], as_dict=True)
    out = []
    if not pi or pi.docstatus != 1:
        out.append(_("hóa đơn chưa ghi sổ"))  # UX-R2-G3-12
        return out
    if cint(pi.payment_hold):
        out.append(hold_reason(pi))  # UX-R3-G4-09: nêu đúng lý do giữ
    if pi.sc_match_status == "Chênh lệch":
        out.append(_("hóa đơn điện tử còn chênh lệch"))
    # UX-R2-G3-12: nêu cụ thể thiếu chứng từ nào ở phiếu nhận nào
    miss = []
    for pr in _receipts_of(pi_name):
        docs = frappe.get_all("SC Receipt Doc Checklist", filters={"parent": pr, "parenttype": "SC Purchase Receipt", "is_blocking": 1,
                                                                   "received": 0}, fields=["doc_type", "item", "batch_no"], order_by="idx")
        if docs:
            names = []
            for d in docs:
                n = d.doc_type + (f" ({d.batch_no or d.item})" if (d.batch_no or d.item) else "")
                if n not in names:
                    names.append(n)
            miss.append(_("{0} thiếu {1}").format(pr, ", ".join(names)))
    if miss:
        out.append(_("phiếu nhận thiếu chứng từ bắt buộc: {0}").format("; ".join(miss)))
    return out


def hold_reason(pi):
    """UX-R3-G4-09: lý do giữ thanh toán của hóa đơn (dict có sc_match_status, three_way_match_status)."""
    if pi.get("sc_match_status") == "Ghi nhận có duyệt KTT" and pi.get("three_way_match_status") != "Mismatch":
        return _("đang giữ thanh toán (ghi nhận chênh lệch HĐĐT — chờ Kế toán trưởng / Giám đốc duyệt hoặc KTT gỡ giữ)")
    if pi.get("three_way_match_status") == "Mismatch":
        return _("đang giữ thanh toán (lệch đối chiếu ba chiều — chờ Giám đốc duyệt hoặc Kế toán trưởng gỡ giữ)")
    return _("đang giữ thanh toán (chờ Kế toán trưởng gỡ giữ)")


def recheck_open_requests(doc):
    """UX-R3-G4-03: khi trình / duyệt / ghi sổ đề nghị thanh toán — kiểm lại BR02 có khóa hóa đơn (FOR UPDATE, locking read):
    tổng đề nghị đang mở khác (chưa hủy, chưa chi xong, chưa bị từ chối) + đề nghị này không vượt số còn nợ."""
    if doc.get("request_type") == "Tạm ứng":
        return
    for r in doc.invoices or []:
        if not r.purchase_invoice:
            continue
        row = frappe.db.sql("SELECT outstanding_amount FROM `tabSC Purchase Invoice` WHERE name = %s FOR UPDATE", r.purchase_invoice)
        out = flt(row[0][0]) if row else 0
        others = frappe.db.sql("""SELECT r.name, i.amount_to_pay - i.paid_amount FROM `tabSC Payment Request Invoice` i
            JOIN `tabSC Payment Request` r ON r.name = i.parent
            WHERE i.purchase_invoice = %s AND r.docstatus < 2 AND r.status NOT IN %s AND r.name != %s
              AND IFNULL(r.approval_status, '') != 'Từ chối' FOR UPDATE""", (r.purchase_invoice, OPEN_EXCLUDE, doc.name or ""))
        other = sum(flt(x[1]) for x in others)
        left = flt(r.amount_to_pay) - flt(r.get("paid_amount"))
        if left + other > out + 0.5:
            frappe.throw(_("Hóa đơn {0}: đã có {1} trên đề nghị đang mở ({2}); đề nghị này thêm {3} sẽ vượt số còn nợ {4}.").format(
                r.invoice_no or r.purchase_invoice, _vnd(other), ", ".join(x[0] for x in others), _vnd(left), _vnd(out)),
                title=_("F34-BR02"))


def requested_open(pi_name, exclude=None):
    """Phần đã đề nghị chưa chi trên các đề nghị đang mở (BR02)."""
    return flt(frappe.db.sql("""SELECT COALESCE(SUM(i.amount_to_pay - i.paid_amount), 0) FROM `tabSC Payment Request Invoice` i
        JOIN `tabSC Payment Request` r ON r.name = i.parent
        WHERE i.purchase_invoice = %s AND r.docstatus < 2 AND r.status NOT IN %s AND r.name != %s""",
                                (pi_name, OPEN_EXCLUDE, exclude or ""))[0][0])


def open_request_names(pi_name, exclude=None):
    """UX-P04: tên các đề nghị đang mở có hóa đơn này — để ghi chú "Đã nằm trên SC-DNTT-…"."""
    return frappe.db.sql_list("""SELECT DISTINCT r.name FROM `tabSC Payment Request Invoice` i
        JOIN `tabSC Payment Request` r ON r.name = i.parent
        WHERE i.purchase_invoice = %s AND r.docstatus < 2 AND r.status NOT IN %s AND r.name != %s
          AND i.amount_to_pay - i.paid_amount > 0 ORDER BY r.name""", (pi_name, OPEN_EXCLUDE, exclude or ""))


def _money(v):
    """Số tiền theo cách hiển thị ở các ô (không đuôi ,00) — UX-P05."""
    return frappe.utils.fmt_money(flt(v), precision=0) + " ₫"


def advance_available(fc, exclude=None):
    """Tạm ứng còn khấu trừ được của hợp đồng (đã tạm ứng − đã khấu trừ − đang đề nghị khấu trừ)."""
    paid, ded = frappe.db.get_value("Framework Contract", fc, ["sc_advance_paid", "sc_advance_deducted"]) or (0, 0)
    pending = flt(frappe.db.sql("""SELECT COALESCE(SUM(r.advance_deducted), 0) FROM `tabSC Payment Request` r
        WHERE r.framework_contract = %s AND r.request_type = 'Thanh toán' AND r.docstatus < 2 AND r.status NOT IN %s
          AND r.name != %s AND NOT EXISTS (SELECT 1 FROM `tabSC Payment Entry` pe WHERE pe.sc_payment_request = r.name
          AND pe.payment_method = %s AND pe.docstatus = 1)""", (fc, OPEN_EXCLUDE, exclude or "", DEDUCT))[0][0])
    return flt(paid) - flt(ded) - pending


# ---------------------------------------------------------------------------
# Đề nghị
# ---------------------------------------------------------------------------
def _vnd(v):
    return f"{flt(v):,.0f}".replace(",", ".") + " ₫"


def validate_request(doc):
    from supplycore.utils.supplier_docs import check_payment
    check_payment(doc)  # E3 / F11-BR03
    if doc.request_type == "Tạm ứng":
        _validate_advance(doc)
    else:
        _validate_invoices(doc)
    doc.total = flt(doc.advance_amount) if doc.request_type == "Tạm ứng" else sum(flt(r.amount_to_pay) for r in doc.invoices)
    doc.advance_deducted = 0 if doc.request_type == "Tạm ứng" else sum(flt(r.advance_deduct) for r in doc.invoices)
    doc.net_total = flt(doc.total) - flt(doc.advance_deducted)
    if doc.request_type != "Tạm ứng" and doc.supplier and doc.docstatus == 0:
        # UX-V52-05: không đề nghị trả vượt công nợ ròng của NCC (đã trừ giấy báo nợ chưa cấn trừ)
        net = flt(frappe.db.sql("""SELECT COALESCE(SUM(outstanding_amount), 0) FROM `tabSC Purchase Invoice`
            WHERE docstatus = 1 AND supplier = %s AND COALESCE(is_credit_note, 0) = 0""", doc.supplier)[0][0])  # UX-R2-G3-01
        other = sum(requested_open(r.purchase_invoice, exclude=doc.name) for r in doc.invoices)
        cred = supplier_credits([doc.supplier]).get(doc.supplier)
        if cred and flt(doc.total) > net - other + 0.5:
            frappe.throw(_("Đề nghị trả {0} vượt công nợ ròng của NCC {1} (đã trừ giấy báo nợ {2}: {3}). Giảm số đề nghị.").format(
                _vnd(doc.total), _vnd(max(net - other, 0)), ", ".join(cred["names"]), _vnd(cred["left"])),
                title=_("Còn giấy báo nợ chưa cấn trừ"))
    if doc.docstatus == 0 and doc.supplier:
        # UX-R7-G3-01: cảnh báo sớm khi lưu nháp (không chặn) — chặn thật ở bước trình (require_bank)
        cash = flt(doc.advance_amount) if doc.request_type == "Tạm ứng" else flt(doc.net_total)
        if cash > 0.5 and (not (doc.bank_account_no or "").strip() or not (doc.bank_name or "").strip()):
            frappe.msgprint(NO_BANK_MSG() + _(" (sau khi xác nhận, bấm \"Lưu\" để nạp lại tài khoản)."),
                            title=_("Thiếu tài khoản thụ hưởng"), indicator="orange", alert=True)
    if doc.docstatus == 0 and not doc.docs_checklist:
        fill_docs(doc)
    if doc.docstatus == 0:
        sync_status(doc)


def NO_BANK_MSG():
    """UX-R7-G3-01: câu báo chung khi NCC chưa có tài khoản thụ hưởng (lịch thanh toán / lập đề nghị)."""
    return _("NCC chưa có số tài khoản / ngân hàng thụ hưởng — nhập tài khoản trên hồ sơ NCC và nhờ kế toán khác / "
             "Kế toán trưởng xác nhận rồi mới lập đề nghị")


def require_bank(doc):
    """UX-RT-G3 D9-05: đề nghị có phần chi chuyển khoản phải có số tài khoản và ngân hàng thụ hưởng ngay khi trình duyệt."""
    cash = flt(doc.advance_amount) if doc.request_type == "Tạm ứng" else flt(doc.net_total)
    if cash > 0.5 and (not (doc.bank_account_no or "").strip() or not (doc.bank_name or "").strip()):
        frappe.throw(_("NCC {0} chưa có số tài khoản / ngân hàng thụ hưởng — cập nhật tài khoản trên hồ sơ NCC (kế toán xác nhận) "
                       "rồi bấm \"Lưu\" trên đề nghị để nạp lại tài khoản trước khi trình duyệt.").format(doc.supplier_name or doc.supplier),  # UX-R7-G3-01
                     title=_("Thiếu tài khoản thụ hưởng"))


def _validate_advance(doc):
    if not doc.framework_contract:
        frappe.throw(_("Đề nghị tạm ứng phải chọn hợp đồng"))
    fc = frappe.db.get_value("Framework Contract", doc.framework_contract, ["supplier", "total_value", "sc_advance_pct", "sc_advance_paid"],
                             as_dict=True)
    if fc.supplier != doc.supplier:
        frappe.throw(_("Hợp đồng {0} không thuộc NCC {1}").format(doc.framework_contract, doc.supplier))
    if doc.invoices:
        frappe.throw(_("Đề nghị tạm ứng không kèm hóa đơn"))
    if flt(doc.advance_amount) <= 0:
        frappe.throw(_("Nhập số tiền tạm ứng"))
    pending = flt(frappe.db.sql("""SELECT COALESCE(SUM(advance_amount - paid_amount), 0) FROM `tabSC Payment Request`
        WHERE framework_contract = %s AND request_type = 'Tạm ứng' AND docstatus < 2 AND status NOT IN %s AND name != %s""",
                                (doc.framework_contract, OPEN_EXCLUDE, doc.name or ""))[0][0])
    cap = flt(fc.total_value) * flt(fc.sc_advance_pct) / 100 - flt(fc.sc_advance_paid) - pending
    _v = lambda x: f"{flt(x):,.0f}".replace(",", ".") + " ₫"
    if flt(fc.sc_advance_pct) <= 0:  # UX-V51-06
        frappe.throw(_("Hợp đồng {0} không quy định tạm ứng — không lập được đề nghị tạm ứng theo hợp đồng này.").format(
            doc.framework_contract), title=_("Không có điều khoản tạm ứng"))
    if flt(doc.advance_amount) > cap + 0.5:
        frappe.throw(_("Tạm ứng vượt mức cho phép của hợp đồng ({0}% giá trị; còn được tạm ứng {1})").format(
            f"{flt(fc.sc_advance_pct):g}".replace(".", ","), _v(max(cap, 0))), title=_("Vượt mức tạm ứng"))


def _validate_invoices(doc):
    if not doc.invoices:
        frappe.throw(_("Chọn hóa đơn cần thanh toán"))
    seen = set()
    for r in doc.invoices:
        if r.purchase_invoice in seen:
            frappe.throw(_("Hóa đơn {0} lặp lại").format(r.purchase_invoice))
        seen.add(r.purchase_invoice)
        pi = frappe.db.get_value("SC Purchase Invoice", r.purchase_invoice,
                                 ["supplier", "supplier_invoice_no", "invoice_date", "due_date", "outstanding_amount"], as_dict=True)
        if not pi or pi.supplier != doc.supplier:
            frappe.throw(_("Hóa đơn {0} không thuộc NCC {1}").format(r.purchase_invoice, doc.supplier))
        if doc.docstatus == 0:
            b = blockers(r.purchase_invoice)
            if b:  # E1
                frappe.throw(_("Hóa đơn {0}: {1}").format(r.purchase_invoice, "; ".join(b)), title=_("F34-E1"))
        r.invoice_no, r.invoice_date, r.due_date = pi.supplier_invoice_no, pi.invoice_date, pi.due_date
        if doc.docstatus == 0:
            r.outstanding = flt(pi.outstanding_amount)
        if flt(r.amount_to_pay) <= 0:
            frappe.throw(_("Hóa đơn {0}: số đề nghị trả phải > 0").format(r.purchase_invoice))
        if doc.docstatus == 0 and flt(r.amount_to_pay) > flt(r.outstanding) + 0.5:  # BR01
            frappe.throw(_("Dòng {0} – hóa đơn {1}: đề nghị {2} vượt số còn nợ {3}").format(
                r.idx, r.invoice_no or r.purchase_invoice, _money(r.amount_to_pay), _money(r.outstanding)), title=_("F34-BR01"))
        other = requested_open(r.purchase_invoice, doc.name)
        if doc.docstatus == 0 and flt(r.amount_to_pay) + other > flt(r.outstanding) + 0.5:  # BR02, AC01
            frappe.throw(_("Dòng {0} – hóa đơn {1}: đã có {2} trên đề nghị đang mở ({3}); thêm {4} sẽ vượt số còn nợ {5}").format(
                r.idx, r.invoice_no or r.purchase_invoice, _money(other), ", ".join(open_request_names(r.purchase_invoice, doc.name)),
                _money(r.amount_to_pay), _money(r.outstanding)), title=_("F34-BR02"))
        if flt(r.advance_deduct) < 0 or flt(r.advance_deduct) > flt(r.amount_to_pay):
            # UX-R2-G3-09: nêu rõ giới hạn — không âm, không vượt số đề nghị của dòng và số tạm ứng còn khấu trừ được
            left = advance_available(doc.framework_contract, doc.name) if doc.framework_contract else 0
            frappe.throw(_("Dòng {0} – hóa đơn {1}: khấu trừ tạm ứng {2} không hợp lệ — phải từ 0 đến số đề nghị của dòng {3}{4}.").format(
                r.idx, r.invoice_no or r.purchase_invoice, _vnd(r.advance_deduct), _vnd(r.amount_to_pay),
                _("; tạm ứng hợp đồng {0} còn khấu trừ được {1}").format(doc.framework_contract, _vnd(left)) if doc.framework_contract else ""),
                title=_("Khấu trừ tạm ứng không hợp lệ"))
    if doc.framework_contract and frappe.db.get_value("Framework Contract", doc.framework_contract, "supplier") != doc.supplier:
        frappe.throw(_("Hợp đồng {0} không thuộc NCC {1}").format(doc.framework_contract, doc.supplier))  # UX-V102-02
    ded = sum(flt(r.advance_deduct) for r in doc.invoices)
    if ded and doc.docstatus == 0:
        if not doc.framework_contract:
            frappe.throw(_("Khấu trừ tạm ứng phải chọn hợp đồng"))
        for r in doc.invoices:  # UX-V102-02: chỉ khấu trừ tạm ứng vào hóa đơn thuộc chính hợp đồng đó
            if flt(r.advance_deduct) > 0:
                fc = contract_of_pi(frappe.get_doc("SC Purchase Invoice", r.purchase_invoice))
                if fc != doc.framework_contract:
                    frappe.throw(_("Dòng {0} – hóa đơn {1} {2}, không khấu trừ được tạm ứng của hợp đồng {3}. Bỏ số khấu trừ ở dòng này.").format(
                        r.idx, r.invoice_no or r.purchase_invoice,
                        _("thuộc hợp đồng {0}").format(fc) if fc else _("không thuộc hợp đồng nào"), doc.framework_contract),
                        title=_("Khấu trừ sai hợp đồng"))
        avail = advance_available(doc.framework_contract, doc.name)
        if ded > avail + 0.5:
            frappe.throw(_("Khấu trừ {0} vượt số tạm ứng còn khấu trừ được của hợp đồng {1}: {2}").format(
                _vnd(ded), doc.framework_contract, _vnd(avail)), title=_("Khấu trừ tạm ứng vượt"))  # UX-R2-G3-09


def _step_role(doc):
    try:
        steps = json.loads(doc.approval_steps or "[]") if isinstance(doc.approval_steps, str) else (doc.approval_steps or [])
    except ValueError:
        steps = []
    s = next((x for x in steps if cint(x.get("step_no")) == cint(doc.current_step)), None)
    return (s or {}).get("role")


def sync_status(doc, persist=False):
    if doc.docstatus == 2:
        st = "Hủy"
    elif doc.docstatus == 1:
        paid, total = flt(doc.paid_amount), flt(doc.total)
        st = "Đã chi" if total and paid >= total - 0.5 else ("Đã chi một phần" if paid > 0 else "Đã duyệt")
        # UX-R3-G3-02: phần còn lại đã được cấn trừ giấy báo nợ (hóa đơn hết nợ) → đề nghị coi như đã chi xong
        if st == "Đã chi một phần" and doc.get("request_type") != "Tạm ứng" and doc.get("invoices") and all(
                flt(frappe.db.get_value("SC Purchase Invoice", r.purchase_invoice, "outstanding_amount")) <= 0.5
                for r in doc.invoices if r.purchase_invoice):
            st = "Đã chi"
    elif doc.get("approval_status") == "Chờ duyệt":
        st = "Chờ GĐ" if _step_role(doc) == "SupplyCore Executive" else "Chờ KTT"
    else:
        st = "Nháp"
    if st != doc.status:
        doc.status = st
        if persist:
            doc.db_set("status", st, update_modified=False)
    return st


def on_cancel(doc):
    pes = frappe.get_all("SC Payment Entry", filters={"sc_payment_request": doc.name, "docstatus": 1}, pluck="name")
    if pes:
        frappe.throw(_("Đề nghị đã chi {0} theo phiếu {1} — hủy phiếu chi trước (đề nghị sẽ về Đã duyệt), sau đó mới hủy đề nghị.").format(
            frappe.format(doc.paid_amount, {"fieldtype": "Currency"}), ", ".join(pes)))
    # UX-V54-04: phiếu chi nháp lập theo đề nghị này không còn căn cứ → xóa theo
    for pe in frappe.get_all("SC Payment Entry", filters={"sc_payment_request": doc.name, "docstatus": 0}, pluck="name"):
        frappe.delete_doc("SC Payment Entry", pe, ignore_permissions=True, force=True)
        frappe.msgprint(_("Đã xóa phiếu chi nháp {0} lập theo đề nghị này").format(pe), alert=True)
    doc.db_set("status", "Hủy")


def fill_docs(doc):
    """(2) Tự đính kèm hồ sơ có sẵn: hóa đơn (XML), phiếu nhập, biên bản kiểm nhập, giao nhận, hợp đồng / phụ lục."""
    rows, seen = [], set()

    def add(kind, dt, name, attached=1, note=None):
        if (dt, name) in seen:
            return
        seen.add((dt, name))
        rows.append({"doc_kind": kind, "reference_doctype": dt, "reference_name": name, "attached": attached, "note": note})

    fcs = {doc.framework_contract} if doc.framework_contract else set()
    for r in doc.invoices:
        add(_("Hóa đơn"), "SC Purchase Invoice", r.purchase_invoice)
        ei = frappe.db.get_value("SC Purchase Invoice", r.purchase_invoice, "sc_einvoice")
        if ei:
            add(_("Hóa đơn điện tử XML"), "SC E-Invoice Inbox", ei)
        pi = frappe.get_doc("SC Purchase Invoice", r.purchase_invoice)
        fc = contract_of_pi(pi)
        if fc:
            fcs.add(fc)
        for pr in _receipts_of(r.purchase_invoice):
            add(_("Phiếu nhập kho"), "SC Purchase Receipt", pr)
            rec = frappe.db.get_value("SC Inspection Record Receipt", {"purchase_receipt": pr, "parenttype": "SC Receiving Inspection Record"},
                                      "parent")
            add(_("Biên bản kiểm nhập"), "SC Receiving Inspection Record" if rec else "SC Purchase Receipt", rec or pr,
                1 if rec else 0, None if rec else _("Chưa có biên bản kiểm nhập"))
            gn = frappe.db.get_value("SC Receipt Doc Checklist", {"parent": pr, "doc_type": "Hóa đơn GTGT hoặc phiếu giao hàng"},
                                     ["received", "doc_no"], as_dict=True)
            rows.append({"doc_kind": _("Biên bản / phiếu giao nhận"), "reference_doctype": "SC Purchase Receipt", "reference_name": pr,
                         "attached": cint(gn.received) if gn else 0, "note": (gn.doc_no if gn else None) or None})
    for fc in fcs:
        add(_("Hợp đồng"), "Framework Contract", fc)
        for am in frappe.get_all("SC Contract Amendment", filters={"framework_contract": fc, "docstatus": 1}, pluck="name"):
            add(_("Phụ lục hợp đồng"), "SC Contract Amendment", am)
    doc.set("docs_checklist", rows)


# ---------------------------------------------------------------------------
# Phiếu chi
# ---------------------------------------------------------------------------
def _settled(req, pi=None, method=None):
    cond, args = "", [req]
    if pi:
        cond += " AND ref.purchase_invoice = %s"
        args.append(pi)
    if method == DEDUCT:
        cond += " AND pe.payment_method = %s"
        args.append(DEDUCT)
    elif method == "cash":
        cond += " AND pe.payment_method != %s"
        args.append(DEDUCT)
    return flt(frappe.db.sql(f"""SELECT COALESCE(SUM(ref.allocated_amount), 0) FROM `tabSC Payment Reference` ref
        JOIN `tabSC Payment Entry` pe ON pe.name = ref.parent WHERE pe.sc_payment_request = %s AND pe.docstatus = 1{cond}""",
                                 args)[0][0])


def make_payment_entry(doc):
    """(4) AC02: phiếu chi nháp phân bổ đúng hóa đơn; khấu trừ tạm ứng tách phiếu riêng."""
    if not ({"SupplyCore Accountant", "SupplyCore Chief Accountant", "System Manager"} & set(frappe.get_roles())):
        frappe.throw(_("Chỉ Kế toán / Kế toán trưởng lập phiếu chi"), frappe.PermissionError)
    if doc.docstatus != 1 or doc.status not in ("Đã duyệt", "Đã chi một phần"):
        frappe.throw(_("Chỉ lập phiếu chi cho đề nghị đã duyệt"))
    draft = frappe.db.get_value("SC Payment Entry", {"sc_payment_request": doc.name, "docstatus": 0}, "name")
    if draft:  # UX-V102 nhỏ: nêu số phiếu nháp để mở tiếp
        frappe.throw(_("Đã có phiếu chi nháp {0} cho đề nghị này — mở phiếu đó để ghi sổ hoặc xóa trước khi lập lại.").format(draft))
    base = {"doctype": "SC Payment Entry", "supplier": doc.supplier, "payment_date": nowdate(), "sc_payment_request": doc.name,
            "bank_account": doc.bank_account_no, "remarks": doc.remarks or _("Thanh toán theo đề nghị {0}").format(doc.name)}
    made = []
    if doc.request_type == "Tạm ứng":
        amt = flt(doc.advance_amount) - flt(doc.paid_amount)
        pe = frappe.get_doc(dict(base, payment_method="Bank Transfer", amount=amt,
                                 remarks=_("Tạm ứng hợp đồng {0} theo đề nghị {1}").format(_contract_no(doc.framework_contract), doc.name)))
        pe.flags.ignore_permissions = True
        pe.insert()
        return [pe.name]
    cash_refs, ded_refs = [], []
    for r in doc.invoices:
        ded_left = flt(r.advance_deduct) - _settled(doc.name, r.purchase_invoice, DEDUCT)
        cash_left = flt(r.amount_to_pay) - flt(r.advance_deduct) - _settled(doc.name, r.purchase_invoice, "cash")
        out = flt(frappe.db.get_value("SC Purchase Invoice", r.purchase_invoice, "outstanding_amount"))
        if ded_left > 0.5:
            ded_refs.append({"purchase_invoice": r.purchase_invoice, "allocated_amount": min(ded_left, out)})
            out -= min(ded_left, out)
        if cash_left > 0.5 and out > 0.5:
            cash_refs.append({"purchase_invoice": r.purchase_invoice, "allocated_amount": min(cash_left, out)})
    for method, refs in ((DEDUCT, ded_refs), ("Bank Transfer", cash_refs)):
        if not refs:
            continue
        pe = frappe.get_doc(dict(base, payment_method=method, amount=sum(x["allocated_amount"] for x in refs), references=refs))
        pe.flags.ignore_permissions = True
        pe.insert()
        made.append(pe.name)
    if not made:
        frappe.throw(_("Đề nghị không còn số tiền phải chi"))
    return made


def on_pe_change(pe, method=None):
    """PE submit / cancel → cập nhật đề nghị (Đã chi một phần / Đã chi) và tạm ứng hợp đồng."""
    req = pe.get("sc_payment_request")
    if not req:
        return
    doc = frappe.get_doc("SC Payment Request", req)
    if doc.request_type == "Tạm ứng":
        paid = flt(frappe.db.sql("""SELECT COALESCE(SUM(amount), 0) FROM `tabSC Payment Entry`
            WHERE sc_payment_request = %s AND docstatus = 1""", req)[0][0])
    else:
        for r in doc.invoices:
            r.db_set("paid_amount", _settled(req, r.purchase_invoice), update_modified=False)
        paid = _settled(req)
    if pe.docstatus == 1:
        last = pe.name
    else:  # UX-V27-02: hủy phiếu chi → trỏ về phiếu chi còn hiệu lực gần nhất (nếu có)
        last = frappe.db.get_value("SC Payment Entry", {"sc_payment_request": req, "docstatus": 1}, "name", order_by="creation desc")
    doc.db_set({"paid_amount": paid, "payment_entry": last}, update_modified=False)
    doc.paid_amount = paid
    sync_status(doc, persist=True)
    if doc.framework_contract:
        _recalc_advance(doc.framework_contract)


def _recalc_advance(fc):
    paid = flt(frappe.db.sql("""SELECT COALESCE(SUM(pe.amount), 0) FROM `tabSC Payment Entry` pe
        JOIN `tabSC Payment Request` r ON r.name = pe.sc_payment_request
        WHERE r.framework_contract = %s AND r.request_type = 'Tạm ứng' AND pe.docstatus = 1""", fc)[0][0])
    ded = flt(frappe.db.sql("""SELECT COALESCE(SUM(pe.amount), 0) FROM `tabSC Payment Entry` pe
        JOIN `tabSC Payment Request` r ON r.name = pe.sc_payment_request
        WHERE r.framework_contract = %s AND pe.payment_method = %s AND pe.docstatus = 1""", (fc, DEDUCT))[0][0])
    frappe.db.set_value("Framework Contract", fc, {"sc_advance_paid": paid, "sc_advance_deducted": ded}, update_modified=False)


# ---------------------------------------------------------------------------
# Lịch thanh toán, ủy nhiệm chi, alert
# ---------------------------------------------------------------------------
@frappe.whitelist()
def schedule(supplier=None, until=None):
    """(1) Hóa đơn còn nợ theo NCC, hạn, đã đề nghị, có chọn được không (E1)."""
    from supplycore.utils.guards import require as _guard, PAYMENT as _G
    _guard(_G, _("lịch thanh toán"))  # UX-D11-03
    if not frappe.has_permission("SC Purchase Invoice", "read"):
        frappe.throw(_("Không có quyền xem hóa đơn"), frappe.PermissionError)
    cond, args = "", {"u": getdate(until) if until else None}
    if supplier:
        cond += " AND pi.supplier = %(s)s"
        args["s"] = supplier
    if until:
        cond += " AND pi.due_date <= %(u)s"
    rows = frappe.db.sql(f"""SELECT pi.name, pi.supplier, s.supplier_name, pi.supplier_invoice_no, pi.invoice_date, pi.due_date,
            pi.grand_total, pi.outstanding_amount, DATEDIFF(pi.due_date, CURDATE()) AS days_left, s.bank_verified,
            IFNULL(s.bank_account_no, '') != '' AS has_bank, IFNULL(s.bank_name, '') != '' AS has_bank_name
        FROM `tabSC Purchase Invoice` pi JOIN `tabSC Supplier` s ON s.name = pi.supplier
        WHERE pi.docstatus = 1 AND pi.outstanding_amount > 0.5{cond}
          AND COALESCE(pi.is_credit_note, 0) = 0 AND COALESCE(pi.is_debit_note, 0) = 0
        ORDER BY pi.due_date, pi.supplier, pi.invoice_date, pi.name""", args, as_dict=True)
    # UX-R3-G3-03: giấy báo có (cả bản ghi cũ) không phải khoản phải trả
    # UX-R8-G3-02: thứ tự ổn định (hạn, NCC, ngày HĐ, số) — màn lịch và create_request phân bổ giấy báo nợ giống hệt nhau
    for r in rows:
        r.requested = requested_open(r.name)
        r.available = max(0, flt(r.outstanding_amount) - r.requested)
        r.open_requests = open_request_names(r.name) if r.requested else []
        r.blockers = blockers(r.name)
        if not (cint(r.has_bank) and cint(r.has_bank_name)):
            r.blockers.append(NO_BANK_MSG())  # UX-R7-G3-01: NCC chưa có tài khoản thụ hưởng — khóa ngay trên lịch
        elif not cint(r.bank_verified):
            r.blockers.append(_("TK ngân hàng NCC chưa được KT xác nhận"))
    allocate_debit_notes(rows)  # UX-R9-G3-04: sau khi biết dòng bị khóa — giấy báo nợ chỉ cấn vào hóa đơn chọn được
    return rows


def allocate_debit_notes(rows):
    """UX-V52-05 / UX-R8-G3-02: giấy báo nợ (trả hàng) chưa cấn trừ của NCC → giảm số còn đề nghị được (r.available),
    hóa đơn đến hạn trước trừ trước. rows phải đã sắp theo (due_date, supplier, invoice_date, name) — một hàm duy nhất
    cho cả màn lịch và create_request để số đề nghị = số "Còn đề nghị được" đang hiện."""
    credit = supplier_credits([r.supplier for r in rows])
    for r in rows:
        if r.get("blockers"):  # UX-R9-G3-04: hóa đơn đang bị khóa lập đề nghị không nhận giấy báo nợ
            continue
        c = credit.get(r.supplier)
        if c and c["left"] > 0.5 and flt(r.available) > 0:
            take = min(c["left"], flt(r.available))
            r.available = flt(r.available) - take
            c["left"] -= take
            r.credit_applied = take
            r.credit_notes = c["names"]
    return rows


def supplier_credits(suppliers):
    """Giấy báo nợ đã ghi sổ còn số âm (chưa cấn trừ) theo NCC."""
    out = {}
    if not suppliers:
        return out
    for d in frappe.db.sql("""SELECT supplier, name, -outstanding_amount amt FROM `tabSC Purchase Invoice`
            WHERE docstatus = 1 AND COALESCE(is_debit_note, 0) = 1 AND outstanding_amount < -0.5 AND supplier IN %s
            ORDER BY invoice_date, name""",
                           (tuple(set(suppliers)),), as_dict=True):
        c = out.setdefault(d.supplier, {"left": 0.0, "names": []})
        c["left"] += flt(d.amt)
        c["names"].append(d.name)
    return out


@frappe.whitelist(methods=["POST"])
def create_request(supplier, invoices, funding_source=None):
    """Từ lịch thanh toán: chọn hóa đơn → đề nghị nháp (đề nghị trả = phần còn có thể đề nghị)."""
    if not frappe.has_permission("SC Payment Request", "create"):
        frappe.throw(_("Không có quyền lập đề nghị thanh toán"), frappe.PermissionError)
    invs = json.loads(invoices) if isinstance(invoices, str) else invoices
    # UX-R3-G4-03: khóa các hóa đơn trước khi tính phần còn đề nghị được — 3 request cùng lúc chỉ ra 1 đề nghị
    for i in sorted(set(invs)):
        frappe.db.sql("SELECT name FROM `tabSC Purchase Invoice` WHERE name = %s FOR UPDATE", i)
    _avail = {r.name: r.available for r in schedule(supplier)}  # UX-V52-05 / UX-R8-G3-02: cùng phân bổ giấy báo nợ với màn lịch
    for i in invs:
        other = frappe.db.sql("""SELECT COALESCE(SUM(i.amount_to_pay - i.paid_amount), 0) FROM `tabSC Payment Request Invoice` i
            JOIN `tabSC Payment Request` r ON r.name = i.parent WHERE i.purchase_invoice = %s AND r.docstatus < 2
              AND r.status NOT IN %s AND IFNULL(r.approval_status, '') != 'Từ chối' FOR UPDATE""", (i, OPEN_EXCLUDE))
        out = frappe.db.sql("SELECT outstanding_amount FROM `tabSC Purchase Invoice` WHERE name = %s FOR UPDATE", i)
        if i in _avail and out:
            _avail[i] = min(_avail[i], max(0, flt(out[0][0]) - flt(other[0][0])))
    # UX-R4-G3-08: hóa đơn không còn gì để đề nghị vì đã nằm trên đề nghị đang mở → nêu đề nghị đó (số, số tiền)
    for i in invs:
        if flt(_avail.get(i, 0)) <= 0.5:
            opens = frappe.db.sql("""SELECT r.name, SUM(i.amount_to_pay - i.paid_amount) amt FROM `tabSC Payment Request Invoice` i
                JOIN `tabSC Payment Request` r ON r.name = i.parent WHERE i.purchase_invoice = %s AND r.docstatus < 2
                  AND r.status NOT IN %s AND IFNULL(r.approval_status, '') != 'Từ chối' AND i.amount_to_pay - i.paid_amount > 0
                GROUP BY r.name ORDER BY r.name FOR UPDATE""", (i, OPEN_EXCLUDE), as_dict=True)
            # UX-R5-G4 (R4-G4-06): đọc có khóa — request song song (REPEATABLE READ) thấy đề nghị vừa được request kia ghi
            if opens:
                frappe.throw(_("Hóa đơn {0} đã nằm trên đề nghị thanh toán đang mở {1} — không lập đề nghị trùng. "
                               "Mở đề nghị đó để xử lý, hoặc hủy / từ chối nó trước khi lập lại.").format(
                    i, ", ".join(f"{o.name} ({_vnd(o.amt)})" for o in opens)), title=_("Đề nghị trùng (F34-BR02)"))
            b = blockers(i)
            frappe.throw(_("Hóa đơn {0}: {1}").format(i, "; ".join(b)) if b else
                         _("Hóa đơn {0} không còn số tiền nào để đề nghị thanh toán (đã thanh toán / cấn trừ hết).").format(i),
                         title=_("Không lập được đề nghị"))
    # UX-R7-G3-01: NCC chưa có số tài khoản / ngân hàng thụ hưởng → chặn ngay khi lập (trước đây chỉ chặn lúc trình)
    _bank = frappe.db.get_value("SC Supplier", supplier, ["bank_account_no", "bank_name"], as_dict=True) or {}
    if sum(flt(_avail.get(i, 0)) for i in invs) > 0.5 and not ((_bank.get("bank_account_no") or "").strip()
                                                              and (_bank.get("bank_name") or "").strip()):
        frappe.throw(NO_BANK_MSG(), title=_("Thiếu tài khoản thụ hưởng"))
    doc = frappe.get_doc({"doctype": "SC Payment Request", "supplier": supplier, "request_type": "Thanh toán",
                          "funding_source": funding_source or "Nguồn thu sự nghiệp",
                          "invoices": [{"purchase_invoice": i, "amount_to_pay": _avail.get(i, 0)} for i in invs]})
    fcs = {contract_of_pi(frappe.get_doc("SC Purchase Invoice", i)) for i in invs} - {None}
    if len(fcs) == 1:
        doc.framework_contract = fcs.pop()
    doc.insert()
    return doc.name


@frappe.whitelist()
def export_unc(names):
    """(5) File ủy nhiệm chi CSV theo cột cấu hình (Tiêu đề=trường)."""
    # UX-V35-05: chỉ kế toán / quản trị xuất ủy nhiệm chi (chứa số tài khoản NCC)
    if not ({"SupplyCore Accountant", "SupplyCore Chief Accountant", "System Manager"} & set(frappe.get_roles())) \
            and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ kế toán được xuất ủy nhiệm chi"), frappe.PermissionError)
    names = json.loads(names) if isinstance(names, str) and names.startswith("[") else [n for n in str(names).split(",") if n]
    spec = frappe.db.get_single_value("SupplyCore Settings", "payment_export_columns") or ""
    cols = [ln.split("=", 1) for ln in spec.splitlines() if "=" in ln]
    buf = io.StringIO()
    from supplycore.utils.safe_export import writer as _safe_writer
    w = _safe_writer(buf)  # UX-V31-D19-01: ghi chú / số hóa đơn bắt đầu bằng = + - @ không thành công thức
    w.writerow([c[0].strip() for c in cols])
    for i, n in enumerate(names, 1):
        d = frappe.get_doc("SC Payment Request", n)
        if not (d.bank_account_no or "").strip() or not (d.bank_name or "").strip():  # UX-V102-01
            frappe.throw(_("Đề nghị {0} (NCC {1}) chưa có số tài khoản / ngân hàng thụ hưởng — không xuất ủy nhiệm chi được. "
                           "Cập nhật tài khoản NCC, kế toán xác nhận, rồi lập lại đề nghị.").format(n, d.supplier_name or d.supplier),
                         title=_("Thiếu tài khoản thụ hưởng"))
        if not frappe.has_permission("SC Payment Request", "read", d):
            frappe.throw(_("Không có quyền"), frappe.PermissionError)
        if d.docstatus != 1:
            frappe.throw(_("Đề nghị {0} chưa duyệt").format(n))
        row = []
        for _t, field in cols:
            field = field.strip()
            v = i if field == "idx" else d.get(field)
            # UX-RT-G3 D9-05: ủy nhiệm chi tạm ứng theo số đã chi (phiếu chi), nội dung "Tạm ứng hợp đồng …"
            if d.request_type == "Tạm ứng":
                if field in ("total", "net_total", "advance_amount") and flt(d.paid_amount) > 0:
                    v = flt(d.paid_amount)
                if field == "remarks":
                    v = _("Tạm ứng hợp đồng {0} theo đề nghị {1}").format(_contract_no(d.framework_contract), d.name)  # UX-R2-G3-10
            if field == "remarks" and not v:
                v = _("Thanh toán HĐ {0} theo đề nghị {1}").format(", ".join(filter(None, (r.invoice_no for r in d.invoices))), d.name)
            if isinstance(v, float):  # UX-V50-05: số tiền VND không phần lẻ ("181500", không "181500.0")
                v = int(round(v)) if abs(v - round(v)) < 1e-6 else v
            row.append(v if v is not None else "")
        w.writerow(row)
    frappe.response["filename"] = f"uy_nhiem_chi_{nowdate()}.csv"
    frappe.response["filecontent"] = "﻿" + buf.getvalue()
    frappe.response["type"] = "download"


def daily_due_alert(on=None):
    """Alert invoice_due trước hạn N ngày (mặc định 7) cho kế toán."""
    d = getdate(on or nowdate())
    days = cint(frappe.db.get_single_value("SupplyCore Settings", "invoice_due_alert_days") or 7)
    users = frappe.get_all("Has Role", filters={"role": "SupplyCore Accountant", "parenttype": "User"}, pluck="parent")[:5] or ["Administrator"]
    n = 0
    for pi in frappe.get_all("SC Purchase Invoice", filters={"docstatus": 1, "outstanding_amount": [">", 0.5],
                                                             "due_date": ["between", [d, add_days(d, days)]]},
                             fields=["name", "supplier", "due_date", "outstanding_amount", "supplier_invoice_no"]):
        if frappe.db.exists("SC Alert", {"alert_type": "invoice_due", "reference_name": pi.name}):
            continue
        for u in users:
            frappe.get_doc({"doctype": "SC Alert", "alert_type": "invoice_due", "severity": "Warning", "alert_date": now(),
                            "reference_doctype": "SC Purchase Invoice", "reference_name": pi.name, "assigned_to": u,
                            "title": _("Hóa đơn {0} của {1} đến hạn {2}").format(pi.supplier_invoice_no or pi.name, pi.supplier,
                                                                                frappe.format(pi.due_date, {"fieldtype": "Date"}))[:140],
                            "message": _("Còn nợ {0}").format(frappe.format(pi.outstanding_amount, {"fieldtype": "Currency"}))}
                           ).insert(ignore_permissions=True)
        n += 1
    return n


@frappe.whitelist()
def supplier_bank(supplier):
    """UX-V66-12: chọn NCC trên đề nghị thanh toán → điền tài khoản thụ hưởng ngay (như fetch_from khi lưu)."""
    from supplycore.utils.guards import require as _guard, PAYMENT as _G
    _guard(_G, _("tài khoản ngân hàng NCC"))  # UX-D11-03
    frappe.has_permission("SC Supplier", "read", doc=supplier, throw=True)
    v = frappe.db.get_value("SC Supplier", supplier, ["bank_account_holder", "bank_account_no", "bank_name", "bank_verified"], as_dict=True) or {}
    return {"bank_account_holder": v.get("bank_account_holder") or "", "bank_account_no": v.get("bank_account_no") or "",
            "bank_name": v.get("bank_name") or "", "bank_verified": frappe.utils.cint(v.get("bank_verified"))}


def _contract_no(fc):
    """UX-R2-G3-10: số hợp đồng NCC / ngân hàng nhận ra (contract_number), không có thì mã hệ thống."""
    return (frappe.db.get_value("Framework Contract", fc, "contract_number") or fc) if fc else ""
