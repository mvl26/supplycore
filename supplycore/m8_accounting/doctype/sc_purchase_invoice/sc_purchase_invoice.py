"""SC Purchase Invoice — hóa đơn NCC + 3-way match (M8, UC-24)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, today, now, add_days, getdate


# Tolerance & threshold (sẽ đọc từ SupplyCore Settings)
DEFAULT_MATCH_TOLERANCE_PCT = 1.0
DEFAULT_PO_OVERAGE_HARD_CAP_PCT = 5.0
DEFAULT_EXEC_THRESHOLD = 50_000_000


def _vm(v):
    """UX-R3-G1-06: tiền kiểu Việt không ",00"."""
    from supplycore.utils.printing import fmt_money
    return fmt_money(v) + " ₫"


def _vp(v):
    """UX-R3-G1-06: phần trăm kiểu Việt — 36,36 (không 36.36)."""
    from supplycore.utils.printing import fmt_money
    return fmt_money(round(flt(v), 2))


_SYS_INV_PREFIX = ("AUTO-", "DN-", "CN-")


def inv_no_parts(no, series=None):
    """UX-R11-G3-R10-G3-10: (ký hiệu, số) chuẩn hóa của số hóa đơn NCC — "C26TRB/0002001" → ("C26TRB", "2001");
    ký hiệu ghi ở ô riêng (sc_invoice_series, vd "1C26TRB") dùng khi số không kèm ký hiệu."""
    import re
    s = re.sub(r"\s+", "", no or "").upper()
    m = re.match(r"^(.*?)[/\-_#:.]*0*(\d+)$", s)
    ser, num = (m.group(1).strip("/-_#:."), m.group(2)) if m else ("", s.lstrip("0"))
    return ser or re.sub(r"\s+", "", series or "").upper(), num


def _series_match(a, b):
    return not a or not b or a == b or a.endswith(b) or b.endswith(a)


def find_duplicate_invoice(supplier, no, series=None, exclude=None):
    """UX-R11-G3-R10-G3-10: hóa đơn (chưa hủy) cùng NCC trùng số — so ký hiệu + số đã chuẩn hóa (bỏ khoảng trắng, số 0 đầu,
    "C26TRB/2001" = ký hiệu C26TRB + số 2001); số hệ thống (AUTO- / DN- / CN-) chỉ so nguyên chuỗi."""
    import re
    no = (no or "").strip()
    if not (supplier and no):
        return None
    key = re.sub(r"\s+", "", no).upper()
    if key.startswith(_SYS_INV_PREFIX):
        r = frappe.db.sql("""SELECT name FROM `tabSC Purchase Invoice` WHERE supplier = %s AND docstatus != 2 AND name != %s
            AND UPPER(REPLACE(REPLACE(supplier_invoice_no, ' ', ''), '\t', '')) = %s LIMIT 1""", (supplier, exclude or "", key))
        return r[0][0] if r else None
    ser, num = inv_no_parts(no, series)
    tail = num[-6:] if num else key
    for r in frappe.db.sql("""SELECT name, supplier_invoice_no, sc_invoice_series FROM `tabSC Purchase Invoice`
            WHERE supplier = %s AND docstatus != 2 AND name != %s AND REPLACE(supplier_invoice_no, ' ', '') LIKE %s""",
                           (supplier, exclude or "", "%" + tail), as_dict=True):
        other = re.sub(r"\s+", "", r.supplier_invoice_no or "").upper()
        if other.startswith(_SYS_INV_PREFIX):
            continue
        oser, onum = inv_no_parts(r.supplier_invoice_no, r.sc_invoice_series)
        if onum == num and _series_match(ser, oser):
            return r.name
    return None


def round_vnd(v):
    """HDND-D-08: làm tròn tiền VND tới đồng kiểu nửa lên (178.572,5 → 178.573), không làm tròn kiểu banker của round()."""
    from decimal import Decimal, ROUND_HALF_UP
    return int(Decimal(str(round(flt(v), 6))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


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
        self._flag_vat_unset()  # HDND-D-05
        self._set_payment_hold()
        self._determine_approval_level()
        self._validate_duplicate_invoice()
        self._validate_qty_vs_received()
        if self.docstatus == 0:
            self.status = "Draft"

    def _check_receipt_qc(self):
        """UX-RT-G1-03 (M23-03/10): hóa đơn lập tay / nháp cũ cũng không ghi sổ khi phiếu nhập chưa kiểm định xong
        hoặc KCS không đạt mà chưa có biên bản kiểm nhập đã ký."""
        if self.get("is_debit_note") or self.get("is_credit_note"):
            return
        prs = {self.purchase_receipt} if self.get("purchase_receipt") else set()
        for r in self.items:
            if r.get("pr_item_ref"):
                prs.add(frappe.db.get_value("SC Purchase Receipt Item", r.pr_item_ref, "parent"))
        for pr in filter(None, prs):
            v = frappe.db.get_value("SC Purchase Receipt", pr, ["qc_required", "qc_status", "inspection_record"], as_dict=True)
            if not v:
                continue
            if v.qc_required and v.qc_status in (None, "", "Pending"):
                frappe.throw(_("Phiếu nhập {0} chưa có kết luận KCS — chưa ghi sổ được hóa đơn.").format(pr), title=_("Chưa kiểm định"))
            if v.qc_status == "Fail" and not (v.inspection_record and frappe.db.get_value(
                    "SC Receiving Inspection Record", v.inspection_record, "docstatus") == 1):
                frappe.throw(_("Phiếu nhập {0}: KCS Không đạt, chưa có biên bản kiểm nhập đã ký — không ghi sổ hóa đơn.").format(pr),
                             title=_("KCS không đạt"))

    def _validate_qty_vs_received(self, for_update=False):
        """UX-D7-01: tổng SL trên các hóa đơn (chưa hủy) của một dòng phiếu nhập không vượt SL đã nhận —
        kể cả phiếu nhập không có đơn mua (đối chiếu ba chiều "Not Applicable")."""
        if self.get("is_debit_note") or self.get("is_credit_note"):
            return
        for r in self.items:
            ref = r.get("pr_item_ref")
            if not ref:
                continue
            received = flt(frappe.db.get_value("SC Purchase Receipt Item", ref, "qty"))
            accepted = accepted_qty(ref)  # HDND-D-04: so với SL hội đồng kiểm nhập chấp nhận (biên bản đã ký)
            other = flt(frappe.db.sql("""SELECT COALESCE(SUM(i.qty), 0) FROM `tabSC PI Item` i
                JOIN `tabSC Purchase Invoice` p ON p.name = i.parent
                WHERE i.pr_item_ref = %s AND p.docstatus < 2 AND p.name != %s
                  AND IFNULL(p.is_debit_note, 0) = 0 AND IFNULL(p.is_credit_note, 0) = 0""" + (" FOR UPDATE" if for_update else ""),
                (ref, self.name or ""))[0][0])
            if accepted is not None and accepted < received - 1e-9:
                if flt(r.qty) + other > accepted + 1e-6:
                    frappe.throw(_("Dòng {0} – {1}: lập hóa đơn {2} + đã có trên hóa đơn khác {3} vượt số hội đồng kiểm nhập "
                                   "chấp nhận {4} (đã nhận {5}, không chấp nhận {6} — hàng chờ trả NCC, không lập hóa đơn).").format(
                        r.idx, r.item, _q(r.qty), _q(other), _q(accepted), _q(received), _q(received - accepted)),
                        title=_("Vượt số đã chấp nhận"))
            elif received and flt(r.qty) + other > received + 1e-6:
                frappe.throw(_("Dòng {0} – {1}: lập hóa đơn {2} + đã có trên hóa đơn khác {3} vượt số đã nhận {4}.").format(
                    r.idx, r.item, f"{flt(r.qty):g}", f"{other:g}", f"{received:g}"), title=_("Vượt số đã nhận"))

    def before_submit(self):
        self._check_receipt_qc()  # UX-RT-G1-03
        self._check_vat_set()  # HDND-D-05
        # UX-D12-01: ghi sổ đồng thời hai hóa đơn cho cùng phiếu nhập → khóa phiếu nhập rồi kiểm lại (locking read, RT-G4-01)
        self._check_other_invoice_for_pr(lock=True)
        self._check_invoice_date_age()  # UX-D8-04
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

    def _check_other_invoice_for_pr(self, lock=False):
        """UX-D12-01 / D7-01 / UX-RT-G3-09: phiếu nhập đã có hóa đơn (khác) ghi sổ → không trình / ghi sổ thêm hóa đơn.
        lock: khóa phiếu nhập và đọc bằng locking read (UX-RT-G4-01 — REPEATABLE-READ)."""
        prs = {self.purchase_receipt} if self.get("purchase_receipt") else set()
        for r in self.items:
            if r.get("pr_item_ref"):
                prs.add(frappe.db.get_value("SC Purchase Receipt Item", r.pr_item_ref, "parent"))
        if self.get("is_debit_note") or self.get("is_credit_note"):
            return
        line_refs = all(r.get("pr_item_ref") for r in self.items) and self.items
        for pr in sorted(filter(None, prs)):
            if line_refs:
                # UX-R2-G4-03: hóa đơn theo dòng phiếu nhập — được lập cho phần chưa lập hóa đơn; chỉ chặn khi trùng dòng
                if lock:
                    frappe.db.sql("SELECT name FROM `tabSC Purchase Receipt` WHERE name = %s FOR UPDATE", pr)
                self._validate_qty_vs_received(for_update=lock)
                continue
            if lock:
                frappe.db.sql("SELECT name FROM `tabSC Purchase Receipt` WHERE name = %s FOR UPDATE", pr)
            other = frappe.db.sql("""SELECT DISTINCT pi.name FROM `tabSC Purchase Invoice` pi
                LEFT JOIN `tabSC PI Item` it ON it.parent = pi.name
                LEFT JOIN `tabSC Purchase Receipt Item` pri ON pri.name = it.pr_item_ref
                WHERE pi.docstatus = 1 AND pi.name != %s AND COALESCE(pi.is_debit_note, 0) = 0
                  AND COALESCE(pi.is_credit_note, 0) = 0 AND (pi.purchase_receipt = %s OR pri.parent = %s)
                LIMIT 1""" + (" FOR UPDATE" if lock else ""), (self.name or "", pr, pr))
            if other:
                frappe.throw(_("Phiếu nhập {0} đã có hóa đơn {1} ghi sổ — không trình / ghi sổ thêm hóa đơn này "
                               "(hóa đơn bổ sung: lập theo phần chưa lập hóa đơn của phiếu nhập).").format(pr, other[0][0]),
                             title=_("Trùng hóa đơn"))

    def _check_invoice_date_age(self):
        """UX-D8-04: hóa đơn quá cũ (trên 1 năm so với hôm nay) hoặc rơi vào kỳ kế toán đã khóa → chặn trình / ghi sổ."""
        from frappe.utils import getdate, add_days, today as _today
        if not self.invoice_date:
            return
        if getdate(self.invoice_date) < getdate(add_days(_today(), -366)):
            frappe.throw(_("Ngày hóa đơn {0} cách hôm nay hơn một năm — kiểm tra lại ngày (gõ nhầm năm?). Hóa đơn cũ cần "
                           "Kế toán trưởng xử lý theo quy định.").format(frappe.format(self.invoice_date, {"fieldtype": "Date"})),
                         title=_("Ngày hóa đơn quá cũ"))
        from supplycore.utils.period_lock import check as _period_check
        _period_check(self.invoice_date)  # kỳ đã khóa — báo ngay khi trình duyệt

    def before_approval_start(self):
        self._check_receipt_qc()  # UX-RT-G1-03: chặn ngay khi trình, không chỉ ở bậc cuối
        self._check_vat_set()  # HDND-D-05
        self._check_other_invoice_for_pr()  # UX-RT-G3-09
        self._check_invoice_date_age()  # UX-D8-04
        # UX-R6-R6-G3-05: F33-BR02 (phiếu nhập) / lý do hóa đơn dịch vụ kiểm ngay khi trình, không đợi bậc cuối ghi sổ
        from supplycore.utils.einvoice import pi_receipt_check
        pi_receipt_check(self, at_submit=False)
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

    def _fc_vat(self, r):
        """Thuế suất dòng hợp đồng của dòng hóa đơn (None = dòng không theo hợp đồng); nhớ theo po_item_ref."""
        if not r.get("po_item_ref"):
            return None
        cache = self.flags.setdefault("sc_fc_vat_cache", {})
        key = (r.po_item_ref, r.item, str(self.get("invoice_date") or ""))
        if key not in cache:
            from supplycore.utils.contract_rows import po_line_vat
            cache[key] = po_line_vat(r.po_item_ref, r.item, self.get("invoice_date"))  # HT-24: thuế suất tại ngày hóa đơn
        return cache[key]

    def _row_vat(self, r):
        """Thuế suất áp cho dòng: dòng (hóa đơn tính theo dòng) hoặc đầu phiếu."""
        if r.get("vat_category") in ("KCT", "KKKNT") or (not self.get("sc_vat_by_line") and self.get("vat_category") in ("KCT", "KKKNT")):
            return 0.0
        return flt(r.get("vat_rate")) if self.get("sc_vat_by_line") else flt(self.vat_rate)

    def _row_k(self, r):
        """HDND-D-07: hệ số quy đơn giá hóa đơn (trước thuế) về cùng cơ sở giá đơn mua — dòng theo hợp đồng: giá đơn mua
        đã gồm VAT → nhân (1 + thuế suất CỦA DÒNG); dòng không theo hợp đồng: 1."""
        return (1 + self._row_vat(r) / 100) if self._fc_vat(r) is not None else 1

    def _vat_unset_rows(self):
        """HDND-D-05: dòng theo hợp đồng mà dòng hợp đồng chưa có thuế suất (0) và kế toán chưa chọn thuế suất
        (thuế suất dòng 0, không phải KCT / KKKNT) → VAT chưa xác định."""
        if self.get("is_debit_note") or self.get("is_credit_note"):
            return []
        if self.get("sc_vat_zero_confirmed"):
            return []  # UX-R10-G1-02: kế toán xác nhận hóa đơn NCC thuế suất 0% — 0% là thuế suất đã chọn
        out = []
        for r in self.items:
            fv = self._fc_vat(r)
            if fv is None or flt(fv) > 0:
                continue
            cat = r.get("vat_category") if self.get("sc_vat_by_line") else self.get("vat_category")
            if cat in ("KCT", "KKKNT"):
                continue
            if self._row_vat(r) <= 0:
                out.append(r)
        return out

    def _vat_unset_msg(self, rows):
        # UX-R10-G1-02: 0% phải xác nhận (ô 0% là giá trị mặc định khi tạo từ phiếu nhập); nói rõ chọn ở đâu
        return _("Dòng hợp đồng chưa có thuế suất — kiểm tra VAT: {0}. Chọn thuế suất theo hóa đơn NCC (5, 8, 10% hoặc "
                 "KCT / KKKNT) ở ô \"Thuế suất GTGT\" đầu phiếu rồi lưu lại; hệ thống tự tách đơn giá chưa VAT từ giá hợp đồng. "
                 "Hóa đơn NCC ghi thuế suất 0% → để 0% và tích \"Xác nhận thuế suất 0% theo hóa đơn NCC\".").format(
            ", ".join(_("dòng {0} ({1})").format(r.idx, r.get("item_name") or r.item) for r in rows))

    def _flag_vat_unset(self):
        """HDND-D-05: VAT chưa xác định → không báo Khớp ba chiều; nhắc kế toán chọn thuế suất."""
        rows = self._vat_unset_rows()
        if not rows:
            return
        if self.three_way_match_status == "Match":
            self.three_way_match_status = "Mismatch"
        if self.docstatus == 0:
            frappe.msgprint(self._vat_unset_msg(rows), title=_("Chưa xác định thuế suất"), indicator="orange")

    def _check_vat_set(self):
        rows = self._vat_unset_rows()
        if rows:
            frappe.throw(self._vat_unset_msg(rows), title=_("Chưa xác định thuế suất"))

    def _prices_include_vat(self):
        """Dòng hóa đơn theo hợp đồng khung → giá PO / phiếu nhập đã gồm VAT (giá trúng thầu gồm thuế)."""
        # F39 / NT-11: thuế suất theo dòng hợp đồng mà dòng đơn mua trỏ tới (mã cỡ không có dòng riêng)
        # HDND-D-05: dòng hợp đồng để trống thuế suất cũng là giá gồm VAT (VAT chưa xác định — xem _vat_unset_rows)
        return any(self._fc_vat(r) is not None for r in self.items)

    def _line_price_mismatch(self, tolerance):
        """UX-RT-G4-07 / D10-06: dòng hóa đơn có đơn giá lệch đơn giá đơn mua quá dung sai (so theo dòng, không chỉ tổng)."""
        if not self.purchase_order or self.get("is_debit_note") or self.get("is_credit_note"):
            return []
        po_by_ref, po_by_item = {}, {}
        # HDND-A-05: so đơn giá theo ĐVT gốc (đơn giá dòng ÷ hệ số quy đổi) — đơn theo Cái, hóa đơn theo Hộp vẫn khớp
        _b = lambda r: flt(r.rate) / (flt(r.get("conversion_factor")) or 1)
        for r in frappe.get_all("SC Purchase Order Item", filters={"parent": self.purchase_order},
                                fields=["name", "item", "rate", "conversion_factor"]):
            po_by_ref[r.name] = _b(r)
            po_by_item.setdefault(r.item, _b(r))
        # UX-R5-G4 (R4-G4-04): dòng tham chiếu đơn mua khác (hóa đơn nhiều đơn mua) → so đúng dòng đơn mua của nó
        extra = [r.po_item_ref for r in self.items if r.get("po_item_ref") and r.po_item_ref not in po_by_ref]
        if extra:
            for r in frappe.get_all("SC Purchase Order Item", filters={"name": ["in", extra]}, fields=["name", "rate", "conversion_factor"]):
                po_by_ref[r.name] = _b(r)
        bad = []
        for r in self.items:
            base = po_by_ref.get(r.get("po_item_ref")) if r.get("po_item_ref") else None
            if base is None:
                base = po_by_item.get(r.item)
            if not base:
                continue
            got = flt(r.rate) * self._row_k(r)  # HDND-D-07: thuế suất của từng dòng, không lấy đầu phiếu
            got /= _uom_factor(r.item, r.get("uom"))  # HDND-A-05
            if abs(got - base) > 1 and abs(got - base) / base * 100 > tolerance:
                bad.append(r.idx)
        return bad

    def _ref_pos(self):
        """Các đơn mua mà dòng hóa đơn tham chiếu (po_item_ref) — kèm đơn mua đầu phiếu."""
        refs = [r.po_item_ref for r in self.items if r.get("po_item_ref")]
        pos = set(frappe.get_all("SC Purchase Order Item", filters={"name": ["in", refs]}, pluck="parent", distinct=True)) if refs else set()
        if self.purchase_order:
            pos.add(self.purchase_order)
        return pos

    def _three_way_match_multi(self, ref_pos, pi_total):
        """UX-R5-G4 (R4-G4-04): mỗi dòng so với đơn giá dòng đơn mua (po_item_ref) và giá trị phần phiếu nhập (pr_item_ref);
        không áp trần "vượt đơn mua" của một đơn — từng dòng đã gắn đúng dòng đơn mua và dòng phiếu nhập của nó."""
        po_rate = {r.name: flt(r.rate) for r in frappe.get_all("SC Purchase Order Item", filters={"parent": ["in", list(ref_pos)]},
                                                              fields=["name", "rate"])}
        po_base = sum(po_rate.get(r.po_item_ref, flt(r.rate)) * flt(r.qty) for r in self.items)
        _part = self._pr_part_value()
        pr_base = _part if _part is not None else po_base
        tolerance = _get_tolerance_pct()
        po_var_pct = abs(pi_total - po_base) / po_base * 100 if po_base else 0
        pr_var_pct = abs(pi_total - pr_base) / pr_base * 100 if pr_base else 0
        self.match_variance_amount = round(max(abs(pi_total - po_base), abs(pi_total - pr_base)), 2)
        line_bad = self._line_price_mismatch(tolerance)
        self.three_way_match_status = ("Match" if po_var_pct <= tolerance and pr_var_pct <= tolerance and not line_bad
                                       else "Mismatch")

    def _line_po_map(self):
        """UX-R9-G3-01: đơn mua của từng dòng — po_item_ref → đơn mua; không có thì phiếu nhập của dòng (pr_item_ref);
        không có nữa thì đơn mua đầu phiếu."""
        po_refs = [r.po_item_ref for r in self.items if r.get("po_item_ref")]
        pr_refs = [r.pr_item_ref for r in self.items if r.get("pr_item_ref")]
        po_par = dict(frappe.get_all("SC Purchase Order Item", filters={"name": ["in", po_refs]}, fields=["name", "parent"],
                                     as_list=True)) if po_refs else {}
        pr_po = dict(frappe.db.sql("""SELECT pri.name, pr.purchase_order FROM `tabSC Purchase Receipt Item` pri
            JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent WHERE pri.name IN %s""", (tuple(pr_refs),))) if pr_refs else {}
        return {r.idx: po_par.get(r.get("po_item_ref")) or pr_po.get(r.get("pr_item_ref")) or self.purchase_order
                for r in self.items}

    def _po_overage_multi(self, pi_total):
        """UX-R9-G3-01: hóa đơn nhiều đơn mua — mỗi đơn mua: phần dòng của đơn đó trên hóa đơn này + đã lập hóa đơn khác
        (theo dòng) không vượt tổng đơn mua quá trần."""
        if self.get("is_debit_note") or self.get("is_credit_note") or not flt(self.subtotal):
            return
        # UX-R10-G3-01: hệ số theo TỪNG dòng (_row_k) — dòng theo hợp đồng quy về giá gồm VAT của dòng đó, dòng đơn khẩn
        # giữ giá trước thuế; không dùng một hệ số chung pi_total / subtotal cho mọi đơn mua
        part = {}
        line_po = self._line_po_map()
        for r in self.items:
            po = line_po.get(r.idx)
            if po:
                part[po] = part.get(po, 0) + flt(r.amount) * self._row_k(r)
        for po, this in sorted(part.items()):
            this = round_vnd(this)  # UX-R10-G3-01: tiền VND tới đồng (không ",36")
            po_total = flt(frappe.db.get_value("SC Purchase Order", po, "grand_total"))
            billed = po_billed_subtotal(po, exclude=self.name)
            if po_total and this + billed > po_total * (1 + DEFAULT_PO_OVERAGE_HARD_CAP_PCT / 100):
                self._throw_po_overage(po, po_total, billed, this)

    def _throw_po_overage(self, po, po_total, billed_other, this):
        """UX-D12-05: nêu đủ ba con số — tổng đơn mua, đã lập hóa đơn khác, hóa đơn này.
        UX-R9-G3-06: tiền kiểu Việt không ",00" (_vm)."""
        cap = po_total * (1 + DEFAULT_PO_OVERAGE_HARD_CAP_PCT / 100)
        frappe.throw(
            _("Đơn mua {0}: tổng {1}; đã lập hóa đơn khác {2}; hóa đơn này {3} → cộng {4}, vượt đơn mua quá {5}% "
              "(còn được lập tối đa {6}). {7}")
            .format(po, _vm(po_total), _vm(billed_other), _vm(this), _vm(this + billed_other),
                    _vp(DEFAULT_PO_OVERAGE_HARD_CAP_PCT), _vm(round(max(cap - billed_other, 0))), self._line_diffs()),
            title=_("Hóa đơn vượt đơn mua"))

    def _pr_part_value(self):
        """UX-R2-G4-02: giá trị phiếu nhập tương ứng SL của hóa đơn (theo dòng pr_item_ref); None nếu hóa đơn lập
        đủ phiếu nhập hoặc thiếu tham chiếu dòng."""
        refs = [r for r in self.items if r.get("pr_item_ref")]
        if not refs or len(refs) != len(self.items):
            return None
        pri = {x.name: x for x in frappe.get_all("SC Purchase Receipt Item", filters={"name": ["in", [r.pr_item_ref for r in refs]]},
                                              fields=["name", "qty", "amount"])}
        all_lines = frappe.db.count("SC Purchase Receipt Item", {"parent": self.purchase_receipt})
        full = len(pri) == all_lines and all(abs(flt(r.qty) - flt(pri[r.pr_item_ref].qty)) < 1e-9 for r in refs if r.pr_item_ref in pri)
        if full:
            return None
        return sum(flt(pri[r.pr_item_ref].amount) / flt(pri[r.pr_item_ref].qty) * flt(r.qty)
                   for r in refs if r.pr_item_ref in pri and flt(pri[r.pr_item_ref].qty))

    def _line_diffs(self):
        """UX-V27-05: chỉ ra dòng lệch giá với đơn mua.
        UX-R10-G3-01: hóa đơn nhiều đơn mua / phiếu nhập — mỗi dòng so với dòng đơn mua (po_item_ref) và dòng phiếu nhập
        (pr_item_ref) của CHÍNH dòng đó; chỉ dòng không có tham chiếu mới so theo đơn mua / phiếu nhập đầu phiếu."""
        po_by_item = {}
        if self.purchase_order:
            po_by_item = {r.item: flt(r.rate) for r in frappe.get_all(
                "SC Purchase Order Item", filters={"parent": self.purchase_order}, fields=["item", "rate"])}
        refs = list({r.po_item_ref for r in self.items if r.get("po_item_ref")})
        po_by_ref = {r.name: flt(r.rate) for r in frappe.get_all(
            "SC Purchase Order Item", filters={"name": ["in", refs]}, fields=["name", "rate"])} if refs else {}
        diffs = []
        for r in self.items:
            base = po_by_ref.get(r.po_item_ref) if r.get("po_item_ref") else po_by_item.get(r.item)
            # HDND-D-07: quy đơn giá theo thuế suất từng dòng (UX-V55-02)
            if base is not None and abs(flt(r.rate) * self._row_k(r) - base) > 1:
                diffs.append(_("dòng {0} ({1}): {2} so với đơn {3}").format(
                    r.idx, r.get("item_name") or r.item, _vm(r.rate), _vm(base)))  # UX-R9-G3-06
        out = (_("Dòng lệch giá: ") + "; ".join(diffs) + ".") if diffs else ""
        # UX-V49-02: số lượng hóa đơn vượt số đã nhận trên phiếu nhập
        over = []
        pr_refs = list({r.pr_item_ref for r in self.items if r.get("pr_item_ref")})
        if pr_refs:
            got = {x.name: x for x in frappe.get_all("SC Purchase Receipt Item", filters={"name": ["in", pr_refs]},
                                                     fields=["name", "item", "qty", "parent"])}
            billed = {}
            for r in self.items:
                if r.get("pr_item_ref"):
                    billed[r.pr_item_ref] = billed.get(r.pr_item_ref, 0) + flt(r.qty)
            for ref, q in billed.items():
                g = got.get(ref)
                n = flt(g.qty) if g else 0
                if q > n + 1e-9:
                    over.append(_("{0}: hóa đơn {1}, phiếu nhập {2} {3} (vượt {4})").format(
                        g.item if g else ref, _q(q), g.parent if g else "", _q(n), _q(q - n)))
        loose = [r for r in self.items if not r.get("pr_item_ref")]
        if self.get("purchase_receipt") and loose:
            got = {}
            for r in frappe.get_all("SC Purchase Receipt Item", filters={"parent": self.purchase_receipt}, fields=["item", "qty"]):
                got[r.item] = got.get(r.item, 0) + flt(r.qty)
            billed = {}
            for r in loose:
                billed[r.item] = billed.get(r.item, 0) + flt(r.qty)
            over += [_("{0}: hóa đơn {1}, phiếu nhập {2} (vượt {3})").format(i, _q(q), _q(got.get(i, 0)), _q(q - got.get(i, 0)))
                     for i, q in billed.items() if q > got.get(i, 0) + 1e-9]
        if over:
            out = (out + " " if out else "") + _("Vượt số đã nhận: ") + "; ".join(over) + "."
        return out

    def _validate_duplicate_invoice(self):
        """UC-24 ngoại lệ: unique (supplier, supplier_invoice_no)."""
        import re
        # UX-D8-05 / D10-04: bỏ khoảng trắng thừa; so trùng không phân biệt khoảng trắng và số 0 đầu
        self.supplier_invoice_no = (self.supplier_invoice_no or "").strip() or None
        if not (self.supplier and self.supplier_invoice_no):
            return
        # UX-R11-G3-R10-G3-10: so cả ký hiệu + số đã chuẩn hóa ("C26TRB/3001" trùng hóa đơn số 3001 ký hiệu 1C26TRB)
        existing = find_duplicate_invoice(self.supplier, self.supplier_invoice_no, self.get("sc_invoice_series"),
                                          exclude=self.name)
        if existing:
            # UX-R13-G3-05: mã lỗi đặt cuối câu "(Mã: …)" theo quy ước
            frappe.throw(_(
                "Số hóa đơn NCC \"{0}\" của nhà cung cấp {1} đã có trong hóa đơn mua {2} — kiểm tra lại, không nhập trùng."
                " (Mã: SC-E-PI-DUPLICATE)"
            ).format(self.supplier_invoice_no, self.supplier, existing), title=_("Trùng số hóa đơn"))

    def _set_payment_hold(self):
        """UC-24 6a: auto payment_hold khi Mismatch."""
        if self.three_way_match_status == "Mismatch":
            self.payment_hold = 1
        elif self.get("sc_match_status") == "Ghi nhận có duyệt KTT":
            # UX-D10-06 / UX-RT-G4-07: HĐĐT lệch được ghi nhận → giữ thanh toán (cả lúc ghi sổ) tới khi Kế toán trưởng
            # duyệt; on_submit chỉ gỡ khi trong lượt duyệt có KTT
            self.payment_hold = 1
        elif self.three_way_match_status not in ("Force Approved",):
            self.payment_hold = 0

    def _ktt_approved(self):
        """UX-RT-G4-07: Kế toán trưởng / Giám đốc (hoặc quản trị) đã duyệt hóa đơn này — người ghi sổ, hoặc một dòng "Duyệt" trong
        lịch sử duyệt là người có vai Kế toán trưởng."""
        # Quyết định của anh 22/12/2026: Giám đốc duyệt là đủ để mở thanh toán (không cần thêm bước KTT gỡ giữ)
        ktt = {"SupplyCore Chief Accountant", "SupplyCore Executive", "System Manager"}
        if ktt & set(frappe.get_roles()) and frappe.session.user != "Administrator":
            return True
        # UX-R3-G4-01: duyệt thay theo ủy quyền (on_behalf_of) có hiệu lực như người ủy quyền (GĐ / KTT) tự duyệt
        logs = [r for r in (self.get("approval_log") or []) if r.get("action") == "Duyệt"]
        if not logs:
            logs = frappe.get_all("SC Approval Log", filters={"parenttype": self.doctype, "parent": self.name, "action": "Duyệt"},
                                  fields=["user", "on_behalf_of"])
        users = {u for r in logs for u in (r.get("user"), r.get("on_behalf_of")) if u}
        return any(ktt & set(frappe.get_roles(u)) for u in users if u)

    def _notify_ktt_hold(self):
        """UX-R3-G4-09: báo Kế toán trưởng có hóa đơn ghi sổ còn giữ thanh toán chờ gỡ."""
        from supplycore.utils.payment_request import hold_reason
        users = [u for u in frappe.get_all("Has Role", filters={"role": "SupplyCore Chief Accountant", "parenttype": "User"},
                                           pluck="parent", distinct=True)
                 if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")]
        reason = hold_reason(self)
        for u in users[:10]:
            try:
                frappe.get_doc({"doctype": "Notification Log", "for_user": u, "type": "Alert", "document_type": self.doctype,
                                "document_name": self.name, "subject": _("Hóa đơn {0} ({1}) {2}").format(
                                    self.name, self.get("supplier_name") or self.supplier, reason)}).insert(ignore_permissions=True)
            except Exception:
                frappe.log_error(title="SupplyCore: báo KTT giữ thanh toán")

    def on_submit(self):
        self._post_gl_entries()
        ktt_ok = self._ktt_approved()
        # UX-D4-06: hóa đơn lệch đã đi đủ các bậc duyệt (có giải trình) → coi là chấp nhận chênh lệch, gỡ giữ thanh toán
        # UX-RT-G4-07: chỉ gỡ khi Kế toán trưởng đã duyệt; chưa có thì giữ thanh toán, KTT gỡ bằng "Gỡ giữ thanh toán"
        if self.three_way_match_status == "Mismatch" and self.get("approval_status") == "Đã duyệt" and ktt_ok:
            self.db_set({"three_way_match_status": "Force Approved", "payment_hold": 0})
            self.add_comment("Info", _("Chênh lệch đối chiếu ba chiều đã được duyệt — gỡ giữ thanh toán"))
        elif self.get("sc_match_status") == "Ghi nhận có duyệt KTT" and ktt_ok:
            self.db_set("payment_hold", 0)
            self.add_comment("Info", _("Kế toán trưởng / Giám đốc đã duyệt hóa đơn ghi nhận chênh lệch — gỡ giữ thanh toán"))
        elif self.payment_hold:
            self._notify_ktt_hold()  # UX-R3-G4-09
            self.add_comment("Info", _("Hóa đơn lệch / ghi nhận chênh lệch: đã ghi sổ nhưng còn giữ thanh toán — "
                                       "chờ Kế toán trưởng kiểm tra rồi bấm \"Gỡ giữ thanh toán\" trên hóa đơn."))
        if self.get("is_credit_note") and self.get("return_against_pr"):  # UX-RT-G3 D8-02
            frappe.db.set_value("SC Purchase Receipt", self.return_against_pr, "return_status", "Refunded", update_modified=False)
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
        # HDND-D-12: còn phiếu chi đã ghi sổ trả cho hóa đơn → báo tiếng Việt (thay LinkExistsError tiếng Anh)
        pes = frappe.db.sql("""SELECT DISTINCT pe.name FROM `tabSC Payment Entry` pe JOIN `tabSC Payment Reference` r
            ON r.parent = pe.name AND r.parenttype = 'SC Payment Entry'
            WHERE pe.docstatus = 1 AND r.purchase_invoice = %s ORDER BY pe.name""", self.name, pluck=True)
        if pes:
            frappe.throw(_("Hóa đơn {0} đã có phiếu chi {1} ghi sổ — hủy phiếu chi trước (Trưởng phòng / người có quyền hủy), "
                           "rồi mới hủy hóa đơn.").format(self.name, ", ".join(pes)), title=_("Không hủy được"))
        # UX-R4-G3-02: giấy báo có đã ghi nhận NCC hoàn tiền → không hủy (bút toán thu tiền treo)
        refunded =supplier_refunded(self.name) if self.get("is_credit_note") else 0
        if refunded > 0.5:
            from supplycore.utils.payment_request import _vnd
            frappe.throw(_("Giấy báo có đã ghi nhận NCC hoàn tiền {0} — không hủy được. Liên hệ Kế toán trưởng để điều chỉnh.").format(
                _vnd(refunded)), title=_("Không hủy được"))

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
        # UX-D11-05: đơn giá, số lượng không âm (giấy báo nợ / có ghi dấu ở số còn lại, không ở đơn giá)
        LIMIT = 1e12  # UX-D11-04: Currency decimal(21,9) — chặn trước khi MariaDB báo DataError 1264
        for r in self.items:
            if flt(r.rate) < 0 or flt(r.qty) < 0:
                frappe.throw(_("Dòng {0}: đơn giá và số lượng không được âm").format(r.idx), title=_("Số liệu không hợp lệ"))
            if abs(flt(r.rate)) >= LIMIT or abs(flt(r.qty)) >= LIMIT or abs(flt(r.qty) * flt(r.rate)) >= LIMIT:
                frappe.throw(_("Dòng {0}: số lượng / đơn giá / thành tiền quá lớn (tối đa dưới 1.000 tỷ ₫) — kiểm tra lại số nhập.").format(r.idx),
                             title=_("Số liệu không hợp lệ"))
        # UX-V31-Q9: có phiếu nhập thì không còn là hóa đơn dịch vụ không qua kho
        if self.get("purchase_receipt") and self.get("service_invoice"):
            self.service_invoice = 0
        # UX-R6-R6-G3-04/05: cờ dịch vụ chỉ khi mọi dòng không quản lý kho; lý do bắt buộc ngay khi lưu
        from supplycore.utils.einvoice import validate_service_invoice
        validate_service_invoice(self)
        self._adopt_line_vat()  # UX-R10-G1-02
        # UX-V31-C1: KCT / KKKNT — không chịu thuế / không kê khai nộp thuế → thuế suất 0
        if self.get("vat_category") in ("KCT", "KKKNT"):
            self.vat_rate = 0
        # UX-D8-03: thuế suất GTGT hợp lệ 0/5/8/10% (hoặc KCT / KKKNT); hóa đơn điện tử nhiều thuế suất có thể là số bình quân trong 0–10%
        before = None if self.is_new() else self.get_doc_before_save()
        if self.get("sc_vat_by_line"):  # UX-R9-G3-02: hóa đơn nhiều thuế suất — kiểm thuế suất từng dòng (_line_vat_totals)
            pass
        elif self.is_new() or (before and flt(before.vat_rate) != flt(self.vat_rate)):
            v = flt(self.vat_rate)
            if v < 0 or v > 10 or (not self.get("sc_einvoice") and v not in (0, 5, 8, 10)):
                frappe.throw(_("Thuế suất GTGT {0}% không hợp lệ — chọn 0, 5, 8, 10% hoặc loại KCT / KKKNT.").format(f"{v:g}"),
                             title=_("Thuế suất không hợp lệ"))
        self._split_vat_for_unset_rows()  # HDND-D-05
        # UX-V56-01: tiền VND làm tròn tới đồng (đơn giá giữ 2 số lẻ); HDND-D-08: làm tròn nửa lên
        subtotal = 0
        for r in self.items:
            r.rate = flt(r.rate, 2)
            r.amount = round_vnd(flt(r.qty) * flt(r.rate))
            subtotal += flt(r.amount)
        self.subtotal = subtotal
        if self.get("sc_vat_by_line"):
            _line_vat_totals(self)  # UX-R9-G3-02: VAT = tổng VAT từng dòng theo thuế suất của dòng
        else:
            self.vat_amount = round_vnd(flt(subtotal) * flt(self.vat_rate or 0) / 100)  # HDND-D-08
        self.grand_total = self.subtotal + self.vat_amount
        # outstanding = grand_total - paid_amount
        self.outstanding_amount = flt(self.grand_total) - flt(self.paid_amount or 0)
        if self.get("is_debit_note") or self.get("is_credit_note"):
            # UX-V36-05: giấy báo nợ (trả hàng NCC) làm GIẢM công nợ phải trả — số còn lại ghi âm
            # UX-R2-G3-01: giấy báo có cũng vậy — không vào lịch thanh toán / đề nghị trả NCC
            self.outstanding_amount = -abs(flt(self.grand_total))

    def _adopt_line_vat(self):
        """UX-R10-G1-02: phiếu không tính VAT theo dòng nhưng dòng hợp đồng chưa có thuế suất được nhập thuế suất / loại
        thuế ở DÒNG → tính là đã chọn: chuyển phiếu sang "Thuế suất theo từng dòng" (các dòng khác giữ thuế suất đầu phiếu
        như trước) thay vì bỏ qua thuế suất dòng mà không báo."""
        if self.get("sc_vat_by_line") or self.docstatus != 0 or self.get("is_debit_note") or self.get("is_credit_note"):
            return
        picked = []
        for r in self.items:
            fv = self._fc_vat(r)
            if fv is None or flt(fv) > 0:
                continue
            if flt(r.get("vat_rate")) > 0 or r.get("vat_category") in ("KCT", "KKKNT"):
                picked.append(r)
        if not picked:
            return
        cat = self.get("vat_category") if self.get("vat_category") in ("KCT", "KKKNT") else None
        head = 0 if cat else flt(self.vat_rate)
        for r in self.items:
            if r not in picked:
                r.vat_rate, r.vat_category = head, cat
        self.sc_vat_by_line = 1
        frappe.msgprint(_("Đã dùng thuế suất nhập ở dòng ({0}) — hóa đơn chuyển sang tính VAT theo từng dòng.").format(
            ", ".join(_("dòng {0}: {1}").format(r.idx, r.vat_category or f"{flt(r.vat_rate):g}%") for r in picked)),
            indicator="blue", alert=True)

    def _split_vat_for_unset_rows(self):
        """HDND-D-05: dòng hợp đồng để trống thuế suất — hóa đơn lập từ phiếu nhập mang đơn giá hợp đồng (gồm VAT) và VAT 0
        (chưa xác định). Khi kế toán chọn thuế suất > 0 cho dòng (hoặc đầu phiếu) mà đơn giá còn bằng giá đơn mua → tách
        đơn giá chưa VAT = giá đơn mua / (1 + thuế suất)."""
        if self.get("is_debit_note") or self.get("is_credit_note") or self.docstatus != 0:
            return
        refs = [r.po_item_ref for r in self.items if r.get("po_item_ref")]
        if not refs:
            return
        po_rate = dict(frappe.get_all("SC Purchase Order Item", filters={"name": ["in", refs]}, fields=["name", "rate"],
                                      as_list=True))
        for r in self.items:
            fv = self._fc_vat(r)
            if fv is None or flt(fv) > 0:
                continue
            v = self._row_vat(r)
            base = flt(po_rate.get(r.po_item_ref))
            if v > 0 and base and abs(flt(r.rate) - base) < 0.005:
                r.rate = flt(base / (1 + v / 100), 2)

    def _auto_due_date(self):
        from supplycore.utils.payment_request import due_date_for
        if not self.due_date:
            # F34: ngày hóa đơn + thời hạn thanh toán của hợp đồng (mặc định 90) / điều khoản NCC / 30 ngày
            self.due_date = due_date_for(self)
        elif self.docstatus == 0 and not self.is_new():
            # UX-R4-G3-01: đổi ngày hóa đơn → tính lại hạn nếu hạn cũ là hạn tự tính (người dùng không tự nhập / sửa hạn)
            before = self.get_doc_before_save()
            if before and str(before.invoice_date or "") != str(self.invoice_date or "") \
                    and str(before.due_date or "") == str(self.due_date or ""):
                try:
                    auto_old = due_date_for(before)
                except Exception:
                    auto_old = None
                if auto_old and str(auto_old) == str(before.due_date):
                    self.due_date = due_date_for(self)
        # UX-D4-16 / D8-04: ngày hóa đơn không ở tương lai; hạn thanh toán không trước ngày hóa đơn (chỉ khi còn nháp)
        from frappe.utils import getdate, today as _today
        if self.docstatus == 0 and self.invoice_date:
            if getdate(self.invoice_date) > getdate(_today()):
                frappe.throw(_("Ngày hóa đơn {0} ở tương lai").format(frappe.format(self.invoice_date, {"fieldtype": "Date"})))
            if self.due_date and getdate(self.due_date) < getdate(self.invoice_date):
                frappe.throw(_("Hạn thanh toán không được trước ngày hóa đơn"))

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

        ref_pos = self._ref_pos()
        if len(ref_pos) > 1:  # UX-R5-G4 (R4-G4-04): hóa đơn gồm hàng của nhiều đơn mua (từ HĐĐT) — đối chiếu theo từng dòng
            self._po_overage_multi(pi_total)  # UX-R9-G3-01: vẫn chặn vượt từng đơn mua (theo phần dòng của đơn đó)
            # UX-R10-G3-01: tổng so sánh theo cơ sở giá của từng dòng (dòng hợp đồng gồm VAT, dòng khẩn trước thuế)
            self._three_way_match_multi(ref_pos, round_vnd(sum(flt(r.amount) * self._row_k(r) for r in self.items)))
            return

        # PR total: cộng tất cả PR đã submit liên kết với PO này (trừ is_return)
        pr_total = flt(frappe.db.sql("""
            SELECT COALESCE(SUM(total_value), 0)
            FROM `tabSC Purchase Receipt`
            WHERE purchase_order = %s AND docstatus = 1 AND is_return = 0
        """, self.purchase_order)[0][0])

        tolerance = _get_tolerance_pct()
        # UX-V48-01: giao / lập hóa đơn từng phần — so hóa đơn với phần đã nhận mà chưa lập hóa đơn
        # (đơn mua chỉ còn là trần: tổng các hóa đơn không vượt đơn mua)
        # UX-R9-G3-01: "đã lập hóa đơn" của đơn mua tính theo dòng hóa đơn thuộc đơn mua đó (HĐĐT nhiều đơn mua)
        billed_other = po_billed_subtotal(self.purchase_order, exclude=self.name)
        po_base, pr_base = po_total, pr_total
        if self.get("purchase_receipt"):
            # UX-V49-01: hóa đơn lập theo một phiếu nhập → so với đúng phiếu nhập đó (đơn mua có nhiều lần giao)
            pr_base = flt(frappe.db.get_value("SC Purchase Receipt", self.purchase_receipt, "total_value"))
            # UX-R2-G4-02: hóa đơn lập cho một phần phiếu nhập → so với giá trị đúng phần SL đã lập trên hóa đơn này
            _part = self._pr_part_value()
            if _part is not None:
                # UX-R3-G1-01: SL trên hóa đơn đã là phần được lập (đã loại hàng không đạt) → không trừ hàng không đạt lần hai
                pr_base = _part
            else:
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
            self._throw_po_overage(self.purchase_order, po_total, billed_other, pi_total)

        line_bad = self._line_price_mismatch(tolerance)  # UX-RT-G4-07: lệch đơn giá từng dòng cũng là lệch
        if po_var_pct <= tolerance and (pr_total == 0 or pr_var_pct <= tolerance) and not line_bad:
            self.three_way_match_status = "Match"
        else:
            self.three_way_match_status = "Mismatch"
            # UX-R3-G4-08: câu nhắc dành cho người lập — không hiện cho người duyệt / lúc ghi sổ
            # UX-R4-G4-05: đã có giải trình thì không nhắc nữa
            if (self.docstatus == 0 and self.get("approval_status") in (None, "", "Nháp", "Từ chối")
                    and not (self.get("mismatch_explanation") or "").strip()):
                frappe.msgprint(
                    _("Đối chiếu ba chiều lệch: hóa đơn {0}, đơn mua {1} (lệch {2}%), phiếu nhập {3} (lệch {4}%). {5} "
                      "Nhập \"Giải trình chênh lệch\" trước khi trình duyệt.").format(
                        _vm(pi_total), _vm(po_base), _vp(po_var_pct),  # UX-R3-G1-06: 300.000 ₫, 36,36
                        _vm(pr_base), _vp(pr_var_pct), self._line_diffs(),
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
    def approval_preview_pending(self):
        """UX-R10-G3-11: dòng hợp đồng chưa có thuế suất → đối chiếu ba chiều tạm báo Lệch (HDND-D-05) và chưa trình được;
        xem trước luồng duyệt lúc này sẽ ra bậc của quy tắc "lệch 3 chiều" (GĐ) — sai với luồng thật sau khi chọn thuế suất.
        Trả câu giải thích để khối Phê duyệt không hiện các bậc tạm."""
        if self.docstatus != 0 or not self._vat_unset_rows():
            return None
        return _("Chưa xác định thuế suất của dòng hợp đồng — luồng duyệt (các bậc, người duyệt) sẽ xác định sau khi chọn "
                 "thuế suất theo hóa đơn NCC và Lưu.")

    def _service_expense_account(self):
        """UX-R8-G3-01: TK chi phí cho hóa đơn dịch vụ không qua kho (không phiếu nhập; đánh dấu dịch vụ, hoặc mọi dòng
        là vật tư không quản lý kho). Trả None với hóa đơn hàng hóa (ghi 152 như cũ)."""
        from supplycore.utils.einvoice import service_invoice_goods
        if self.get("purchase_receipt") or self.get("is_debit_note") or self.get("is_credit_note"):
            return None
        if not any(r.get("item") for r in self.items) or service_invoice_goods(self):
            return None
        code = frappe.db.get_single_value("SupplyCore Settings", "service_expense_account") or "642"  # tạm, chờ BA chốt
        return _resolve_account(code)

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

        if self.get("is_debit_note") or self.get("is_credit_note"):
            # UX-V36-05: giấy báo nợ trả hàng — Nợ 331 / Có 152, Có 1331 (đảo bút toán mua)
            # UX-R2-G3-01: giấy báo có (NCC hoàn tiền) cũng là đảo bút toán mua — trước đây ghi như hóa đơn mua (tăng nợ phải trả).
            # Phần NCC hoàn tiền về (Nợ 112 / Có 331) ghi khi nhận tiền (record_supplier_refund).
            # UX-V31-Q1 (D8-01, BA chốt 22/12): giấy báo có = Nợ 331 / Có 152 (tiền hàng), Có 1331 (VAT); hủy thì đảo (cancel_voucher).
            lbl = "Giấy báo có" if self.get("is_credit_note") else "Giấy báo nợ"
            entries = [{"account": acc_payable, "debit": flt(self.grand_total), "party_type": "SC Supplier",
                        "party": self.supplier, "remarks": f"{lbl} {self.name} — giảm phải trả NCC"},
                       {"account": acc_inventory, "credit": flt(self.subtotal),
                        "remarks": f"{lbl} {self.name} — hàng trả NCC"}]
            if flt(self.vat_amount) > 0 and acc_vat:
                entries.append({"account": acc_vat, "credit": flt(self.vat_amount),
                                "remarks": f"{lbl} {self.name} — giảm VAT khấu trừ"})
            SCGLEntry.post_journal(entries=entries, voucher_type="SC Purchase Invoice", voucher_no=self.name,
                                   posting_date=self.invoice_date)
            return
        # UX-R8-G3-01: hóa đơn dịch vụ / vật tư không qua kho không ghi Nợ 152 — ghi Nợ TK chi phí cấu hình
        # (SupplyCore Settings › TK chi phí hóa đơn dịch vụ; trống = 642 — tạm, chờ BA chốt tài khoản)
        acc_expense = self._service_expense_account()
        if acc_expense:
            entries = [{"account": acc_expense, "debit": flt(self.subtotal),
                        "remarks": f"PI {self.name} — chi phí dịch vụ / vật tư không qua kho"}]
        else:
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
VALID_VAT_RATES = (0, 5, 8, 10)


def _line_vat_totals(doc):
    """UX-R9-G3-02: hóa đơn nhiều thuế suất (sc_vat_by_line) — mỗi dòng mang thuế suất / loại thuế riêng (lấy từ HĐĐT);
    VAT dòng = thành tiền × thuế suất dòng; Tiền VAT = tổng VAT dòng. Ô VAT (%) đầu phiếu = thuế suất cao nhất (tham khảo),
    không còn là số bình quân lẻ."""
    total, rates = 0, set()
    for r in doc.items:
        if r.get("vat_category") in ("KCT", "KKKNT"):
            r.vat_rate = 0
        elif r.get("vat_rate") in (None, "") and r.get("po_item_ref"):
            # F39 / NT-11: dòng chưa có thuế suất (không từ HĐĐT / nhập tay) → thuế suất của dòng hợp đồng mà dòng đơn mua trỏ tới
            from supplycore.utils.contract_rows import po_line_vat
            fv = po_line_vat(r.po_item_ref, r.item, doc.get("invoice_date"))  # HT-24
            if fv is not None:
                r.vat_rate = flt(fv)
        v = flt(r.vat_rate)
        # như đầu phiếu: HĐĐT có thể mang thuế suất khác (0–10%) theo XML; nhập tay chỉ 0 / 5 / 8 / 10
        if v < 0 or v > 10 or (not doc.get("sc_einvoice") and v not in VALID_VAT_RATES):
            frappe.throw(_("Dòng {0}: thuế suất GTGT {1}% không hợp lệ — chọn 0, 5, 8, 10% hoặc loại KCT / KKKNT.").format(
                r.idx, f"{v:g}"), title=_("Thuế suất không hợp lệ"))
        r.vat_amount = round_vnd(flt(r.amount) * v / 100)  # HDND-D-08
        total += r.vat_amount
        rates.add(v)
    doc.vat_amount = total
    doc.vat_rate = max(rates) if rates else 0
    cats = {(r.get("vat_category") or "") for r in doc.items}
    doc.vat_category = cats.pop() if len(cats) == 1 and doc.items else None


def invoice_line_vat(pi_name):
    """UX-R9-G3-02: thuế suất / loại thuế theo vật tư của một hóa đơn mua — {item: (vat_rate, vat_category)}.
    Hóa đơn tính theo dòng: lấy trên dòng. Hóa đơn cũ mang thuế suất bình quân lẻ (HĐĐT nhiều thuế suất lập trước khi có
    thuế suất theo dòng): lấy theo dòng HĐĐT gốc. Còn lại: thuế suất đầu phiếu."""
    pi = frappe.db.get_value("SC Purchase Invoice", pi_name, ["vat_rate", "vat_category", "sc_vat_by_line", "sc_einvoice"],
                             as_dict=True)
    if not pi:
        return {}
    out = {}
    if pi.sc_vat_by_line:
        for r in frappe.get_all("SC PI Item", filters={"parent": pi_name}, fields=["item", "vat_rate", "vat_category"],
                                order_by="idx"):
            out.setdefault(r.item, (flt(r.vat_rate), r.vat_category or None))
        return out
    if pi.sc_einvoice and flt(pi.vat_rate) not in VALID_VAT_RATES:
        meta = frappe.get_meta("SC E-Invoice Line") if frappe.db.exists("DocType", "SC E-Invoice Line") else None
        if meta and meta.has_field("vat_pct"):
            fields = ["item", "vat_pct"] + (["vat_category"] if meta.has_field("vat_category") else [])
            for r in frappe.get_all("SC E-Invoice Line", filters={"parent": pi.sc_einvoice}, fields=fields, order_by="idx"):
                if r.item:
                    cat = r.get("vat_category") or None
                    out.setdefault(r.item, (0 if cat in ("KCT", "KKKNT") else flt(r.vat_pct), cat))
    out["__header__"] = (flt(pi.vat_rate), pi.vat_category or None)
    return out


def line_vat_rate_sql(pi="pi", pii="pii"):
    """UX-R9-G3-02: biểu thức SQL thuế suất áp cho một dòng hóa đơn (dòng nếu hóa đơn tính theo dòng, không thì đầu phiếu)."""
    return f"(CASE WHEN COALESCE({pi}.sc_vat_by_line, 0) = 1 THEN IFNULL({pii}.vat_rate, 0) ELSE IFNULL({pi}.vat_rate, 0) END)"


def po_billed_by_line(pos, exclude=None):
    """UX-R9-G3-01: số đã lập hóa đơn (hóa đơn đã ghi sổ, không kể giấy báo nợ / có) theo đơn mua, cộng theo DÒNG:
    dòng thuộc đơn mua của dòng (po_item_ref → đơn mua; không có thì phiếu nhập của dòng; không có nữa thì đơn mua đầu
    phiếu). Trả {po: {"subtotal", "grand_total", "paid"}} — grand_total / paid chia theo tỷ lệ tiền hàng của dòng."""
    pos = [p for p in (pos or []) if p]
    if not pos:
        return {}
    out = {}
    for r in frappe.db.sql("""
            SELECT COALESCE(poi.parent, pr.purchase_order, pi.purchase_order) AS po,
                   SUM(pii.amount) AS subtotal,
                   SUM(pii.amount * pi.grand_total / NULLIF(pi.subtotal, 0)) AS grand_total,
                   -- UX-R13-G3-01: đã thanh toán gồm cả phần cấn giấy báo nợ (tổng − còn nợ)
                   SUM(pii.amount * (pi.grand_total - IFNULL(pi.outstanding_amount, 0)) / NULLIF(pi.subtotal, 0)) AS paid
            FROM `tabSC PI Item` pii
            JOIN `tabSC Purchase Invoice` pi ON pi.name = pii.parent
            LEFT JOIN `tabSC Purchase Order Item` poi ON poi.name = pii.po_item_ref
            LEFT JOIN `tabSC Purchase Receipt Item` pri ON pri.name = pii.pr_item_ref
            LEFT JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
            WHERE pi.docstatus = 1 AND pi.name != %(x)s
              AND COALESCE(pi.is_debit_note, 0) = 0 AND COALESCE(pi.is_credit_note, 0) = 0
              AND COALESCE(poi.parent, pr.purchase_order, pi.purchase_order) IN %(pos)s
            GROUP BY COALESCE(poi.parent, pr.purchase_order, pi.purchase_order)""",
                           {"x": exclude or "", "pos": tuple(pos)}, as_dict=True):
        out[r.po] = {"subtotal": flt(r.subtotal), "grand_total": flt(r.grand_total), "paid": flt(r.paid)}
    return out


def po_billed_subtotal(po, exclude=None):
    """UX-R9-G3-01: tiền hàng (trước thuế) đã lập hóa đơn cho một đơn mua, theo dòng (po_billed_by_line)."""
    return flt((po_billed_by_line([po], exclude).get(po) or {}).get("subtotal"))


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
    # UX-D11-02: chỉ vai được tạo hóa đơn mua (kế toán…) mới lập từ phiếu nhập
    if not frappe.has_permission("SC Purchase Invoice", "create"):  # UX-RT-G4-05: thông báo tiếng Việt
        frappe.throw(_("Vai trò của anh/chị không được lập hóa đơn mua — nhờ Kế toán lập."), frappe.PermissionError,
                     title=_("Không có quyền"))
    # UX-D12-01: khóa phiếu nhập để hai yêu cầu đồng thời không cùng lập hóa đơn
    frappe.db.sql("SELECT name FROM `tabSC Purchase Receipt` WHERE name = %s FOR UPDATE", pr_name)
    pr = frappe.get_doc("SC Purchase Receipt", pr_name)
    if pr.docstatus != 1:
        frappe.throw(_("Phiếu nhập {0} chưa ghi sổ — chưa lập hóa đơn được").format(pr_name), title=_("Phiếu nhập chưa ghi sổ"))  # UX-R10-G1-04
    if pr.qc_status == "Rejected":
        frappe.throw(_("Phiếu nhập {0} kiểm định không đạt — không lập hóa đơn").format(pr_name),
                      title="SC-E007 QC_REJECTED")
    # UX-M23-03 / M23-10: phiếu nhập phải kiểm định xong; KCS không đạt thì chỉ lập hóa đơn khi biên bản kiểm nhập đã ký
    if pr.get("qc_required") and pr.get("qc_status") in (None, "", "Pending"):
        frappe.throw(_("Phiếu nhập {0} chưa có kết luận KCS — chờ kiểm định xong mới lập hóa đơn.").format(pr_name),
                     title=_("Chưa kiểm định"))
    if pr.get("qc_status") == "Fail" and not (pr.get("inspection_record") and frappe.db.get_value(
            "SC Receiving Inspection Record", pr.inspection_record, "docstatus") == 1):
        frappe.throw(_("Phiếu nhập {0}: KCS kết luận Không đạt và chưa có biên bản kiểm nhập đã ký — không lập hóa đơn.").format(pr_name),
                     title=_("KCS không đạt"))
    # Check duplicate — UX-R3-G3-01: hóa đơn nháp đang có thì mở nó; đã có hóa đơn ghi sổ một phần → lập hóa đơn bổ sung
    # cho phần SL chưa lập hóa đơn (theo dòng phiếu nhập)
    # UX-R3-G4-02: đọc bằng locking read (REPEATABLE-READ: đọc thường thấy snapshot trước lúc chờ khóa → 5 request ra 5 nháp)
    draft = frappe.db.sql("""SELECT name FROM `tabSC Purchase Invoice` WHERE purchase_receipt = %s AND docstatus = 0
        AND IFNULL(is_debit_note, 0) = 0 AND IFNULL(is_credit_note, 0) = 0 ORDER BY creation LIMIT 1 FOR UPDATE""", pr_name)
    if draft:
        # đã có hóa đơn nháp (người này hoặc người khác vừa lập) → mở hóa đơn đó, không tạo thêm
        frappe.msgprint(_("Phiếu nhập {0} đã có hóa đơn mua nháp {1} — mở hóa đơn đó.").format(pr_name, draft[0][0]),
                        indicator="blue", alert=True)
        return draft[0][0]
    billed = pr_billed_qty(pr_name, for_update=True)
    if billed and not any(v > 1e-9 for v in pr_remaining_qty(pr_name, billed).values()):
        frappe.throw(_("Phiếu nhập {0} đã lập hóa đơn đủ số lượng — không còn phần nào để lập hóa đơn bổ sung.").format(pr_name),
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
    # UX-R10-G3-10: số đó đã dùng ở hóa đơn khác của NCC (vd hóa đơn bổ sung, hóa đơn đầu đã lấy số này) → để số tạm
    # UX-R11-G3-R10-G3-10: so ký hiệu + số chuẩn hóa ("C26TRB/2001" = hóa đơn số 2001 ký hiệu 1C26TRB ở ô riêng)
    if _inv_no and find_duplicate_invoice(pr.supplier, _inv_no):
        _inv_no = None
    pi.supplier_invoice_no = _inv_no or f"AUTO-{pr_name}"
    pi.invoice_date = today()
    # UX-R6-R6-G3-03: để trống — validate (_auto_due_date) tính theo thời hạn thanh toán của HĐ khung / NCC (due_date_for)
    pi.due_date = None
    pi.vat_rate = 10  # default VAT VN — chỉ dùng khi không dòng nào theo hợp đồng có thuế suất (F39: xem dưới)
    pi.remarks = _("Tự tạo từ phiếu nhập {0} (kho nhập: {1})").format(
        pr_name, pr.to_warehouse or "—")
    # UX-V55-02: dòng theo hợp đồng khung có đơn giá đã gồm VAT (thuế suất trên dòng hợp đồng) → tách giá chưa VAT
    # F39 / NT-11: thuế suất lấy theo dòng hợp đồng của dòng đơn mua (sc_fc_item) — mã cỡ dùng thuế suất của dòng chung.
    # Cách tính: đơn giá chưa VAT = round(đơn giá gồm VAT / (1 + VAT%), 2); tiền hàng = SL × đơn giá chưa VAT;
    # VAT = round(tiền hàng × VAT%) (làm tròn đồng); tổng = tiền hàng + VAT.
    from supplycore.utils.contract_rows import po_line_vat
    # UX-R10-G3-04: cờ / thuế suất theo dòng chỉ xét các dòng đưa vào hóa đơn này (bỏ dòng đã lập hóa đơn đủ / hội đồng
    # không chấp nhận hết) — hóa đơn bổ sung chỉ còn một loại dòng thì dùng thuế suất đầu phiếu như thường
    _left = pr_remaining_qty(pr_name, billed)
    vat_of, vat_unset = {}, set()
    for r in pr.items:
        if _left.get(r.name, 1) <= 1e-9:
            continue
        v = po_line_vat(r.po_item_ref, r.item, pi.invoice_date) if r.get("po_item_ref") else None  # HT-24
        if v is not None and flt(v) > 0:
            vat_of[r.name] = flt(v)
        elif v is not None:
            vat_unset.add(r.name)  # HDND-D-05: dòng hợp đồng để trống thuế suất — không tự gán 10%
    if vat_unset:
        # HDND-D-05: VAT chưa xác định → để 0 và bắt kế toán chọn thuế suất (không tự đặt 10% lên giá đã gồm thuế)
        pi.vat_rate = 0
        pi.remarks += " " + _("Dòng hợp đồng chưa có thuế suất — kiểm tra VAT: chọn thuế suất theo hóa đơn NCC trước khi trình.")
        if vat_of:
            pi.sc_vat_by_line = 1
    if vat_of:
        # UX-V82: giải thích đơn giá khác đơn mua
        pi.remarks += " " + _("Đơn giá hợp đồng khung đã gồm VAT — hóa đơn ghi đơn giá chưa VAT, thuế tính riêng.")
        rates = set(vat_of.values())
        pi.vat_rate = rates.pop() if len(rates) == 1 else max(rates)
        if len(set(vat_of.values())) > 1 or vat_unset:
            pi.remarks += " " + _("Các dòng có thuế suất khác nhau — kiểm tra lại VAT theo hóa đơn NCC.")
            # UX-R9-G3-02 + F39: nhiều thuế suất theo dòng hợp đồng → tính VAT theo dòng (sc_vat_by_line), mỗi dòng mang
            # thuế suất của dòng hợp đồng; dòng không theo hợp đồng giữ thuế suất mặc định đầu phiếu
            pi.sc_vat_by_line = 1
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
        # HDND-A-05: biên bản kiểm nhập ghi SL theo ĐVT gốc → quy về ĐVT của dòng phiếu nhập (Hộp = 100 Cái)
        qty = accepted[r.name] / (flt(r.get("conversion_factor")) or 1) if r.name in accepted else flt(r.qty)
        qty -= billed.get(r.name, 0)  # UX-R3-G3-01: chỉ phần chưa lập hóa đơn
        if qty <= 1e-9:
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
            **({"vat_rate": 0 if r.name in vat_unset else vat_of.get(r.name, 10)} if pi.get("sc_vat_by_line") else {}),
        })
    if not pi.items:  # UX-R3-G2-12: hội đồng không chấp nhận hàng nào → báo rõ thay lỗi thiếu dòng
        frappe.throw(_("Phiếu nhập {0}: hội đồng kiểm nhập không chấp nhận hàng nào — không có gì để lập hóa đơn; "
                       "lập phiếu trả NCC cho hàng không đạt.").format(pr_name), title=_("Không có hàng đạt"))
    if billed:
        pi.remarks += " " + _("Hóa đơn bổ sung cho phần chưa lập hóa đơn của phiếu nhập.")
    pi.flags.ignore_permissions = True
    pi.insert()
    return pi.name


def accepted_qty(pr_item):
    """HDND-D-04: SL hội đồng kiểm nhập chấp nhận của một dòng phiếu nhập (biên bản kiểm nhập đã ký); None nếu chưa có
    biên bản ký / biên bản không có dòng này."""
    pr = frappe.db.get_value("SC Purchase Receipt Item", pr_item, "parent")
    rec = frappe.db.get_value("SC Purchase Receipt", pr, "inspection_record") if pr else None
    if not rec or frappe.db.get_value("SC Receiving Inspection Record", rec, "docstatus") != 1:
        return None
    rows = frappe.get_all("SC Inspection Record Item", filters={"parent": rec, "receipt_item": pr_item}, pluck="qty_accepted")
    # HDND-A-05: biên bản ghi theo ĐVT gốc → quy về ĐVT của dòng phiếu nhập để so với qty dòng
    cf = flt(frappe.db.get_value("SC Purchase Receipt Item", pr_item, "conversion_factor")) or 1
    return sum(flt(x) for x in rows) / cf if rows else None


def pr_billed_qty(pr_name, exclude=None, for_update=False):
    """UX-R3-G3-01: SL đã lập trên hóa đơn mua chưa hủy (không tính giấy báo nợ / có) theo từng dòng phiếu nhập."""
    rows = frappe.db.sql("""SELECT i.pr_item_ref, SUM(i.qty) FROM `tabSC PI Item` i
        JOIN `tabSC Purchase Invoice` p ON p.name = i.parent
        JOIN `tabSC Purchase Receipt Item` pri ON pri.name = i.pr_item_ref
        WHERE pri.parent = %s AND p.docstatus < 2 AND p.name != %s
          AND IFNULL(p.is_debit_note, 0) = 0 AND IFNULL(p.is_credit_note, 0) = 0
        GROUP BY i.pr_item_ref""" + (" FOR UPDATE" if for_update else ""), (pr_name, exclude or ""))
    out = {r[0]: flt(r[1]) for r in rows}
    # hóa đơn cũ gắn phiếu nhập ở đầu phiếu nhưng dòng không có tham chiếu → coi như đã lập đủ dòng cùng vật tư
    legacy = frappe.db.sql("""SELECT i.item, SUM(i.qty) FROM `tabSC PI Item` i JOIN `tabSC Purchase Invoice` p ON p.name = i.parent
        WHERE p.purchase_receipt = %s AND p.docstatus < 2 AND p.name != %s AND IFNULL(i.pr_item_ref, '') = ''
          AND IFNULL(p.is_debit_note, 0) = 0 AND IFNULL(p.is_credit_note, 0) = 0 GROUP BY i.item"""
        + (" FOR UPDATE" if for_update else ""), (pr_name, exclude or ""))
    if legacy:
        left = {r[0]: flt(r[1]) for r in legacy}
        for pri in frappe.get_all("SC Purchase Receipt Item", filters={"parent": pr_name}, fields=["name", "item", "qty"],
                                  order_by="idx"):
            take = min(left.get(pri.item, 0), flt(pri.qty) - out.get(pri.name, 0))
            if take > 0:
                out[pri.name] = out.get(pri.name, 0) + take
                left[pri.item] -= take
    return out


def pr_remaining_qty(pr_name, billed=None):
    """UX-R3-G3-01: SL còn được lập hóa đơn theo dòng phiếu nhập (SL nhận — hoặc SL hội đồng chấp nhận — trừ đã lập)."""
    billed = pr_billed_qty(pr_name) if billed is None else billed
    pr = frappe.db.get_value("SC Purchase Receipt", pr_name, ["inspection_record"], as_dict=True) or {}
    accepted = {}
    if pr.get("inspection_record") and frappe.db.get_value("SC Receiving Inspection Record", pr.inspection_record, "docstatus") == 1:
        for it in frappe.get_all("SC Inspection Record Item", filters={"parent": pr.inspection_record, "purchase_receipt": pr_name},
                                 fields=["receipt_item", "qty_accepted"]):
            if it.receipt_item:
                accepted[it.receipt_item] = accepted.get(it.receipt_item, 0) + flt(it.qty_accepted)
    return {r.name: (accepted[r.name] if r.name in accepted else flt(r.qty)) - billed.get(r.name, 0)
            for r in frappe.get_all("SC Purchase Receipt Item", filters={"parent": pr_name}, fields=["name", "qty"])}


def _uom_factor(item, uom):
    """HDND-A-05: hệ số quy đổi ĐVT của dòng hóa đơn (không có bảng quy đổi / ĐVT gốc → 1)."""
    from supplycore.utils.item_master import safe_factor
    return safe_factor(item, uom)


def _rejected_value(pr_name):
    """UX-V81-01: giá trị hàng hội đồng kiểm nhập không chấp nhận trên phiếu nhập (theo biên bản đã ký, đơn giá phiếu nhập)."""
    rec = frappe.db.get_value("SC Purchase Receipt", pr_name, "inspection_record")
    if not rec or frappe.db.get_value("SC Receiving Inspection Record", rec, "docstatus") != 1:
        return 0
    # HDND-A-05: SL biên bản theo ĐVT gốc × đơn giá theo ĐVT gốc (đơn giá dòng ÷ hệ số)
    return flt(frappe.db.sql("""SELECT COALESCE(SUM(i.qty_rejected * pri.rate / IFNULL(NULLIF(pri.conversion_factor, 0), 1)), 0)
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
    if pi.get("is_debit_note") or pi.get("is_credit_note"):  # UX-V37-01 / UX-R2-G3-01: giấy báo nợ — khoản giảm công nợ, không có trạng thái thanh toán
        # UX-R4-G3-02: tiền NCC đã hoàn (Nợ 112 / Có 331) giảm phần còn phải thu của giấy báo có
        refunded = supplier_refunded(invoice_name) if pi.get("is_credit_note") else 0
        frappe.db.set_value("SC Purchase Invoice", invoice_name, {"paid_amount": paid, "outstanding_amount": -abs(grand) + dn_cred + refunded},
                            update_modified=False)
        # UX-R4-G3-07: giấy báo nợ đã cấn trừ hết → phiếu trả hoàn tất ("Closed"); hủy phiếu chi cấn trừ → chờ NCC lại
        if pi.get("is_debit_note") and pi.docstatus == 1 and pi.get("return_against_pr"):
            cur = frappe.db.get_value("SC Purchase Receipt", pi.return_against_pr, "return_status")
            done = abs(-abs(grand) + dn_cred) <= 0.5
            if done and cur == "Pending Supplier Response":
                frappe.db.set_value("SC Purchase Receipt", pi.return_against_pr, "return_status", "Closed", update_modified=False)
            elif not done and cur == "Closed":
                frappe.db.set_value("SC Purchase Receipt", pi.return_against_pr, "return_status", "Pending Supplier Response",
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


@frappe.whitelist(methods=["POST"])
def release_payment_hold(name, note=None):
    """UX-R2-G4-01: Kế toán trưởng (hoặc quản trị) gỡ giữ thanh toán cho hóa đơn đã ghi sổ bị lệch / ghi nhận chênh lệch."""
    if not ({"SupplyCore Chief Accountant", "System Manager"} & set(frappe.get_roles())):
        frappe.throw(_("Chỉ Kế toán trưởng được gỡ giữ thanh toán"), frappe.PermissionError)
    if not (note or "").strip():
        frappe.throw(_("Nhập ghi chú (lý do chấp nhận chênh lệch / gỡ giữ thanh toán)"))
    # UX-R3-G4-09 (c): khóa hóa đơn, đọc lại bằng locking read — hai lần bấm cùng lúc chỉ gỡ một lần
    held = frappe.db.sql("SELECT payment_hold FROM `tabSC Purchase Invoice` WHERE name = %s FOR UPDATE", name)
    doc = frappe.get_doc("SC Purchase Invoice", name)
    if doc.docstatus != 1:
        frappe.throw(_("Chỉ gỡ giữ thanh toán cho hóa đơn đã ghi sổ — hóa đơn nháp: duyệt và ghi sổ trước."))
    if not (held and cint(held[0][0])):
        return {"payment_hold": 0}
    vals = {"payment_hold": 0}
    if doc.three_way_match_status == "Mismatch":
        vals["three_way_match_status"] = "Force Approved"
    doc.db_set(vals)
    doc.add_comment("Info", _("Kế toán trưởng {0} gỡ giữ thanh toán: {1}").format(
        frappe.utils.get_fullname(frappe.session.user), note.strip()))  # UX-R3-G4-09: họ tên thay email
    return {"payment_hold": 0}


# ---------------------------------------------------------------------------
# UX-R4-G3-02: NCC hoàn tiền cho giấy báo có — Nợ 1121 (1111) / Có 331
# ---------------------------------------------------------------------------
REFUND_PREFIX = "REFUND-"  # voucher_detail_no của bút toán hoàn tiền (chứng từ gốc = giấy báo có)


def supplier_refunded(name):
    """Tổng tiền NCC đã hoàn cho giấy báo có `name` (bút toán Có 331 chưa hủy)."""
    return flt(frappe.db.sql("""SELECT COALESCE(SUM(credit), 0) FROM `tabSC GL Entry`
        WHERE voucher_type = 'SC Purchase Invoice' AND voucher_no = %s AND is_cancelled = 0 AND credit > 0
          AND voucher_detail_no LIKE %s""", (name, REFUND_PREFIX + "%"))[0][0])


@frappe.whitelist(methods=["POST"])
def record_supplier_refund(name, amount, posting_date=None, account_code="1121", bank_account=None, note=None):
    """Ghi nhận NCC đã chuyển trả tiền cho giấy báo có (hoàn tiền) đã ghi sổ.

    Bút toán: Nợ 1121 (chuyển khoản) / 1111 (tiền mặt) — Có 331 (đối tượng NCC); giảm phần còn phải thu của
    giấy báo có (outstanding âm → 0). UX-V31-Q1: BA đã chốt D8-01 (22/12) — giấy báo có ghi Nợ 331 / Có 152, 1331;
    tiền NCC hoàn về ghi Nợ 112 / Có 331.
    """
    from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
    from supplycore.utils.payment_request import _vnd
    if not ({"SupplyCore Accountant", "SupplyCore Chief Accountant", "System Manager"} & set(frappe.get_roles())):
        frappe.throw(_("Chỉ Kế toán / Kế toán trưởng được ghi nhận tiền NCC hoàn"), frappe.PermissionError)
    frappe.db.sql("SELECT name FROM `tabSC Purchase Invoice` WHERE name = %s FOR UPDATE", name)
    doc = frappe.get_doc("SC Purchase Invoice", name)
    if not doc.get("is_credit_note") or doc.docstatus != 1:
        frappe.throw(_("Chỉ ghi nhận tiền hoàn cho giấy báo có (NCC hoàn tiền) đã ghi sổ"))
    amount = flt(amount)
    remaining = flt(abs(flt(doc.grand_total)) - supplier_refunded(name))
    if amount <= 0:
        frappe.throw(_("Số tiền NCC hoàn phải lớn hơn 0"))
    if amount - remaining > 0.01:
        frappe.throw(_("Số tiền {0} vượt phần NCC còn phải hoàn của giấy báo có {1} ({2})").format(
            _vnd(amount), name, _vnd(remaining)))
    posting_date = getdate(posting_date or today())
    if posting_date > getdate(today()):
        frappe.throw(_("Ngày nhận tiền không được ở tương lai"))
    if posting_date < getdate(doc.invoice_date):
        frappe.throw(_("Ngày nhận tiền không được trước ngày giấy báo có"))
    if account_code not in ("1121", "1111"):
        frappe.throw(_("Tài khoản nhận tiền phải là 1121 (ngân hàng) hoặc 1111 (tiền mặt)"))
    from supplycore.utils.period_lock import check as _period_check
    _period_check(posting_date)
    acc_cash, acc_payable = _resolve_account(account_code), _resolve_account("331")
    if not (acc_cash and acc_payable):
        frappe.throw(_("Chưa cấu hình tài khoản {0} / 331").format(account_code))
    detail = REFUND_PREFIX + frappe.generate_hash(length=10)
    bank_txt = f" — TK {bank_account.strip()}" if (bank_account or "").strip() else ""
    rem = f"NCC hoàn tiền giấy báo có {name}{bank_txt}"
    for e in ({"account": acc_cash, "debit": amount, "party_type": None, "party": None},
              {"account": acc_payable, "credit": amount, "party_type": "SC Supplier", "party": doc.supplier}):
        SCGLEntry.post(e["account"], debit=e.get("debit", 0), credit=e.get("credit", 0),
                       voucher_type="SC Purchase Invoice", voucher_no=name, posting_date=posting_date,
                       party_type=e["party_type"], party=e["party"], voucher_detail_no=detail, remarks=rem)
    update_outstanding(name)
    doc.add_comment("Info", _("{0} ghi nhận NCC hoàn {1} ngày {2} vào tài khoản {3}{4}{5}").format(
        frappe.utils.get_fullname(frappe.session.user), _vnd(amount),
        frappe.format(posting_date, {"fieldtype": "Date"}), account_code, bank_txt,
        f": {note.strip()}" if (note or "").strip() else ""))
    out = frappe.db.get_value("SC Purchase Invoice", name, "outstanding_amount")
    return {"outstanding_amount": out, "refunded": supplier_refunded(name),
            # UX-R5-G3-06: toast nêu số tiền, ngày
            "message": _("Đã ghi nhận NCC hoàn {0} ngày {1} vào {2}. Giấy báo có còn {3}.").format(
                _vnd(amount), frappe.format(posting_date, {"fieldtype": "Date"}), account_code, _vnd(abs(flt(out))))}
