"""SC Payment Entry — thanh toán NCC + GL post + sync PI outstanding (M8, UC-25)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, now


EXEC_THRESHOLD_DEFAULT = 50_000_000


BANK_METHODS = ("Bank Transfer", "Check")


def _vnd(v):
    return f"{flt(v):,.0f}".replace(",", ".") + " ₫"


class SCPaymentEntry(Document):

    def on_trash(self):
        # UX-R4-G3 (ghi chú): phiếu chi nháp chỉ người lập, Kế toán trưởng hoặc quản trị xóa được (giống hóa đơn mua)
        user = frappe.session.user
        if self.docstatus == 0 and user not in ("Administrator", self.owner) and not (
                {"SupplyCore Chief Accountant", "System Manager"} & set(frappe.get_roles(user))):
            frappe.throw(_("Chỉ người lập phiếu chi {0} ({1}) hoặc Kế toán trưởng được xóa phiếu nháp này").format(
                self.name, frappe.utils.get_fullname(self.owner)), frappe.PermissionError, title=_("Không có quyền xóa"))

    def validate(self):
        from supplycore.utils.validators import validate_supplier
        validate_supplier(self.supplier)
        self._lock_bank_account()
        self._compute_allocated_total()
        self._validate_references()
        self._validate_against_request()
        self._determine_approval_level()
        if self.docstatus == 0:
            self.status = "Draft"

    def before_submit(self):
        # F34: phiếu chi lập từ đề nghị thanh toán đã duyệt (KTT, GĐ) → không duyệt lại
        if self.get("sc_payment_request") and frappe.db.get_value("SC Payment Request", self.sc_payment_request, "docstatus") == 1:
            self.flags.ignore_approval = True  # quyết định của anh 17/12: GĐ duyệt đề nghị là đủ, mở thanh toán luôn
            # UX-D9-01: khóa đề nghị rồi kiểm lại số còn được chi (hai phiếu ghi sổ đồng thời)
            frappe.db.sql("SELECT name FROM `tabSC Payment Request` WHERE name = %s FOR UPDATE", self.sc_payment_request)
            self._validate_against_request()
            # UX-V102-01: chuyển khoản theo đề nghị phải có tài khoản thụ hưởng
            if self.payment_method == "Bank Transfer" and not (self.bank_account or "").strip():
                frappe.throw(_("Đề nghị {0} chưa có số tài khoản thụ hưởng của NCC — không chi chuyển khoản được. "
                               "Cập nhật tài khoản NCC (kế toán xác nhận) rồi lập lại đề nghị, hoặc chọn Tiền mặt.").format(
                                   self.sc_payment_request), title=_("Thiếu tài khoản thụ hưởng"))
        # F03-BR01: người duyệt theo SC Approval Rule (supplycore.utils.approval.before_submit)
        # UC-25 ngoại lệ: bank balance warning (không block)
        self._check_bank_balance()

    def on_submit(self):
        self._lock_and_check_outstanding()  # UX-V90-03
        self._post_gl_entries()
        self._update_invoices()
        self._apply_debit_note_credits()
        self.db_set("status", "Approved")
        by = frappe.session.user if frappe.session.user not in (None, "", "Guest") else "Administrator"
        if self.approval_exempt():  # UX-V102-04: người duyệt cuối của đề nghị (GĐ), không phải kế toán ghi sổ
            by = (frappe.get_all("SC Approval Log", filters={"parenttype": "SC Payment Request", "parent": self.sc_payment_request,
                                                             "action": "Duyệt"}, fields=["user"], order_by="idx desc", limit=1)
                  or [{}])[0].get("user") or by
        self.db_set("approved_by", by)
        self.db_set("approved_at", now())

    def on_cancel(self):
        from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
        SCGLEntry.cancel_voucher("SC Payment Entry", self.name)
        # Revert PI outstanding (kể cả giấy báo nợ đã cấn trừ theo phiếu này — UX-V57-01)
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import update_outstanding
        for ref in self.references:
            update_outstanding(ref.purchase_invoice)
        import json as _j
        for o in _j.loads(self.get("sc_credit_offsets") or "[]"):
            update_outstanding(o["dn"])
        self.db_set("status", "Cancelled")

    def _lock_bank_account(self):
        """UX-V27-01 (F11-BR03, F34): phiếu chi theo đề nghị đã duyệt — số tài khoản thụ hưởng lấy đúng số trên đề nghị,
        không sửa trên phiếu chi (sửa = rút lại đề nghị, xác nhận lại tài khoản, duyệt lại)."""
        if self.docstatus != 0 or not self.get("sc_payment_request"):
            return
        approved = frappe.db.get_value("SC Payment Request", self.sc_payment_request, "bank_account_no")
        if not approved:
            return
        if (self.bank_account or "").strip() != approved:
            if self.bank_account and getattr(frappe.local, "request", None):
                frappe.msgprint(_("Số tài khoản thụ hưởng lấy theo đề nghị đã duyệt {0}: {1}. Muốn đổi tài khoản phải sửa "
                                  "và duyệt lại đề nghị.").format(self.sc_payment_request, approved),
                                title=_("Tài khoản thụ hưởng"), indicator="orange", alert=True)
            self.bank_account = approved

    def approval_exempt_note(self):
        return _("Ghi sổ theo đề nghị thanh toán {0} đã duyệt (KTT, GĐ) — không duyệt lại").format(self.sc_payment_request)

    def approval_exempt(self):
        """UX-V27-06 (F34): phiếu chi lập từ đề nghị đã được KTT, GĐ duyệt — không trình duyệt thêm bậc nào
        (giữ theo quyết định "GĐ duyệt là đủ, mở thanh toán luôn"; HDND-XS-25 chỉ sửa phần cấn trừ giấy báo nợ)."""
        return bool(self.get("sc_payment_request")) and frappe.db.get_value(
            "SC Payment Request", self.sc_payment_request, "docstatus") == 1

    def before_approval_start(self):
        # UX-V27-04: kiểm điều kiện ghi sổ ngay khi trình duyệt (trước đây chỉ bắt sau khi đã duyệt)
        if self.get("payment_date") and getdate(self.payment_date) > getdate(frappe.utils.today()):  # UX-RT-G3-09 / D8-04
            frappe.throw(_("Ngày chi {0} ở tương lai — sửa ngày trước khi trình duyệt.").format(
                frappe.format(self.payment_date, {"fieldtype": "Date"})), title=_("Ngày chi không hợp lệ"))
        if not self._is_advance() and abs(flt(self.amount) - flt(self.allocated_total)) > 0.01:
            frappe.throw(_("Số tiền thanh toán {0} khác tổng phân bổ cho hóa đơn {1} — sửa cho bằng nhau trước khi trình.").format(
                frappe.format(self.amount, {"fieldtype": "Currency"}), frappe.format(self.allocated_total, {"fieldtype": "Currency"})))
        self._check_pending_others()  # UX-R2-G3-11

    def approval_routing_amount(self):
        """UX-V31-Q10 (BUG-D9-04, BA chốt (b)): hạn mức GĐ xét theo TỔNG MỘT HÓA ĐƠN — đã chi (phiếu chi đã ghi sổ) + đang chờ
        duyệt (phiếu chi khác của cùng hóa đơn) + phiếu này. Phiếu chi nhiều hóa đơn: lấy hóa đơn có tổng lớn nhất, và không
        nhỏ hơn chính số tiền phiếu này."""
        best = flt(self.amount)
        for r in self.references or []:
            if not r.get("purchase_invoice"):
                continue
            other = flt(frappe.db.sql("""SELECT COALESCE(SUM(ref.allocated_amount), 0) FROM `tabSC Payment Reference` ref
                JOIN `tabSC Payment Entry` pe ON pe.name = ref.parent
                WHERE ref.purchase_invoice = %s AND pe.name != %s
                  AND (pe.docstatus = 1 OR (pe.docstatus = 0 AND pe.approval_status = 'Chờ duyệt'))""",
                (r.purchase_invoice, self.name or ""))[0][0])
            best = max(best, other + flt(r.allocated_amount))
        return best

    def _check_pending_others(self):
        """UX-R2-G3-11: phiếu chi khác đang chờ duyệt cho cùng hóa đơn cũng tính vào số đã chi khi trình (như đề nghị
        thanh toán dùng requested_open) — hai phiếu chi tay cho cùng toàn bộ nợ không cùng trình được."""
        for r in self.references or []:
            if not r.get("purchase_invoice"):
                continue
            rows = frappe.db.sql("""SELECT pe.name, ref.allocated_amount FROM `tabSC Payment Reference` ref
                JOIN `tabSC Payment Entry` pe ON pe.name = ref.parent
                WHERE ref.purchase_invoice = %s AND pe.docstatus = 0 AND pe.name != %s
                  AND pe.approval_status = 'Chờ duyệt'""", (r.purchase_invoice, self.name or ""), as_dict=True)
            if not rows:
                continue
            pending = sum(flt(x.allocated_amount) for x in rows)
            out = flt(frappe.db.get_value("SC Purchase Invoice", r.purchase_invoice, "outstanding_amount"))
            if flt(r.allocated_amount) + pending > out + 0.5:
                frappe.throw(_("Hóa đơn {0}: đã có phiếu chi đang chờ duyệt {1} ({2}); thêm {3} sẽ vượt số còn nợ {4}.").format(
                    r.purchase_invoice, ", ".join(x.name for x in rows), _vnd(pending),
                    _vnd(r.allocated_amount), _vnd(out)),  # UX-R3-G3-06: tiền thống nhất "66.000 ₫"
                    title=_("Trùng phiếu chi"))

    def before_cancel(self):
        # UX-V27-02: đề nghị thanh toán trỏ tới phiếu này không chặn hủy — on_cancel trả đề nghị về Đã duyệt / Đã chi một phần
        self.ignore_linked_doctypes = tuple(set(getattr(self, "ignore_linked_doctypes", ()) or ()) | {"SC Payment Request"})

    # ------------------------------------------------------------------
    def _compute_allocated_total(self):
        self.allocated_total = sum(flt(r.allocated_amount) for r in self.references)
        if self._is_advance():  # F34-E2: tạm ứng theo hợp đồng, chưa có hóa đơn
            return
        if not self.references:
            frappe.throw(_("Chọn hóa đơn cần thanh toán (bảng phân bổ)"))
        if self.docstatus == 1 and abs(flt(self.amount) - flt(self.allocated_total)) > 0.01:
            frappe.throw(_("Tổng phân bổ {0} khác Số tiền thanh toán {1}").format(
                frappe.format(self.allocated_total, {"fieldtype": "Currency"}), frappe.format(self.amount, {"fieldtype": "Currency"})))

    def _is_advance(self):
        return bool(self.get("sc_payment_request")) and not self.references and frappe.db.get_value(
            "SC Payment Request", self.sc_payment_request, "request_type") == "Tạm ứng"

    def _validate_against_request(self):
        """UX-V50-01: phiếu chi theo đề nghị đã duyệt chỉ được chi đúng các hóa đơn và số tiền của đề nghị
        (thêm hóa đơn / vượt số thì không còn được miễn duyệt — phải lập đề nghị mới)."""
        req = self.get("sc_payment_request")
        from supplycore.utils.payment_request import _settled, DEDUCT
        if self.docstatus == 0 and self.get("payment_date"):  # UX-D4-16: không chi trước ngày hóa đơn
            from frappe.utils import getdate
            for ref in self.references:
                d = frappe.db.get_value("SC Purchase Invoice", ref.purchase_invoice, "invoice_date")
                if d and getdate(self.payment_date) < getdate(d):
                    frappe.throw(_("Ngày chi {0} trước ngày hóa đơn {1} ({2})").format(
                        frappe.format(self.payment_date, {"fieldtype": "Date"}), ref.purchase_invoice,
                        frappe.format(d, {"fieldtype": "Date"})))
        if flt(self.amount) <= 0:  # UX-D4-09 / D8-06: phiếu chi phải có số tiền dương
            frappe.throw(_("Số tiền chi phải lớn hơn 0"))
        if not req:
            if self.get("payment_method") == DEDUCT:  # UX-D9-02: khấu trừ tạm ứng chỉ lập từ đề nghị thanh toán
                frappe.throw(_("Hình thức \"Khấu trừ tạm ứng\" chỉ dùng cho phiếu lập từ đề nghị thanh toán có số khấu trừ đã duyệt."),
                             title=_("Không lập tay được"))
            return
        if self._is_advance():
            # UX-D9-01: phiếu chi tạm ứng không vượt số đề nghị còn được chi (phiếu này được miễn duyệt)
            adv, rtype = frappe.db.get_value("SC Payment Request", req, ["advance_amount", "request_type"])
            paid = flt(frappe.db.sql("""SELECT COALESCE(SUM(amount), 0) FROM `tabSC Payment Entry`
                WHERE sc_payment_request = %s AND docstatus = 1 AND name != %s""", (req, self.name or ""))[0][0])
            if flt(self.amount) > flt(adv) - paid + 0.5:
                frappe.throw(_("Chi tạm ứng {0} vượt số đề nghị {1} còn được chi {2}.").format(
                    _vnd(self.amount), req, _vnd(max(flt(adv) - paid, 0))), title=_("Vượt số đã duyệt"))
            if self.get("payment_method") == DEDUCT:
                frappe.throw(_("Phiếu chi tạm ứng không dùng hình thức Khấu trừ tạm ứng"))
            return
        rows = {r.purchase_invoice: r for r in frappe.get_all("SC Payment Request Invoice", filters={"parent": req},
                fields=["purchase_invoice", "amount_to_pay", "advance_deduct"])}
        deduct = self.get("payment_method") == DEDUCT
        for ref in self.references:
            r = rows.get(ref.purchase_invoice)
            if not r:
                frappe.throw(_("Hóa đơn {0} không có trong đề nghị thanh toán {1} — phiếu chi theo đề nghị chỉ chi các hóa đơn "
                               "đã được duyệt. Hóa đơn khác cần lập đề nghị thanh toán riêng.").format(ref.purchase_invoice, req),
                             title=_("Ngoài đề nghị thanh toán"))
            approved = flt(r.advance_deduct) if deduct else flt(r.amount_to_pay) - flt(r.advance_deduct)
            left = approved - _settled(req, ref.purchase_invoice, DEDUCT if deduct else "cash")
            if flt(ref.allocated_amount) > left + 0.5:
                frappe.throw(_("Hóa đơn {0}: chi {1} vượt số đề nghị {2} còn được chi {3}.").format(
                    ref.purchase_invoice, _vnd(ref.allocated_amount), req, _vnd(max(left, 0))),
                             title=_("Vượt số đã duyệt"))
        if abs(flt(self.amount) - flt(self.allocated_total)) > 0.5:
            frappe.throw(_("Số tiền chi {0} phải bằng tổng phân bổ cho các hóa đơn {1}.").format(
                _vnd(self.amount), _vnd(self.allocated_total)), title=_("Số tiền không khớp"))

    def _validate_references(self):
        """Verify mỗi PI thuộc đúng supplier + outstanding ≥ allocated + không hold."""
        # UX-V90-03: cùng một hóa đơn trên nhiều dòng từng lọt (mỗi dòng ≤ còn nợ nhưng tổng vượt → trả thừa)
        seen = {}
        for ref in self.references:
            if ref.purchase_invoice in seen:
                frappe.throw(_("Hóa đơn {0} có ở cả dòng {1} và dòng {2} — mỗi hóa đơn chỉ một dòng, gộp số tiền vào một dòng.").format(
                    ref.purchase_invoice, seen[ref.purchase_invoice], ref.idx), title=_("Trùng hóa đơn"))
            seen[ref.purchase_invoice] = ref.idx
        for ref in self.references:
            pi = frappe.db.get_value("SC Purchase Invoice", ref.purchase_invoice,
                                       ["supplier", "grand_total", "outstanding_amount",
                                        "docstatus", "payment_hold"], as_dict=True)
            if not pi or pi.docstatus != 1:
                frappe.throw(_("Hóa đơn mua {0} không tồn tại hoặc chưa ghi sổ").format(ref.purchase_invoice))
            if pi.supplier != self.supplier:
                frappe.throw(_("Hóa đơn mua {0} thuộc NCC khác: {1}").format(ref.purchase_invoice, pi.supplier))
            # UC-25 carry from UC-24: PI hold → block
            # UX-V50-01: cùng điều kiện với Lịch thanh toán / đề nghị thanh toán (giữ thanh toán, chênh lệch, thiếu chứng từ nhận hàng)
            from supplycore.utils.payment_request import blockers
            why = blockers(ref.purchase_invoice)
            if why and not self.get("is_return"):
                frappe.throw(_("Hóa đơn {0} chưa được chi: {1}.").format(ref.purchase_invoice, "; ".join(why)),
                             title=_("Chưa được thanh toán"))
            ref.invoice_total = flt(pi.grand_total)
            ref.outstanding_before = flt(pi.outstanding_amount)
            if flt(ref.allocated_amount) > flt(pi.outstanding_amount) + 0.01:
                frappe.throw(_("Dòng {0} – hóa đơn {1}: phân bổ {2} vượt số còn nợ {3}").format(
                    ref.idx, ref.purchase_invoice, _vnd(ref.allocated_amount), _vnd(pi.outstanding_amount)))
            ref.outstanding_after = flt(pi.outstanding_amount) - flt(ref.allocated_amount)
        # UX-D4-16 (UC-25 3a): chi một phần (không theo đề nghị thanh toán đã duyệt) phải ghi lý do
        if not self.get("is_return") and not self.get("sc_payment_request"):
            partial = [r for r in self.references if flt(r.allocated_amount) > 0
                       and flt(r.allocated_amount) < flt(r.outstanding_before) - 0.5]
            if partial and not (self.get("partial_reason") or "").strip():
                r = partial[0]
                frappe.throw(_("Hóa đơn {0} còn nợ {1}, phiếu chi chỉ trả {2} — chi một phần phải nhập Lý do thanh toán một phần.").format(
                    r.purchase_invoice, _vnd(r.outstanding_before), _vnd(r.allocated_amount)), title=_("Thiếu lý do"))

    def _lock_and_check_outstanding(self):
        """UX-V90-03: khóa hóa đơn lúc ghi sổ và so với số còn nợ mới nhất (hai phiếu chi ghi sổ cùng lúc)."""
        if self.get("is_return"):
            return
        for ref in self.references:
            row = frappe.db.sql("""SELECT outstanding_amount FROM `tabSC Purchase Invoice` WHERE name = %s FOR UPDATE""",
                                ref.purchase_invoice)
            left = flt(row[0][0]) if row else 0
            if flt(ref.allocated_amount) > left + 0.5:
                frappe.throw(_("Hóa đơn {0}: chi {1} vượt số còn nợ hiện tại {2} — có phiếu chi khác vừa ghi sổ.").format(
                    ref.purchase_invoice, _vnd(ref.allocated_amount), _vnd(max(left, 0))), title=_("Vượt số còn nợ"))

    def _check_bank_balance(self):
        """UC-25 ngoại lệ: msgprint warn nếu bank balance < amount (KHÔNG block)."""
        if self.payment_method not in BANK_METHODS:
            return
        acc = _resolve_account("1121")
        if not acc:
            return
        try:
            balance = flt(frappe.db.sql("""
                SELECT COALESCE(SUM(debit) - SUM(credit), 0)
                FROM `tabSC GL Entry`
                WHERE account = %s AND is_cancelled = 0
            """, acc)[0][0])
        except Exception:
            return
        if balance < flt(self.amount):
            frappe.msgprint(
                _("Số dư tài khoản {0} hiện là {1}, thấp hơn số tiền phiếu chi ({2}). "
                  "Vẫn ghi sổ được nhưng cần kiểm tra dòng tiền.").format(
                    acc,
                    _vnd(balance), _vnd(self.amount)),  # UX-V51-05
                title=_("Cảnh báo số dư"),  # UX-R3-G3-06: không để tiêu đề mặc định "Tin nhắn"
                indicator="orange", alert=True,
            )

    def _determine_approval_level(self):
        if self.approval_exempt():  # UX-V102-04: đã duyệt ở đề nghị thanh toán, không có cấp duyệt riêng
            self.approval_level = ""
            return
        threshold = _get_exec_threshold()
        # UX-V31-Q10: cùng cách cộng dồn với quy tắc duyệt (tổng một hóa đơn)
        self.approval_level = "Executive" if self.approval_routing_amount() >= threshold else "Manager"

    # ------------------------------------------------------------------
    def _post_gl_entries(self):
        """Dr 331 Phải trả NCC (per PI)
              Cr 1121 Tiền gửi NH (Bank Transfer) hoặc 1111 (Cash)
        """
        from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
        if self.payment_method == "Khấu trừ tạm ứng":  # F34-E2: bù trừ công nợ với khoản đã tạm ứng, không chi tiền
            return
        acc_payable = _resolve_account("331")
        # UX-V52-02: séc chi từ tài khoản ngân hàng → 1121 như chuyển khoản; chỉ tiền mặt ghi 1111
        acc_bank = _resolve_account("1121") if self.payment_method in BANK_METHODS else _resolve_account("1111")

        if not (acc_payable and acc_bank):
            frappe.msgprint(_("Chưa cấu hình SC GL Account 331 và 1111/1121 — bỏ qua GL post"),
                             indicator="orange", alert=True)
            return

        entries = []
        # Dr 331 — 1 entry per PI để tracking
        for ref in self.references:
            entries.append({
                "account": acc_payable, "debit": flt(ref.allocated_amount),
                "party_type": "SC Supplier", "party": self.supplier,
                "voucher_detail_no": ref.name,
                "remarks": f"PE {self.name} — clear PI {ref.purchase_invoice}",
            })
        if self._is_advance():  # F34-E2: tạm ứng → Dr 331 (trả trước người bán)
            entries.append({"account": acc_payable, "debit": flt(self.amount), "party_type": "SC Supplier", "party": self.supplier,
                            "remarks": f"PE {self.name} — tạm ứng theo {self.sc_payment_request}"})
        # Cr bank/cash — 1 entry tổng
        entries.append({
            "account": acc_bank, "credit": flt(self.amount),
            "remarks": f"PE {self.name} — chi qua {self.payment_method}",
        })
        SCGLEntry.post_journal(
            entries=entries,
            voucher_type="SC Payment Entry", voucher_no=self.name,
            posting_date=self.payment_date,
        )

    def _apply_debit_note_credits(self):
        """UX-V57-01 / HDND-XS-02: phiếu chi theo đề nghị → cấn trừ ĐÚNG các giấy báo nợ đã chọn trên dòng đề nghị (lịch thanh
        toán phân bổ theo hóa đơn gốc / cùng hợp đồng, hoặc kế toán chọn) vào đúng hóa đơn của dòng đó — không gom mọi giấy
        báo nợ đang mở của NCC. Đề nghị trả một phần mà không chọn giấy báo nợ thì không cấn gì. Chỉ là phân bổ trong TK 331,
        không sinh bút toán."""
        if not self.get("sc_payment_request"):
            return
        import json as _j
        from supplycore.utils.payment_request import parse_credits
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import update_outstanding
        req = frappe.get_doc("SC Payment Request", self.sc_payment_request)
        done = {}  # (hóa đơn, giấy báo nợ) đã cấn bởi phiếu chi khác của cùng đề nghị
        for raw in frappe.db.sql("""SELECT sc_credit_offsets FROM `tabSC Payment Entry` WHERE sc_payment_request = %s
                AND docstatus = 1 AND name != %s AND IFNULL(sc_credit_offsets, '') != ''""",
                                 (self.sc_payment_request, self.name), pluck=True) or []:
            for o in _j.loads(raw or "[]"):
                done[(o.get("inv"), o.get("dn"))] = done.get((o.get("inv"), o.get("dn")), 0) + flt(o.get("amt"))
        offsets = []
        for row in req.invoices or []:
            pairs = parse_credits(row.get("sc_debit_notes"))
            if not row.purchase_invoice or not pairs:
                continue
            # UX-R3-G3-02: chỉ cấn khi các phiếu chi của đề nghị đã chi đủ số đề nghị cho hóa đơn đó (vd phiếu khấu trừ tạm ứng
            # chạy trước phiếu chuyển khoản thì chưa cấn)
            paid_req = flt(frappe.db.sql("""SELECT COALESCE(SUM(r.allocated_amount), 0) FROM `tabSC Payment Reference` r
                JOIN `tabSC Payment Entry` p ON p.name = r.parent
                WHERE p.sc_payment_request = %s AND p.docstatus = 1 AND r.purchase_invoice = %s""",
                (self.sc_payment_request, row.purchase_invoice))[0][0])
            if paid_req < flt(row.amount_to_pay) - 0.5:
                continue
            out = flt(frappe.db.get_value("SC Purchase Invoice", row.purchase_invoice, "outstanding_amount"))
            for dn, amt in pairs:
                if out <= 0.5:
                    break
                dn_open = -flt(frappe.db.get_value("SC Purchase Invoice", dn, "outstanding_amount"))
                want = flt(amt) - done.get((row.purchase_invoice, dn), 0)
                take = min(out, dn_open, want)
                if take > 0.5:
                    offsets.append({"inv": row.purchase_invoice, "dn": dn, "amt": round(take)})
                    out -= take
        if offsets:
            self.db_set("sc_credit_offsets", _j.dumps(offsets), update_modified=False)
            for name in {o["inv"] for o in offsets} | {o["dn"] for o in offsets}:
                update_outstanding(name)

    def _update_invoices(self):
        from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import update_outstanding
        for ref in self.references:
            update_outstanding(ref.purchase_invoice)


def _get_exec_threshold() -> float:
    try:
        v = frappe.db.get_single_value("SupplyCore Settings", "po_approval_threshold")
        return flt(v) if v else EXEC_THRESHOLD_DEFAULT
    except Exception:
        return EXEC_THRESHOLD_DEFAULT


def _resolve_account(code: str) -> str:
    return frappe.db.get_value("SC GL Account", code, "name") or \
           frappe.db.get_value("SC GL Account", {"account_code": code}, "name")


@frappe.whitelist()
def auto_load_outstanding_invoices(supplier: str, limit: int = 50) -> list:
    """UC-25 step 2: list PI outstanding của supplier (sorted by due_date ASC).
    Loại bỏ PI có payment_hold=1."""
    from supplycore.utils.guards import require as _guard, PAYMENT as _G
    _guard(_G, _("hóa đơn còn nợ"))  # UX-D11-03
    rows = frappe.db.sql("""
        SELECT name, supplier_invoice_no, invoice_date, due_date,
               grand_total, paid_amount, outstanding_amount,
               three_way_match_status, payment_hold
        FROM `tabSC Purchase Invoice`
        WHERE supplier = %s
          AND docstatus = 1
          AND outstanding_amount > 0
          AND COALESCE(payment_hold, 0) = 0
        ORDER BY due_date ASC LIMIT %s
    """, (supplier, int(limit)), as_dict=True)
    return rows
