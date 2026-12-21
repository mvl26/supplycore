"""SC Purchase Invoice — hóa đơn NCC + 3-way match (M8, UC-24)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, today, now, add_days, getdate


# Tolerance & threshold (sẽ đọc từ SupplyCore Settings)
DEFAULT_MATCH_TOLERANCE_PCT = 1.0
DEFAULT_PO_OVERAGE_HARD_CAP_PCT = 5.0
DEFAULT_EXEC_THRESHOLD = 50_000_000


def _q(v):
    v = flt(v)
    return f"{v:,.3f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")


class SCPurchaseInvoice(Document):

    def validate(self):
        from supplycore.utils.validators import validate_supplier
        validate_supplier(self.supplier)
        self._compute_totals()
        self._auto_due_date()
        self._three_way_match()
        self._set_payment_hold()
        self._determine_approval_level()
        self._validate_duplicate_invoice()
        if self.docstatus == 0:
            self.status = "Draft"

    def before_submit(self):
        # UX-V78-11: số hóa đơn NCC còn là số tạm tự sinh → bắt nhập số thật trước khi ghi sổ
        if (self.supplier_invoice_no or "").startswith("AUTO-"):
            frappe.throw(_("Nhập Số HĐ NCC thật (số in trên hóa đơn) thay cho số tạm {0} trước khi trình duyệt / ghi sổ.").format(
                self.supplier_invoice_no), title=_("Thiếu số hóa đơn NCC"))
        # F03-BR01: duyệt theo SC Approval Rule (supplycore.utils.approval.before_submit);
        # approval_required_by chỉ còn để hiển thị.
        # UC-24 step 6: mismatch/force approved → require explanation
        if self.three_way_match_status in ("Mismatch", "Force Approved"):
            if not (self.mismatch_explanation and str(self.mismatch_explanation).strip()):
                frappe.throw(_("Hóa đơn lệch đơn mua / phiếu nhập — nhập \"Giải trình chênh lệch\" trên hóa đơn."),
                             title=_("Thiếu giải trình chênh lệch"))
        # BUG-006: chặn submit Hóa đơn mua có grand_total = 0 (trừ credit note).
        # Hóa đơn 0đ tạo dữ liệu rác trong báo cáo công nợ NCC.
        if not self.get("is_return") and flt(self.grand_total) <= 0:
            frappe.throw(_(
                "SC-E015 ZERO_INVOICE_TOTAL: Hóa đơn mua phải có Tổng > 0 "
                "(hiện {0}). Kiểm tra lại các dòng vật tư + đơn giá. "
                "Nếu là Credit Note, đánh dấu 'Là phiếu trả' (is_return)."
            ).format(self.grand_total), title="SC-E015 ZERO_INVOICE_TOTAL")

    def before_approval_start(self):
        # UX-V27-04: điều kiện ghi sổ kiểm ngay khi trình duyệt
        # UX-V79-01: số tạm AUTO-… chặn ngay khi trình duyệt (phiếu ở lại Nháp, sửa được)
        if (self.supplier_invoice_no or "").startswith("AUTO-"):
            frappe.throw(_("Nhập Số HĐ NCC thật (số in trên hóa đơn) thay cho số tạm {0} rồi mới trình duyệt.").format(
                self.supplier_invoice_no), title=_("Thiếu số hóa đơn NCC"))
        if self.three_way_match_status in ("Mismatch", "Force Approved") and not (self.mismatch_explanation or "").strip():
            frappe.throw(_("Hóa đơn lệch đơn mua / phiếu nhập — nhập \"Giải trình chênh lệch\" rồi mới trình duyệt. {0}").format(
                self._line_diffs()), title=_("Thiếu giải trình chênh lệch"))
        if not self.get("is_return") and flt(self.grand_total) <= 0:
            frappe.throw(_("Hóa đơn phải có tổng tiền lớn hơn 0"))

    def _prices_include_vat(self):
        """Dòng hóa đơn theo hợp đồng khung có thuế suất trên dòng hợp đồng → giá PO / phiếu nhập đã gồm VAT."""
        for r in self.items:
            if not r.get("po_item_ref"):
                continue
            fc = frappe.db.get_value("SC Purchase Order Item", r.po_item_ref, "sc_framework_contract")
            if fc and flt(frappe.db.get_value("FC Item", {"parent": fc, "item_code": r.item}, "vat_pct")) > 0:
                return True
        return False

    def _line_diffs(self):
        """UX-V27-05: chỉ ra dòng lệch giá với đơn mua."""
        if not self.purchase_order:
            return ""
        _k = (1 + flt(self.vat_rate) / 100) if self._prices_include_vat() else 1  # UX-V55-02
        po = {r.item: flt(r.rate) for r in frappe.get_all("SC Purchase Order Item", filters={"parent": self.purchase_order},
                                                        fields=["item", "rate"])}
        diffs = [_("dòng {0} ({1}): {2} so với đơn {3}").format(r.idx, r.get("item_name") or r.item,
                                                               frappe.format(r.rate, {"fieldtype": "Currency"}),
                                                               frappe.format(po[r.item], {"fieldtype": "Currency"}))
                 for r in self.items if r.item in po and abs(flt(r.rate) * _k - po[r.item]) > 1]
        out = (_("Dòng lệch giá: ") + "; ".join(diffs) + ".") if diffs else ""
        # UX-V49-02: số lượng hóa đơn vượt số đã nhận trên phiếu nhập
        if self.get("purchase_receipt"):
            got = {}
            for r in frappe.get_all("SC Purchase Receipt Item", filters={"parent": self.purchase_receipt}, fields=["item", "qty"]):
                got[r.item] = got.get(r.item, 0) + flt(r.qty)
            billed = {}
            for r in self.items:
                billed[r.item] = billed.get(r.item, 0) + flt(r.qty)
            over = [_("{0}: hóa đơn {1}, phiếu nhập {2} (vượt {3})").format(i, _q(q), _q(got.get(i, 0)), _q(q - got.get(i, 0)))
                    for i, q in billed.items() if q > got.get(i, 0) + 1e-9]
            if over:
                out = (out + " " if out else "") + _("Vượt số đã nhận: ") + "; ".join(over) + "."
        return out

    def _validate_duplicate_invoice(self):
        """UC-24 ngoại lệ: unique (supplier, supplier_invoice_no)."""
        if not (self.supplier and self.supplier_invoice_no):
            return
        existing = frappe.db.sql("""
            SELECT name FROM `tabSC Purchase Invoice`
            WHERE supplier = %s AND supplier_invoice_no = %s
              AND name != %s AND docstatus != 2
            LIMIT 1
        """, (self.supplier, self.supplier_invoice_no, self.name or ""))
        if existing:
            frappe.throw(_(
                "SC-E-PI-DUPLICATE: HĐ NCC số '{0}' của NCC {1} đã có trong PI {2}"
            ).format(self.supplier_invoice_no, self.supplier, existing[0][0]))

    def _set_payment_hold(self):
        """UC-24 6a: auto payment_hold khi Mismatch."""
        if self.three_way_match_status == "Mismatch":
            self.payment_hold = 1
        elif self.three_way_match_status not in ("Force Approved",):
            self.payment_hold = 0

    def on_submit(self):
        self._post_gl_entries()
        self.db_set("status", "Approved")
        self.db_set("approved_by", frappe.session.user
                    if frappe.session.user not in (None, "", "Guest") else "Administrator")
        self.db_set("approved_at", now())

    def before_cancel(self):
        # UX-V37-02: giấy báo nợ / hoàn tiền của phiếu trả NCC — phiếu trả trỏ tới chứng từ này nhưng thứ tự hủy đúng là
        # hủy giấy báo nợ trước rồi mới hủy phiếu trả, nên không coi liên kết ngược đó là chặn
        if self.get("is_debit_note") or self.get("is_credit_note"):
            self.ignore_linked_doctypes = tuple(set(getattr(self, "ignore_linked_doctypes", ()) or ()) | {"SC Purchase Receipt"})
        # UX-V57-01: giấy báo nợ đã cấn trừ vào hóa đơn qua phiếu chi → hủy phiếu chi trước
        if self.get("is_debit_note") and credit_offsets(self.name)[1] > 0.5:
            pes = frappe.db.sql("""SELECT name FROM `tabSC Payment Entry` WHERE docstatus = 1 AND sc_credit_offsets LIKE %s""",
                                (f"%{self.name}%",), pluck=True)
            frappe.throw(_("Giấy báo nợ đã được cấn trừ vào hóa đơn theo phiếu chi {0} — hủy phiếu chi trước.").format(", ".join(pes)),
                         title=_("Không hủy được"))

    def on_cancel(self):
        from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
        SCGLEntry.cancel_voucher("SC Purchase Invoice", self.name)
        self.db_set("status", "Cancelled")
        if self.get("return_against_pr"):
            for f in ("debit_note", "credit_note"):
                if frappe.db.get_value("SC Purchase Receipt", self.return_against_pr, f) == self.name:
                    frappe.db.set_value("SC Purchase Receipt", self.return_against_pr, f, None, update_modified=False)

    # ------------------------------------------------------------------
    def _compute_totals(self):
        # UX-V56-01: tiền VND làm tròn tới đồng (đơn giá giữ 2 số lẻ)
        subtotal = 0
        for r in self.items:
            r.rate = flt(r.rate, 2)
            r.amount = round(flt(r.qty) * flt(r.rate))
            subtotal += flt(r.amount)
        self.subtotal = subtotal
        self.vat_amount = round(flt(subtotal) * flt(self.vat_rate or 0) / 100)
        self.grand_total = self.subtotal + self.vat_amount
        # outstanding = grand_total - paid_amount
        self.outstanding_amount = flt(self.grand_total) - flt(self.paid_amount or 0)
        if self.get("is_debit_note"):
            # UX-V36-05: giấy báo nợ (trả hàng NCC) làm GIẢM công nợ phải trả — số còn lại ghi âm
            self.outstanding_amount = -abs(flt(self.grand_total))

    def _auto_due_date(self):
        if not self.due_date:
            # F34: ngày hóa đơn + thời hạn thanh toán của hợp đồng (mặc định 90) / điều khoản NCC / 30 ngày
            from supplycore.utils.payment_request import due_date_for
            self.due_date = due_date_for(self)

    # ------------------------------------------------------------------
    # 3-way match: PO ↔ PR ↔ PI
    # ------------------------------------------------------------------
    def _three_way_match(self):
        if not self.purchase_order:
            self.three_way_match_status = "Not Applicable"
            self.match_variance_amount = 0
            return

        po = frappe.db.get_value("SC Purchase Order", self.purchase_order,
                                   ["grand_total", "supplier", "docstatus"], as_dict=True)
        if not po or po.docstatus != 1:
            frappe.throw(_("Đơn mua {0} không tồn tại hoặc chưa ghi sổ").format(self.purchase_order),
                         title="SC-E009")

        if po.supplier != self.supplier:
            frappe.throw(_("NCC của đơn mua ({0}) khác NCC của hóa đơn ({1})").format(po.supplier, self.supplier),
                         title="SC-E009 SUPPLIER_MISMATCH")

        po_total = flt(po.grand_total)
        pi_total = flt(self.subtotal)  # so sánh trước thuế
        if self._prices_include_vat():
            pi_total = flt(self.subtotal) + flt(self.vat_amount)  # UX-V55-02: giá hợp đồng / phiếu nhập đã gồm VAT

        # PR total: cộng tất cả PR đã submit liên kết với PO này (trừ is_return)
        pr_total = flt(frappe.db.sql("""
            SELECT COALESCE(SUM(total_value), 0)
            FROM `tabSC Purchase Receipt`
            WHERE purchase_order = %s AND docstatus = 1 AND is_return = 0
        """, self.purchase_order)[0][0])

        tolerance = _get_tolerance_pct()
        # UX-V48-01: giao / lập hóa đơn từng phần — so hóa đơn với phần đã nhận mà chưa lập hóa đơn
        # (đơn mua chỉ còn là trần: tổng các hóa đơn không vượt đơn mua)
        billed_other = flt(frappe.db.sql("""
            SELECT COALESCE(SUM(subtotal), 0) FROM `tabSC Purchase Invoice`
            WHERE purchase_order = %s AND docstatus = 1 AND name != %s AND COALESCE(is_debit_note, 0) = 0
        """, (self.purchase_order, self.name or ""))[0][0])
        po_base, pr_base = po_total, pr_total
        if self.get("purchase_receipt"):
            # UX-V49-01: hóa đơn lập theo một phiếu nhập → so với đúng phiếu nhập đó (đơn mua có nhiều lần giao)
            pr_base = flt(frappe.db.get_value("SC Purchase Receipt", self.purchase_receipt, "total_value"))
            # UX-V81-01: hàng hội đồng không chấp nhận (biên bản đã ký) không tính vào số phải trả
            pr_base = max(pr_base - _rejected_value(self.purchase_receipt), 0)
            po_base = pr_base
        elif billed_other or (pr_total and pr_total < po_total * (1 - tolerance / 100)):
            pr_base = max(pr_total - billed_other, 0)
            po_base = pr_base if pr_total < po_total * (1 - tolerance / 100) else max(po_total - billed_other, 0)
        po_var_pct = abs(pi_total - po_base) / po_base * 100 if po_base else 0
        pr_var_pct = abs(pi_total - pr_base) / pr_base * 100 if pr_base else 0

        self.match_variance_amount = round(max(abs(pi_total - po_base),
                                                 abs(pi_total - pr_base) if pr_total else 0), 2)

        # Hard cap: PI > PO + 5% → throw
        if pi_total + billed_other > po_total * (1 + DEFAULT_PO_OVERAGE_HARD_CAP_PCT / 100):
            frappe.throw(
                _("Tiền hàng hóa đơn {0} vượt đơn mua {1} quá {2}%. {3}")
                .format(frappe.format(pi_total, {"fieldtype": "Currency"}),
                        frappe.format(po_total, {"fieldtype": "Currency"}),
                        DEFAULT_PO_OVERAGE_HARD_CAP_PCT, self._line_diffs()),
                title=_("Hóa đơn vượt đơn mua"))

        if po_var_pct <= tolerance and (pr_total == 0 or pr_var_pct <= tolerance):
            self.three_way_match_status = "Match"
        else:
            self.three_way_match_status = "Mismatch"
            frappe.msgprint(
                _("Đối chiếu ba chiều lệch: hóa đơn {0}, đơn mua {1} (lệch {2}%), phiếu nhập {3} (lệch {4}%). {5} "
                  "Nhập \"Giải trình chênh lệch\" trước khi trình duyệt.").format(
                    frappe.format(pi_total, {"fieldtype": "Currency"}),
                    frappe.format(po_base, {"fieldtype": "Currency"}),
                    round(po_var_pct, 2),
                    frappe.format(pr_base, {"fieldtype": "Currency"}),
                    round(pr_var_pct, 2), self._line_diffs(),
                ), indicator="orange", alert=True)

    # ------------------------------------------------------------------
    def _determine_approval_level(self):
        threshold = _get_exec_threshold()
        if self.three_way_match_status == "Mismatch":
            self.approval_required_by = "Executive"
        elif flt(self.grand_total) >= threshold:
            self.approval_required_by = "Executive"
        elif self.three_way_match_status == "Match":
            # UC-24 step 5: Match → Auto (kế toán submit không cần thêm duyệt)
            self.approval_required_by = "Auto"
        elif self.three_way_match_status == "Not Applicable":
            self.approval_required_by = "Manager"
        else:
            self.approval_required_by = "Auto"

    # ------------------------------------------------------------------
    # GL Entry posting (VAS pattern)
    # ------------------------------------------------------------------
    def _post_gl_entries(self):
        """
          Dr 152  Hàng tồn kho       subtotal
          Dr 1331 Thuế GTGT khấu trừ vat_amount  (nếu vat>0)
             Cr 331 Phải trả NCC      grand_total
        """
        from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry

        acc_inventory = _resolve_account("152")
        acc_vat = _resolve_account("1331")
        acc_payable = _resolve_account("331")

        if not (acc_inventory and acc_payable):
            frappe.msgprint(_("Chưa cấu hình SC GL Account 152 và 331 — bỏ qua GL post"),
                             indicator="orange", alert=True)
            return

        if self.get("is_debit_note"):
            # UX-V36-05: giấy báo nợ trả hàng — Nợ 331 / Có 152, Có 1331 (đảo bút toán mua)
            entries = [{"account": acc_payable, "debit": flt(self.grand_total), "party_type": "SC Supplier",
                        "party": self.supplier, "remarks": f"Giấy báo nợ {self.name} — giảm phải trả NCC"},
                       {"account": acc_inventory, "credit": flt(self.subtotal),
                        "remarks": f"Giấy báo nợ {self.name} — hàng trả NCC"}]
            if flt(self.vat_amount) > 0 and acc_vat:
                entries.append({"account": acc_vat, "credit": flt(self.vat_amount),
                                "remarks": f"Giấy báo nợ {self.name} — giảm VAT khấu trừ"})
            SCGLEntry.post_journal(entries=entries, voucher_type="SC Purchase Invoice", voucher_no=self.name,
                                   posting_date=self.invoice_date)
            return
        entries = [
            {"account": acc_inventory, "debit": flt(self.subtotal),
             "remarks": f"PI {self.name} — hàng tồn kho"},
        ]
        if flt(self.vat_amount) > 0 and acc_vat:
            entries.append({"account": acc_vat, "debit": flt(self.vat_amount),
                             "remarks": f"PI {self.name} — VAT khấu trừ"})
        entries.append({
            "account": acc_payable, "credit": flt(self.grand_total),
            "party_type": "SC Supplier", "party": self.supplier,
            "remarks": f"PI {self.name} — phải trả NCC",
        })

        SCGLEntry.post_journal(
            entries=entries,
            voucher_type="SC Purchase Invoice", voucher_no=self.name,
            posting_date=self.invoice_date,
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _get_tolerance_pct() -> float:
    return DEFAULT_MATCH_TOLERANCE_PCT


def _get_exec_threshold() -> float:
    try:
        v = frappe.db.get_single_value("SupplyCore Settings", "po_approval_threshold")
        return flt(v) if v else DEFAULT_EXEC_THRESHOLD
    except Exception:
        return DEFAULT_EXEC_THRESHOLD


def _resolve_account(code: str) -> str:
    """Tìm SC GL Account theo account_code, fallback None."""
    return frappe.db.get_value("SC GL Account", code, "name") or \
           frappe.db.get_value("SC GL Account", {"account_code": code}, "name")


# ---------------------------------------------------------------------------
# Helper: tạo PI draft từ 1 SC Purchase Receipt (M3 → M8 wiring)
# ---------------------------------------------------------------------------
@frappe.whitelist()
def make_invoice_from_pr(pr_name: str) -> str:
    """Tạo SC Purchase Invoice draft từ PR đã submit + accepted QC.

    Auto-fetch:
      - Parent: supplier, supplier_name, purchase_order, purchase_receipt
      - Per item: item_name, warehouse, batch_no (từ PR Item)
      - pr_item_ref (=PR Item.name), po_item_ref (=PR Item.po_item_ref)

    Returns: tên PI draft (chưa submit — user review rồi submit để post GL).
    """
    pr = frappe.get_doc("SC Purchase Receipt", pr_name)
    if pr.docstatus != 1:
        frappe.throw(_("PR {0} chưa submit").format(pr_name), title="SC-E-PR")
    if pr.qc_status == "Rejected":
        frappe.throw(_("PR {0} bị QC Rejected — không tạo PI").format(pr_name),
                      title="SC-E007 QC_REJECTED")
    # Check duplicate
    existing = frappe.db.get_value("SC Purchase Invoice",
                                     {"purchase_receipt": pr_name, "docstatus": ["!=", 2]}, "name")
    if existing:
        frappe.throw(_("Phiếu nhập {0} đã có hóa đơn mua <a href=\"/supplycore/doc/SC Purchase Invoice/{1}\">{1}</a> — mở hóa đơn đó, không tạo thêm.").format(pr_name, existing),
                      title="SC-E007 PI_DUPLICATE")

    pi = frappe.new_doc("SC Purchase Invoice")
    pi.supplier = pr.supplier
    pi.supplier_name = frappe.db.get_value("SC Supplier", pr.supplier, "supplier_name")
    pi.purchase_order = pr.purchase_order
    pi.purchase_receipt = pr_name
    # UX-V78-11: lấy số hóa đơn thủ kho đã ghi ở khung Chứng từ nhận hàng (dòng "Hóa đơn…"); không có thì để số tạm
    # "AUTO-…" và chặn trình duyệt / ghi sổ khi còn số tạm
    _inv_no = next((r.doc_no for r in (pr.get("receipt_docs") or [])
                    if r.doc_no and "hóa đơn" in (r.doc_type or "").lower()), None)
    pi.supplier_invoice_no = _inv_no or f"AUTO-{pr_name}"
    pi.invoice_date = today()
    pi.due_date = add_days(today(), 30)
    pi.vat_rate = 10  # default VAT VN
    pi.remarks = _("Tự tạo từ PR {0} (kho nhập: {1})").format(
        pr_name, pr.to_warehouse or "—")
    # UX-V55-02: dòng theo hợp đồng khung có đơn giá đã gồm VAT (thuế suất trên dòng hợp đồng) → tách giá chưa VAT
    vat_of = {}
    for r in pr.items:
        fc = frappe.db.get_value("SC Purchase Order Item", r.po_item_ref, ["sc_framework_contract", "item"], as_dict=True) \
            if r.get("po_item_ref") else None
        if fc and fc.sc_framework_contract:
            v = frappe.db.get_value("FC Item", {"parent": fc.sc_framework_contract, "item_code": r.item}, "vat_pct")
            if v is not None and flt(v) > 0:
                vat_of[r.name] = flt(v)
    if vat_of:
        # UX-V82: giải thích đơn giá khác đơn mua
        pi.remarks += " " + _("Đơn giá hợp đồng khung đã gồm VAT — hóa đơn ghi đơn giá chưa VAT, thuế tính riêng.")
        rates = set(vat_of.values())
        pi.vat_rate = rates.pop() if len(rates) == 1 else max(rates)
        if len(set(vat_of.values())) > 1:
            pi.remarks += " " + _("Các dòng có thuế suất khác nhau — kiểm tra lại VAT theo hóa đơn NCC.")
    # UX-V81-01: biên bản kiểm nhập đã ký → chỉ tính tiền số lượng hội đồng chấp nhận; phần không đạt chờ trả NCC
    accepted, rejected_note = {}, []
    if pr.get("inspection_record") and frappe.db.get_value("SC Receiving Inspection Record", pr.inspection_record, "docstatus") == 1:
        for it in frappe.get_all("SC Inspection Record Item", filters={"parent": pr.inspection_record, "purchase_receipt": pr_name},
                                 fields=["receipt_item", "qty_accepted", "qty_rejected", "batch_no"]):
            if it.receipt_item:
                accepted[it.receipt_item] = accepted.get(it.receipt_item, 0) + flt(it.qty_accepted)
                if flt(it.qty_rejected):
                    rejected_note.append(f"{it.batch_no or it.receipt_item}: {flt(it.qty_rejected):g}")
    if rejected_note:
        pi.remarks += " " + _("Không tính tiền hàng hội đồng không chấp nhận (chờ trả NCC): {0}.").format("; ".join(rejected_note))
    for r in pr.items:
        rate = flt(flt(r.rate) / (1 + vat_of[r.name] / 100), 2) if r.name in vat_of else flt(r.rate)
        qty = accepted[r.name] if r.name in accepted else flt(r.qty)
        if qty <= 0:
            continue
        pi.append("items", {
            "item": r.item,
            "item_name": getattr(r, "item_name", None) or
                          frappe.db.get_value("SC Item", r.item, "item_name"),
            "qty": qty,
            "uom": r.uom,
            "rate": rate,
            "amount": qty * rate,
            "warehouse": r.warehouse or pr.to_warehouse,
            "batch_no": r.batch_no,
            "po_item_ref": r.po_item_ref,
            "pr_item_ref": r.name,
        })
    pi.flags.ignore_permissions = True
    pi.insert()
    return pi.name


def _rejected_value(pr_name):
    """UX-V81-01: giá trị hàng hội đồng kiểm nhập không chấp nhận trên phiếu nhập (theo biên bản đã ký, đơn giá phiếu nhập)."""
    rec = frappe.db.get_value("SC Purchase Receipt", pr_name, "inspection_record")
    if not rec or frappe.db.get_value("SC Receiving Inspection Record", rec, "docstatus") != 1:
        return 0
    return flt(frappe.db.sql("""SELECT COALESCE(SUM(i.qty_rejected * pri.rate), 0)
        FROM `tabSC Inspection Record Item` i JOIN `tabSC Purchase Receipt Item` pri ON pri.name = i.receipt_item
        WHERE i.parent = %s AND i.purchase_receipt = %s""", (rec, pr_name))[0][0])


# ---------------------------------------------------------------------------
# Update outstanding khi Payment Entry sync (gọi từ SC Payment Entry)
# ---------------------------------------------------------------------------
def credit_offsets(name):
    """(số giấy báo nợ đã cấn trừ VÀO hóa đơn `name`, số đã cấn trừ TỪ giấy báo nợ `name`) theo các phiếu chi đã ghi sổ."""
    import json as _j
    inv = dn = 0.0
    for raw in frappe.db.sql("""SELECT sc_credit_offsets FROM `tabSC Payment Entry`
            WHERE docstatus = 1 AND sc_credit_offsets LIKE %s""", (f"%{name}%",), pluck=True):
        for o in _j.loads(raw or "[]"):
            if o.get("inv") == name:
                inv += flt(o.get("amt"))
            if o.get("dn") == name:
                dn += flt(o.get("amt"))
    return inv, dn


def update_outstanding(invoice_name: str):
    """Recalc paid_amount + outstanding_amount + status."""
    paid = flt(frappe.db.sql("""
        SELECT COALESCE(SUM(pr.allocated_amount), 0)
        FROM `tabSC Payment Reference` pr
        JOIN `tabSC Payment Entry` pe ON pe.name = pr.parent
        WHERE pr.purchase_invoice = %s AND pe.docstatus = 1
    """, invoice_name)[0][0])
    pi = frappe.get_doc("SC Purchase Invoice", invoice_name)
    grand = flt(pi.grand_total)
    inv_cred, dn_cred = credit_offsets(invoice_name)  # UX-V57-01: giấy báo nợ đã cấn trừ (phiếu chi đã ghi sổ)
    outstanding = grand - paid - inv_cred
    new_status = pi.status
    if pi.get("is_debit_note"):  # UX-V37-01: giấy báo nợ — khoản giảm công nợ, không có trạng thái thanh toán
        frappe.db.set_value("SC Purchase Invoice", invoice_name, {"paid_amount": paid, "outstanding_amount": -abs(grand) + dn_cred},
                            update_modified=False)
        return
    if outstanding <= 0.01:
        new_status = "Paid"
    elif paid > 0:
        new_status = "Partly Paid"
    elif pi.docstatus == 1:
        # UX-V29-01: hủy hết phiếu chi → hóa đơn về chưa thanh toán (Quá hạn nếu đã qua hạn), không giữ "Đã thanh toán"
        new_status = "Overdue" if pi.due_date and getdate(pi.due_date) < getdate(today()) else "Approved"
    frappe.db.set_value("SC Purchase Invoice", invoice_name, {
        "paid_amount": paid,
        "outstanding_amount": outstanding,
        "status": new_status,
    }, update_modified=False)
