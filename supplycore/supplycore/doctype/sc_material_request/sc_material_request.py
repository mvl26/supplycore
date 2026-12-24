import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate


class SCMaterialRequest(Document):

    def _validate_links(self):
        # UX-R7-G1-03: v16 kiểm link trước before_validate → báo câu riêng về mã vật tư sai trước câu lõi
        from supplycore.utils.item_master import check_item_links
        check_item_links(self)
        super()._validate_links()


    def before_validate(self):
        # UX-M23-L1: mã vật tư không tồn tại → báo rõ trước khi kiểm quy đổi ĐVT (hook item_master.set_stock_qty chạy sau)
        for r in self.items or []:
            if r.item and not frappe.db.exists("SC Item", r.item):
                frappe.throw(_("Dòng {0}: vật tư {1} không tồn tại trong danh mục").format(r.idx, r.item), title=_("Sai mã vật tư"))

    def validate(self):
        from supplycore.utils.stock_count import check_doc_qty_max
        check_doc_qty_max(self)  # UX-R8-G2-03: SL quá lớn → câu tiếng Việt, không lỗi tràn cột 500
        # L10: luôn ghi nhận người yêu cầu (mặc định = người tạo) để panel duyệt
        # không bị trống "Bối cảnh".
        if not self.requested_by:
            self.requested_by = self.owner or frappe.session.user
        total_qty = 0
        total = 0
        for r in self.items:
            if flt(r.qty) <= 0:
                frappe.throw(_("Số lượng phải lớn hơn 0 (vật tư {0})").format(r.item))
            if flt(r.estimated_unit_cost) < 0:  # UX-M23-L2
                frappe.throw(_("Dòng {0} ({1}): đơn giá ước tính không được âm").format(r.idx, r.item_name or r.item),
                             title=_("Đơn giá không hợp lệ"))
            if r.framework_contract and self.docstatus == 0:  # UX-M23-08: chỉ lấy giá từ HĐ khung đang hiệu lực
                self._check_fc_effective(r)
            if r.framework_contract:
                fc_price = self._get_fc_price(r.framework_contract, r.item)
                if fc_price > 0:
                    r.estimated_unit_cost = fc_price
            self._fill_fc_row(r)  # F39: dòng hợp đồng của mã cỡ + "Còn lại chung"
            r.estimated_amount = flt(r.qty) * flt(r.estimated_unit_cost)
            total_qty += flt(r.qty)
            total += flt(r.estimated_amount)
        self.total_qty = total_qty
        self.total_estimated_cost = total

        if self.schedule_date and self.transaction_date:
            if getdate(self.schedule_date) < getdate(self.transaction_date):
                frappe.throw(_("Ngày cần hàng ({0}) không được trước ngày đề nghị ({1}). (Mã: SC-E-DATE)").format(  # UX-R11-G1-04
                    frappe.utils.formatdate(self.schedule_date, "dd/MM/yyyy"), frappe.utils.formatdate(self.transaction_date, "dd/MM/yyyy")))
        self._sync_line_dates()
        if self.request_type in ("Purchase", "Urgent") and getattr(frappe.local, "request", None) \
                and not self.flags.sc_from_alert:  # UX-R6-R6-G4-02: yêu cầu vật tư lập ngầm từ cảnh báo — người dùng không thấy
            gaps = self._price_gaps()
            if gaps:
                frappe.msgprint(_("Trước khi trình duyệt cần bổ sung: {0}").format("; ".join(gaps)),
                                title=_("Thiếu đơn giá ước tính"), indicator="orange", alert=True)

        if self.request_type in ("Purchase", "Urgent"):
            self._validate_suppliers()

        if self.docstatus == 0:
            # UX-R7-G4-05: nháp luôn là Nháp (kể cả đã đặt bằng đơn mua khẩn — ghi nhận ở Ghi chú; before_submit chặn trình trùng)
            self.status = "Draft"

    def _sync_line_dates(self):
        """UX-V20-07: Ngày cần từng dòng theo đầu phiếu (dòng trống, hoặc dòng đang bằng ngày cũ của đầu phiếu);
        ngày dòng không được trước ngày yêu cầu."""
        before = self.get_doc_before_save() if not self.is_new() else None
        old_head = getdate(before.schedule_date) if before and before.schedule_date else None
        for r in self.items:
            if self.schedule_date and (not r.schedule_date or (old_head and getdate(r.schedule_date) == old_head)):
                r.schedule_date = self.schedule_date
            if r.schedule_date and self.transaction_date and getdate(r.schedule_date) < getdate(self.transaction_date):
                frappe.throw(_("Dòng {0} ({1}): Ngày cần {2} trước ngày yêu cầu {3}.").format(
                    r.idx, r.item_name or r.item, frappe.format(r.schedule_date, {"fieldtype": "Date"}),
                    frappe.format(self.transaction_date, {"fieldtype": "Date"})), title=_("Ngày cần không hợp lệ"))

    def before_approval_start(self):
        self._recheck_fc()  # UX-RT-G1-08

    def before_approval_step(self, step=None):
        # UX-R2-G1-08: yêu cầu vật tư đã ghi sổ lúc trình — kiểm lại HĐ khung theo ngày duyệt ở mỗi lượt duyệt
        self._recheck_fc(on_date=frappe.utils.today())

    def approval_warnings(self):
        """UX-R2-G1-08: người duyệt thấy ngay HĐ khung đã hết hiệu lực trước khi bấm Duyệt."""
        out = []
        for r in self.items:
            if not r.framework_contract:
                continue
            try:
                self._check_fc_effective(r, on_date=frappe.utils.today())
            except frappe.ValidationError as e:
                frappe.clear_last_message()
                out.append(str(e))
        return out

    def _recheck_fc(self, on_date=None):
        """UX-RT-G1-08: HĐ khung có thể hết hiệu lực sau khi lập — kiểm lại khi trình và khi duyệt xong."""
        for r in self.items:
            if r.framework_contract:
                self._check_fc_effective(r, on_date=on_date)

    def _linked_pos(self):
        if self.is_new():
            return []
        return sorted({r[0] for r in frappe.db.sql("""SELECT DISTINCT l.parent FROM `tabSC PO Request Link` l
            JOIN `tabSC Purchase Order` po ON po.name = l.parent WHERE l.material_request = %s AND po.docstatus < 2""", self.name)})

    def before_submit(self):
        pos = self._linked_pos()
        if pos:  # UX-R6-R6-G4-02: đã đặt hàng bằng đơn mua khẩn — trình duyệt lại sẽ thành đặt trùng
            frappe.throw(_("Yêu cầu vật tư đã được đặt hàng bằng đơn mua {0} — không cần trình duyệt.").format(", ".join(pos)),
                         title=_("Đã đặt hàng"))
        self._recheck_fc()  # UX-RT-G1-08
        """QAv3-BUG-M2-06: Block submit MR có total_estimated_cost <= 0.

        MR loại Purchase / Urgent phải có giá trị ước tính > 0 — không
        chấp nhận duyệt MR 'không có cơ sở giá'. Material Transfer Request
        nội bộ không cần price → exempt.
        """
        if self.request_type in ("Purchase", "Urgent"):
            gaps = self._price_gaps()
            if gaps or flt(self.total_estimated_cost) <= 0:
                frappe.throw(_("Chưa trình được — {0}").format("; ".join(gaps) or _("tổng ước tính bằng 0")),
                             title=_("Thiếu đơn giá ước tính"))

    def _price_gaps(self):
        """UX-V23-04: dòng chưa có giá — nêu đúng dòng và cách bổ sung."""
        return [_("Dòng {0} ({1}): nhập Đơn giá ước tính hoặc chọn hợp đồng khung").format(r.idx, r.item_name or r.item)
                for r in self.items if flt(r.estimated_unit_cost) <= 0]

    def on_submit(self):
        """UC-07: submit → Pending (chờ duyệt). KHÔNG auto-approve."""
        from supplycore.utils import approval

        self.db_set("status", "Pending")
        # F03: trình duyệt theo SC Approval Rule. Không có quy tắc khớp → duyệt ngay (E1).
        # Thông báo người duyệt do bộ máy duyệt gửi (thay _notify_managers).
        approval.start(self)

    def before_cancel(self):
        # UX-V39-02: còn đơn mua (nháp / đã phát hành) lập từ đề nghị này → xử lý đơn mua trước
        pos = set(frappe.get_all("SC Purchase Order", filters={"material_request": self.name, "docstatus": ["<", 2]}, pluck="name"))
        pos |= {r[0] for r in frappe.db.sql("""SELECT DISTINCT l.parent FROM `tabSC PO Request Link` l
            JOIN `tabSC Purchase Order` po ON po.name = l.parent WHERE l.material_request = %s AND po.docstatus < 2""", self.name)}
        if pos:
            frappe.throw(_("Yêu cầu vật tư đã có đơn mua {0} — xóa đơn mua nháp (hoặc hủy đơn đã phát hành) trước.").format(
                ", ".join(sorted(pos))), title=_("Không hủy được"))

    def on_cancel(self):
        self.db_set("status", "Cancelled")

    @frappe.whitelist()
    def approve(self, comment: str = None):
        from supplycore.utils import approval

        if self.docstatus != 1:
            frappe.throw(_("Phải trình yêu cầu vật tư trước khi duyệt"))
        status = approval.approve(self, comment)
        return {"status": self.status, "approval_status": status}

    @frappe.whitelist()
    def reject(self, reason: str = None):
        from supplycore.utils import approval

        if not reason or not str(reason).strip():
            frappe.throw(_("Nhập lý do từ chối. (Mã: SC-E-REJECT-REASON)"))  # UX-R11-G1-04
        if self.docstatus != 1:
            frappe.throw(_("Phải trình yêu cầu vật tư trước khi từ chối"))
        approval.reject(self, reason)
        return {"status": self.status, "approval_status": self.approval_status}

    # F03 hooks — bộ máy duyệt gọi khi kết thúc
    def on_approval_complete(self):
        self.db_set("status", "Approved")

    def on_approval_rejected(self, reason=None):
        self.db_set({"status": "Rejected", "rejection_reason": reason})

    @frappe.whitelist()
    def get_po_suggestion(self):
        from supplycore.m2_planning.api.po_suggest import suggest_po_from_mr
        return suggest_po_from_mr(self.name, auto_create=0)

    @frappe.whitelist()
    def create_purchase_orders(self):
        if self.status != "Approved":
            frappe.throw(_(  # UX-R11-G1-04
                "Yêu cầu vật tư phải được duyệt trước khi lập đơn mua (trạng thái hiện tại: {0}). (Mã: SC-E-MR-NOT-APPROVED)"
            ).format(_(self.status or "Draft")))
        from supplycore.m2_planning.api.po_suggest import suggest_po_from_mr
        return suggest_po_from_mr(self.name, auto_create=1)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _get_fc_price(fc_name: str, item_code: str) -> float:
        from supplycore.utils.contract_rows import find_row  # F39: mã cỡ lấy giá của dòng hợp đồng chứa nó
        fi = find_row(fc_name, item_code)
        return flt(frappe.db.get_value("FC Item", fi, "unit_price")) if fi else 0.0

    def _fill_fc_row(self, r):
        """F39: dòng hợp đồng chứa mã (hợp đồng đã chọn, hoặc hợp đồng hiệu lực hết hạn sớm nhất), cỡ, "Còn lại chung"."""
        if not r.meta.has_field("sc_fc_item") or not r.item:
            return
        from supplycore.utils.contract_rows import find_row, resolve_fc_row, size_label
        fi = find_row(r.framework_contract, r.item) if r.framework_contract else \
            resolve_fc_row(r.item, on_date=self.transaction_date, need_left=False)
        r.sc_fc_item = fi
        r.sc_fc_remaining = flt(frappe.db.get_value("FC Item", fi, "remaining_qty")) if fi else None
        r.sc_size_label = size_label(fi, r.item) if fi else None

    def _check_fc_effective(self, r, on_date=None):
        fc = frappe.db.get_value("Framework Contract", r.framework_contract,
                                 ["docstatus", "status", "valid_from", "valid_to"], as_dict=True)
        if not fc:
            frappe.throw(_("Dòng {0}: hợp đồng khung {1} không tồn tại").format(r.idx, r.framework_contract))
        on = getdate(on_date or self.transaction_date or frappe.utils.today())
        why = None
        if fc.docstatus != 1:
            why = _("chưa ký / chưa duyệt")
        elif fc.status not in ("Active",):
            why = _("đang ở trạng thái {0}").format(_(fc.status))
        elif fc.valid_from and on < getdate(fc.valid_from):
            why = _("chưa tới ngày hiệu lực {0}").format(frappe.format(fc.valid_from, {"fieldtype": "Date"}))
        elif fc.valid_to and on > getdate(fc.valid_to):
            why = _("đã hết hạn {0}").format(frappe.format(fc.valid_to, {"fieldtype": "Date"}))
        from supplycore.utils.contract_rows import find_row
        if not why and r.item and not find_row(r.framework_contract, r.item):  # F39: mã gốc hoặc mã cỡ
            why = _("không có vật tư này")  # UX-RT-G1-08
        if why:
            frappe.throw(_("Dòng {0} ({1}): hợp đồng khung {2} {3} — bỏ chọn hợp đồng hoặc chọn hợp đồng đang hiệu lực.").format(
                r.idx, r.item_name or r.item, r.framework_contract, why), title=_("Hợp đồng chưa hiệu lực"))

    def _validate_suppliers(self):
        for r in self.items:
            if not self._item_has_supplier(r.item):
                frappe.throw(_(  # UX-R11-G1-04
                    "Vật tư {0} chưa có nhà cung cấp — cấu hình nhà cung cấp trước khi yêu cầu vật tư. (Mã: SC-E-NO-SUPPLIER)"
                ).format(r.item))

    @staticmethod
    def _item_has_supplier(item_code: str) -> bool:
        if frappe.db.get_value("SC Item", item_code, "default_supplier"):
            return True
        from supplycore.utils.contract_rows import contract_rows_for_item
        fc_exists = contract_rows_for_item(item_code, check_dates=False)  # F39: kể cả mã cỡ
        if fc_exists:
            return True
        item_group = frappe.db.get_value("SC Item", item_code, "item_group")
        if item_group:
            sg = frappe.db.sql("""
                SELECT 1 FROM `tabSC Supplier Item Group` sg
                JOIN `tabSC Supplier` s ON s.name = sg.parent
                WHERE sg.item_group = %s AND s.disabled = 0
                  AND (s.blacklist_flag = 0 OR s.blacklist_flag IS NULL)
                LIMIT 1
            """, item_group)
            if sg:
                return True
        return False

    def _notify_managers(self):
        recipients = self._get_recipients_by_role("SupplyCore Manager")
        if not recipients:
            return
        try:
            frappe.sendmail(
                recipients=recipients,
                subject=f"[SupplyCore] MR {self.name} chờ duyệt",
                message=(f"<p>MR <a href='/app/sc-material-request/{self.name}'>{self.name}</a> "
                         f"({self.request_type}) chờ phê duyệt.</p>"
                         f"<p>Tổng: {frappe.format(self.total_estimated_cost, {'fieldtype':'Currency'})}</p>"),
                delayed=True,
            )
        except Exception as e:
            frappe.log_error(message=str(e)[:1000], title="UC-07 _notify_managers")

    def _notify_owner(self, status: str, reason: str = None):
        if not self.owner or self.owner in ("Administrator", "Guest"):
            return
        body = f"<p>MR <a href='/app/sc-material-request/{self.name}'>{self.name}</a> đã được <b>{status}</b>.</p>"
        if reason:
            body += f"<p><b>Lý do:</b> {frappe.utils.escape_html(reason)}</p>"
        try:
            frappe.sendmail(
                recipients=[self.owner],
                subject=f"[SupplyCore] MR {self.name} {status}",
                message=body,
                delayed=True,
            )
        except Exception as e:
            frappe.log_error(message=str(e)[:1000], title="UC-07 _notify_owner")

    @staticmethod
    def _get_recipients_by_role(role: str) -> list:
        return frappe.db.sql_list("""
            SELECT DISTINCT u.email FROM `tabUser` u
            JOIN `tabHas Role` r ON r.parent = u.name
            WHERE r.role = %s AND u.enabled = 1 AND u.email IS NOT NULL AND u.email != ''
        """, role) or []


class SCMaterialRequestItem(Document):
    pass
