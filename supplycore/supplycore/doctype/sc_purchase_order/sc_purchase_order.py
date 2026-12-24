"""SC Purchase Order — UC-08: 2-tier approval + email NCC + price variance."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, today, now, getdate, formatdate


PO_ACK_SYSTEM_FIELDS = ("sc_ack_token", "sc_ack_token_expires", "sc_supplier_ack", "sc_ack_on", "sc_ack_source")


class SCPurchaseOrder(Document):

    def _validate_links(self):
        # UX-R7-G1-03: v16 kiểm link trước before_validate → báo câu riêng về mã vật tư sai trước câu lõi
        from supplycore.utils.item_master import check_item_links
        check_item_links(self)
        super()._validate_links()

    def before_update_after_submit(self):
        """UX-D12-04: PO đã duyệt — xác nhận NCC / SL xác nhận / SL đóng chỉ đổi qua cổng NCC và nút Đóng dòng,
        không sửa thẳng qua API; SL xác nhận, SL đóng không vượt SL đặt."""
        from supplycore.utils.approval import _direct_api_save
        from supplycore.utils.guards import protect_system_fields
        # UX-V31-D17-02: token link NCC + kết quả xác nhận chỉ do hệ thống ghi (send_po / apply_ack dùng db_set) —
        # chặn mọi đường lưu của người dùng (REST, frappe.client, save_doc của giao diện)
        protect_system_fields(self, PO_ACK_SYSTEM_FIELDS)
        before = self.get_doc_before_save()
        if before and _direct_api_save():
            _n = lambda v: None if v in (None, "", 0, 0.0) else str(v)
            # UX-R2-G4 D12-04: báo lỗi rõ thay vì lặng lẽ bỏ qua (API trả 200 khiến người gọi tưởng đã lưu)
            changed = [f for f in ("sc_supplier_ack", "sc_ack_on", "sc_ack_source", "sc_promised_date", "sc_ack_note", "sc_ack_token",
                                   "sc_ack_token_expires") if _n(self.get(f)) != _n(before.get(f))]
            old = {r.name: r for r in before.items}
            for r in self.items:
                o = old.get(r.name)
                if o:
                    changed += [f"dòng {r.idx}: {f}" for f in ("sc_confirmed_qty", "sc_promised_date", "sc_closed_qty")
                                if _n(r.get(f)) != _n(o.get(f))]
            if changed:
                frappe.throw(_("Đơn mua đã duyệt: không sửa trực tiếp {0} — xác nhận NCC qua cổng NCC, đóng dòng bằng nút Đóng dòng.")
                             .format(", ".join(changed)), frappe.PermissionError)
        for r in self.items:
            for f, label in (("sc_confirmed_qty", _("SL xác nhận")), ("sc_closed_qty", _("SL đóng"))):
                v = r.get(f) or 0
                if v < 0 or v > (r.qty or 0) + 1e-6:
                    frappe.throw(_("Dòng {0}: {1} {2} phải trong 0 – {3}").format(r.idx, label, v, r.qty))


    def validate(self):
        from supplycore.utils.stock_count import check_doc_qty_max
        check_doc_qty_max(self)  # UX-R8-G2-03: SL quá lớn → câu tiếng Việt, không lỗi tràn cột 500
        if self.is_new() or self.docstatus == 0:
            from supplycore.utils.guards import protect_system_fields
            protect_system_fields(self, PO_ACK_SYSTEM_FIELDS)  # UX-V31-D17-02: bản sao / sửa đổi không mang token cũ
        self._compute_totals()
        self._validate_line_quantities()
        self._validate_delivery_date()
        self._validate_supplier()
        self._check_price_variance()
        self._validate_against_framework_contract()
        if self.docstatus == 0:
            if not self.approval_stage:
                self.approval_stage = "Draft"
            self.status = "Draft"

    # UX-V10-01: giấy tờ NCC kiểm ngay khi trình duyệt và hiện trong khung Phê duyệt cho người duyệt
    def before_approval_start(self):
        from supplycore.utils.supplier_docs import check_po_before_approval
        from supplycore.utils.po_source import before_submit_po
        from supplycore.utils.supplier_onboarding import assert_not_blacklisted
        assert_not_blacklisted(self)  # UX-D6-02: NCC danh sách đen chặn khi trình duyệt (trước chỉ cảnh báo)
        self._validate_rates_before_submit()  # UX-M23-09: dòng đơn giá 0 chặn ngay khi trình duyệt
        before_submit_po(self)  # UX-V38-03: dòng thiếu nguồn chặn ngay khi trình, không đợi duyệt xong mới báo
        from supplycore.utils.po_source import check_rows
        check_rows(self)  # F39 NT-04/05: tổng mọi cỡ của dòng hợp đồng ≤ còn lại chung (khóa dòng hợp đồng)
        self._lock_and_check_fc()  # UX-V91-02: HĐ khung hết trần → chặn ngay khi trình, không đợi duyệt xong
        check_po_before_approval(self)

    def approval_warnings(self):
        from supplycore.utils.supplier_docs import po_doc_warning
        _hard, msg = po_doc_warning(self)
        out = [msg] if msg else []
        # UX-V91-02: người duyệt thấy trước khi đơn vượt trần HĐ khung
        try:
            self._lock_and_check_fc(lock=False)
        except frappe.ValidationError as e:
            frappe.clear_last_message()
            out.append(str(e))
        return out

    def before_submit(self):
        self._validate_rates_before_submit()
        from supplycore.utils.po_source import check_rows
        check_rows(self)  # F39 NT-05: kiểm lại khi phát hành — khóa dòng hợp đồng, đọc SL đã đặt có khóa
        self._lock_and_check_fc()  # UX-V90-02
        # F03-BR01: điều kiện "đã duyệt" kiểm ở supplycore.utils.approval.before_submit (doc_events)
        from supplycore.utils.po_dispatch import recipients
        supplier_email = recipients(self.supplier)  # F19: email nhận đơn, hoặc email chung
        if not supplier_email:
            frappe.throw(_(  # UX-R11-G1-04: câu tiếng Việt, mã lỗi để cuối
                "Nhà cung cấp {0} chưa có email nhận đơn — chưa gửi đơn mua được. Bổ sung email ở danh mục nhà cung cấp. (Mã: SC-E-PO-NO-SUPPLIER-EMAIL)"
            ).format(self.supplier))

    def on_submit(self):
        self.db_set("status", "Approved")
        self._update_framework_contract()
        # F19: gửi PF-05 + link xác nhận; lỗi gửi → giữ Đã duyệt chưa gửi (E4)
        from supplycore.utils.po_dispatch import send_po, _alert
        # UX-V78-02: máy chưa cấu hình email gửi đi → không thử gửi rồi báo "Nghiêm trọng"; giữ Đã duyệt — chưa gửi NCC
        # và nhắc rõ cách xử lý (cấu hình email rồi bấm Gửi đơn cho NCC, hoặc gửi đơn in cho NCC)
        if not frappe.db.exists("Email Account", {"enable_outgoing": 1}):
            _alert("po_send_failed", self, _("Đơn {0} chưa gửi NCC: chưa cấu hình email gửi đi — in đơn gửi NCC hoặc cấu hình email rồi bấm Gửi").format(self.name),
                   "Warning")
            return
        try:
            send_po(self)
        except Exception:
            frappe.log_error(title="F19 gửi đơn", message=frappe.get_traceback())
            _alert("po_send_failed", self, _("Gửi email đơn {0} cho NCC thất bại — kiểm tra email rồi bấm Gửi lại").format(self.name),
                   "Critical")

    @frappe.whitelist()
    def resend_to_supplier(self):
        from supplycore.utils.po_dispatch import resend
        return resend(self)

    @frappe.whitelist()
    def record_supplier_ack(self, lines=None, source=None, note=None, promised_date=None, **kwargs):
        from supplycore.utils.guards import need_create, need_write  # UX-R4-G4: kiểm quyền ngay trong hàm
        need_write(self, _("đơn mua"))
        from supplycore.utils.po_dispatch import record_ack
        if not lines and any(k.startswith("q_") for k in kwargs):
            # HDND-XS-07: hộp thoại "NCC xác nhận theo dòng" — q_<STT dòng> = SL NCC xác nhận (trống = đủ theo đơn),
            # d_<STT dòng> = ngày hẹn giao của dòng (trống = ngày hẹn chung / ngày giao của dòng)
            lines = {}
            for r in self.items:
                q = kwargs.get(f"q_{r.idx}")
                q = r.qty if q in (None, "") else flt(q)
                d = kwargs.get(f"d_{r.idx}") or promised_date or r.schedule_date or self.schedule_date
                lines[r.name] = {"confirmed_qty": q, "promised_date": d}
        if not lines:  # nhập nhanh: NCC xác nhận đủ theo đơn
            lines = {r.name: {"confirmed_qty": r.qty, "promised_date": r.schedule_date or self.schedule_date} for r in self.items}
        return record_ack(self, lines, source, note)

    @frappe.whitelist()
    def close_remaining(self, reason=None):
        from supplycore.utils.po_dispatch import close_remaining
        return close_remaining(self, reason)

    def on_cancel(self):
        self.db_set("status", "Cancelled")
        self._update_framework_contract()

    # ------------------------------------------------------------------
    # Workflow methods
    # ------------------------------------------------------------------
    # F03: các hàm cũ giữ tên (SPA cũ, test, API ngoài) — chuyển sang bộ máy duyệt dùng chung.
    @frappe.whitelist()
    def submit_for_review(self):
        from supplycore.utils import approval

        status = approval.start(self)
        return {"stage": self.approval_stage, "approval_status": status}

    @frappe.whitelist()
    def approve_as_manager(self, comment: str = None):
        return self._approve(comment)

    @frappe.whitelist()
    def approve_as_executive(self, comment: str = None):
        return self._approve(comment)

    def _approve(self, comment=None):
        from supplycore.utils import approval

        status = approval.approve(self, comment)
        return {"stage": self.approval_stage, "approval_status": status, "comment": comment}

    @frappe.whitelist()
    def reject(self, reason: str = None):
        from supplycore.utils import approval

        if not reason or not str(reason).strip():
            frappe.throw(_("Nhập lý do từ chối. (Mã: SC-E-REJECT-REASON)"))  # UX-R11-G1-04
        approval.reject(self, reason)
        return {"stage": self.approval_stage, "approval_status": self.approval_status}

    # ------------------------------------------------------------------
    # Existing logic (preserved)
    # ------------------------------------------------------------------
    def _compute_totals(self):
        total_qty = 0
        total = 0
        for r in self.items:
            r.amount = flt(r.qty) * flt(r.rate)
            total_qty += flt(r.qty)
            total += flt(r.amount)
        self.total_qty = total_qty
        self.grand_total = total

    def _validate_line_quantities(self):
        """T12: SL phải > 0 ở mọi lần lưu (kể cả Draft) — tránh lưu im lặng
        với SL = 0 / âm. Đơn giá > 0 kiểm ở before_submit (cho phép Draft tạo
        sẵn để điền giá sau, vd auto-PO từ Alert)."""
        for r in self.items:
            if flt(r.qty) <= 0:
                frappe.throw(_(  # UX-R11-G1-04
                    "Dòng {0}, vật tư {1}: số lượng phải lớn hơn 0 (không nhận 0 hoặc số âm). (Mã: SC-E-QTY)"
                ).format(r.idx, r.item or "—"), title=_("Số lượng chưa hợp lệ"))

    def _validate_rates_before_submit(self):
        """T12: không cho chốt/gửi PO với đơn giá ≤ 0."""
        for r in self.items:
            if flt(r.rate) <= 0:
                # UX-R9-G1: không dùng ký tự ">" (bị escape thành "&gt;" trong câu báo)
                frappe.throw(_(  # UX-R11-G1-04: câu tiếng Việt, mã lỗi để cuối
                    "Dòng {0}, vật tư {1}: đơn giá phải lớn hơn 0 trước khi gửi đơn mua. (Mã: SC-E-RATE)"
                ).format(r.idx, r.item or "—"), title=_("Đơn giá chưa hợp lệ"))

    def _validate_delivery_date(self):
        """L13: ngày giao yêu cầu không được trước ngày tạo PO."""
        if self.schedule_date and self.transaction_date:
            if getdate(self.schedule_date) < getdate(self.transaction_date):
                frappe.throw(_(  # UX-R11-G1-04: dd/mm/yyyy, mã lỗi để cuối
                    "Ngày giao yêu cầu ({0}) không được trước ngày đặt hàng ({1}). (Mã: SC-E030)"
                ).format(formatdate(self.schedule_date, "dd/MM/yyyy"), formatdate(self.transaction_date, "dd/MM/yyyy")),
                    title=_("Ngày giao chưa hợp lệ"))

    def _validate_supplier(self):
        from supplycore.utils.validators import validate_supplier
        s = validate_supplier(self.supplier)
        if s and s.blacklist_flag and self.docstatus == 0:
            frappe.msgprint(_("⚠ NCC này trong danh sách đen — cần Giám đốc cho phép trên hợp đồng khung trước khi trình"),
                             indicator="orange", alert=True)

    def _validate_against_framework_contract(self):
        if not self.framework_contract:
            return
        if any(r.get("sc_source_type") for r in self.items):
            return  # F17: kiểm soát theo từng dòng nguồn (supplycore.utils.po_source.validate_po)
        fc = frappe.db.get_value("Framework Contract", self.framework_contract,
                                  ["docstatus", "status", "remaining_value", "valid_to", "supplier"], as_dict=True)
        if not fc:
            return
        if fc.docstatus != 1 or fc.status != "Active":
            from supplycore.utils.po_source import fc_inactive_reason  # HDND-B-07: nói rõ hết hạn / thanh lý
            why = fc_inactive_reason(self.framework_contract, self.transaction_date)
            frappe.throw((why[:1].upper() + why[1:]) if why else _("HĐK {0} không Active").format(self.framework_contract),
                         title="SC-E002 FC_INACTIVE")
        # L12: NCC của PO phải trùng NCC đã ký trên HĐ khung
        if fc.supplier and self.supplier and self.supplier != fc.supplier:
            frappe.throw(_(  # UX-R11-G1-04
                "Nhà cung cấp của đơn mua ({0}) khác nhà cung cấp của hợp đồng khung ({1}) — đơn theo hợp đồng phải đặt đúng nhà cung cấp đã ký. (Mã: SC-E027)"
            ).format(self.supplier, fc.supplier), title=_("Sai nhà cung cấp"))
        # L12 + L14: chỉ cho đặt vật tư trong HĐK và SL không vượt phần còn lại
        # F39: mã cỡ thuộc dòng hợp đồng; SL gộp theo dòng (mọi cỡ dùng chung khối lượng)
        from supplycore.utils.contract_rows import find_row
        row_of = {}
        for r in self.items:
            row_of[r.item] = row_of.get(r.item) or find_row(self.framework_contract, r.item)
            if not row_of[r.item]:
                frappe.throw(_(  # UX-R11-G1-04
                    "Vật tư {0} không có trong hợp đồng khung {1} — đơn theo hợp đồng chỉ đặt vật tư đã ký. (Mã: SC-E028)"
                ).format(r.item, self.framework_contract), title=_("Vật tư ngoài hợp đồng"))
        # L14: gộp SL theo dòng HĐK trong PO rồi so với remaining_qty của dòng
        po_qty = {}
        for r in self.items:
            po_qty[row_of[r.item]] = po_qty.get(row_of[r.item], 0) + flt(r.qty)
        for fc_item, qty in po_qty.items():
            item_code, remaining = frappe.db.get_value("FC Item", fc_item, ["item_code", "remaining_qty"])
            remaining = flt(remaining)
            if qty > remaining:
                from supplycore.utils.stock_levels import fmt_qty
                frappe.throw(_(  # UX-R11-G1-04: số dạng #.###, mã lỗi để cuối
                    "Vật tư {0} đặt {1} vượt số lượng còn lại của HĐ khung ({2}). (Mã: SC-E029)"
                ).format(item_code, fmt_qty(qty), fmt_qty(remaining)), title=_("Vượt số lượng hợp đồng"))
        # FC-OPT-ADD: phần đặt trên dòng thêm theo phụ lục không so với hạn mức giá trị gốc
        from supplycore.utils.po_source import added_rows
        po_base = self._base_part(added_rows(self.framework_contract), lambda r: row_of.get(r.item))
        if po_base > flt(fc.remaining_value):
            frappe.throw(_("Tổng đơn mua ({0}) vượt giá trị còn lại của hợp đồng khung ({1})").format(
                frappe.format(po_base, {"fieldtype": "Currency"}),
                frappe.format(fc.remaining_value, {"fieldtype": "Currency"})),
                title="SC-E002 FC_EXCEEDED")

    def _base_part(self, extra, row_key):
        """FC-OPT-ADD: phần giá trị đơn (theo tổng đơn) thuộc các dòng hợp đồng gốc — bỏ dòng thêm theo phụ lục."""
        if not extra:
            return flt(self.grand_total)
        amt_all = sum(flt(r.amount) for r in self.items)
        amt_base = sum(flt(r.amount) for r in self.items if row_key(r) not in extra)
        return flt(self.grand_total) * amt_base / amt_all if amt_all else flt(self.grand_total)

    def _lock_and_check_fc(self, lock=True):
        """UX-V90-02: hai đơn duyệt cùng lúc từng cùng lọt trần HĐ khung (mỗi đơn đọc "còn lại" trước khi đơn kia ghi).
        Khóa dòng HĐ khung rồi tính lại đã dùng từ dữ liệu đã ghi (đọc có khóa), không tin số remaining lưu sẵn."""
        fc = self.framework_contract
        if not fc:
            return
        if lock:
            frappe.db.sql("SELECT name FROM `tabFramework Contract` WHERE name = %s FOR UPDATE", fc)
        cond = """po.docstatus = 1 AND po.name != %(me)s AND (poi.sc_framework_contract = %(fc)s
                  OR (IFNULL(poi.sc_fc_item, '') = '' AND po.framework_contract = %(fc)s))"""
        args = {"fc": fc, "me": self.name or ""}
        # HDND-B-01 / NT-14: đã dùng quy theo giá hiện hành của dòng (cùng cơ sở với total_value sau phụ lục đổi giá)
        from supplycore.utils.po_source import used_at_current_price
        # UX-R11-G1-01: total_value = đã đặt theo giá đã đặt + còn lại × giá mới → so với đã dùng theo giá lúc đặt
        used_val = used_at_current_price(fc, self.name, lock=True)[1]
        # F39: SL đã đặt gộp theo dòng hợp đồng (dòng PO trỏ sc_fc_item; PO cũ: tìm dòng theo mã gốc / mã cỡ)
        from supplycore.utils.contract_rows import find_row
        used_qty = {}
        for poi_row, item, q in frappe.db.sql(f"""SELECT IFNULL(poi.sc_fc_item, ''), poi.item, SUM(poi.qty - IFNULL(poi.sc_closed_qty, 0))
                FROM `tabSC Purchase Order Item` poi JOIN `tabSC Purchase Order` po ON po.name = poi.parent
                WHERE {cond} GROUP BY IFNULL(poi.sc_fc_item, ''), poi.item LOCK IN SHARE MODE""", args):
            key = poi_row or find_row(fc, item)
            if key:
                used_qty[key] = used_qty.get(key, 0) + flt(q)
        total = flt(frappe.db.get_value("Framework Contract", fc, "total_value"))
        # FC-OPT-ADD: dòng thêm theo phụ lục "Thêm mặt hàng" không bị chặn / không ăn vào hạn mức giá trị gốc
        from supplycore.utils.po_source import added_rows
        extra = added_rows(fc)
        po_val = self._base_part(extra, lambda r: r.get("sc_fc_item") if r.get("sc_fc_item") in extra else find_row(fc, r.item))
        # UX-R12-G1-02: phần mua thêm theo % tùy chọn (sc_option_qty, đã giới hạn SL ở check_rows / trần SL bên dưới) nằm
        # trong "Mua thêm tối đa" (option_max_value) — giá trị cho phép = hạn mức gốc + phần tùy chọn của các dòng dùng tùy chọn
        from supplycore.utils.po_source import option_row_value, option_value_used
        opt_other = option_value_used(fc, self.name, lock=lock)
        amt_all = sum(flt(r.amount) for r in self.items)
        opt_mine = sum(option_row_value(r.get("sc_fc_item"), r.get("sc_option_qty"), r.rate, r.get("conversion_factor"))
                       for r in self.items if flt(r.get("sc_option_qty")) > 0 and r.get("sc_fc_item") not in extra
                       and r.get("sc_framework_contract") in (None, "", fc))
        if amt_all and opt_mine:
            opt_mine = min(po_val, opt_mine * flt(self.grand_total) / amt_all)  # cùng cơ sở tổng đơn như po_val
        used_val -= opt_other
        po_val -= opt_mine
        if total and po_val > 0.5 and used_val + po_val > total + 0.5:
            left = total - used_val
            vnd = lambda v: "{:,.0f} ₫".format(flt(v)).replace(",", ".")
            frappe.throw((_("Tổng đơn {0} vượt giá trị còn lại của HĐ khung {1} ({2}).").format(vnd(po_val), fc, vnd(left))
                          if left > 0 else _("HĐ khung {0} đã dùng hết giá trị (đã dùng {1} / {2}) — không đặt thêm theo hợp đồng này.").format(
                              fc, vnd(used_val), vnd(total))), title=_("Vượt giá trị hợp đồng khung"))
        mine = {}
        for r in self.items:
            key = (r.get("sc_fc_item") if r.get("sc_fc_item") and frappe.db.get_value("FC Item", r.sc_fc_item, "parent") == fc
                   else find_row(fc, r.item))
            if key:
                mine[key] = mine.get(key, 0) + flt(r.qty)
        from supplycore.utils.po_source import option_cap_total
        for row in frappe.get_all("FC Item", filters={"parent": fc}, fields=["name", "item_code", "contract_qty", "option_pct",
                                                                            "original_qty", "option_activated_qty"]):
            if row.name not in mine:
                continue
            # HDND-B-08: trần = SL hợp đồng + phần tùy chọn (cùng cách tính với kiểm dòng / báo cáo, theo SL sau phụ lục)
            cap = flt(row.contract_qty) + option_cap_total(row) - flt(row.option_activated_qty)
            if used_qty.get(row.name, 0) + mine[row.name] > cap + 1e-9:
                frappe.throw(_("Vật tư {0}: đặt {1}, HĐ khung {2} chỉ còn {3} (kể cả tùy chọn, mọi cỡ của dòng dùng chung).").format(
                    row.item_code, flt(mine[row.name]), fc, max(0, cap - used_qty.get(row.name, 0))),
                    title=_("Vượt số lượng hợp đồng khung"))

    def _update_framework_contract(self):
        if not self.framework_contract:
            return
        try:
            fc = frappe.get_doc("Framework Contract", self.framework_contract)
            fc.recalculate_used_value()
        except Exception:
            pass
        if self.release_order and frappe.db.exists("Release Order", self.release_order):
            new_status = "Converted" if self.docstatus == 1 else "Approved"
            frappe.db.set_value("Release Order", self.release_order, {
                "purchase_order": self.name if self.docstatus == 1 else None,
                "status": new_status,
            })

    # ------------------------------------------------------------------
    # UC-08 helpers
    # ------------------------------------------------------------------
    def _check_price_variance(self):
        """UC-08: flag rows có rate ≠ FC unit_price ±1%."""
        if not self.framework_contract:
            for r in self.items:
                r.fc_unit_price = 0
                r.price_variance_pct = 0
                r.has_price_variance = 0
            self.has_price_variance = 0
            return
        has_any = False
        for r in self.items:
            fc_price = self._get_fc_unit_price(self.framework_contract, r.item, r.uom)
            r.fc_unit_price = fc_price
            if fc_price > 0:
                r.price_variance_pct = (flt(r.rate) - fc_price) / fc_price * 100
                r.has_price_variance = 1 if abs(r.price_variance_pct) > 1.0 else 0
                if r.has_price_variance:
                    has_any = True
            else:
                r.price_variance_pct = 0
                r.has_price_variance = 0
        self.has_price_variance = 1 if has_any else 0
        if has_any and self.docstatus == 0:
            frappe.msgprint(
                _("Một số dòng có đơn giá lệch giá hợp đồng khung quá 1% — cần xem xét"),  # UX-R10-G1-04
                indicator="orange", alert=True,
            )

    @staticmethod
    def _get_fc_unit_price(fc_name: str, item_code: str, uom: str = None) -> float:
        from supplycore.utils.contract_rows import find_row  # F39: mã cỡ lấy giá của dòng
        fi = find_row(fc_name, item_code)
        if not fi:
            return 0.0
        price, fc_uom = frappe.db.get_value("FC Item", fi, ["unit_price", "uom"])
        if uom and fc_uom and uom != fc_uom:  # HDND-A-05: giá hợp đồng quy về ĐVT của dòng đơn
            from supplycore.utils.item_master import rate_in_uom
            return rate_in_uom(item_code, price, fc_uom, uom)
        return flt(price)

    def _send_po_to_supplier(self):
        email = frappe.db.get_value("SC Supplier", self.supplier, "email_id")
        if not email:
            return
        items_html = "".join(
            f"<tr><td>{r.item}</td><td>{r.qty}</td><td>{r.uom}</td>"
            f"<td>{frappe.format(r.rate, {'fieldtype':'Currency'})}</td>"
            f"<td>{frappe.format(r.amount, {'fieldtype':'Currency'})}</td></tr>"
            for r in self.items
        )
        msg = f"""
            <p>Kính gửi {self.supplier_name or self.supplier},</p>
            <p>Bệnh viện đặt hàng theo PO <b>{self.name}</b>:</p>
            <table border="1" cellpadding="6" cellspacing="0">
                <tr><th>Mã VT</th><th>SL</th><th>UOM</th><th>Đơn giá</th><th>Thành tiền</th></tr>
                {items_html}
            </table>
            <p><b>Tổng:</b> {frappe.format(self.grand_total, {'fieldtype':'Currency'})}</p>
            <p><b>Ngày giao dự kiến:</b> {self.schedule_date}</p>
            <p><b>Điều khoản giao hàng:</b> {self.delivery_terms or '—'}</p>
            <p><b>Điều khoản thanh toán:</b> {self.payment_terms or '—'}</p>
            <p>Vui lòng xác nhận đơn hàng trong vòng 3 ngày làm việc.</p>
        """
        try:
            frappe.sendmail(
                recipients=[email],
                subject=f"[SupplyCore] Purchase Order {self.name}",
                message=msg,
                delayed=True,
            )
        except Exception as e:
            frappe.log_error(message=str(e)[:1000], title="UC-08 _send_po_to_supplier")

    def _notify_creator_rejected(self, reason: str):
        if not self.owner or self.owner in ("Administrator", "Guest"):
            return
        body = (f"<p>PO <a href='/app/sc-purchase-order/{self.name}'>{self.name}</a> "
                f"đã bị <b>từ chối</b>.</p>"
                f"<p><b>Lý do:</b> {frappe.utils.escape_html(reason)}</p>")
        try:
            frappe.sendmail(
                recipients=[self.owner],
                subject=f"[SupplyCore] PO {self.name} bị từ chối",
                message=body, delayed=True,
            )
        except Exception as e:
            frappe.log_error(message=str(e)[:1000], title="UC-08 _notify_creator_rejected")

    @frappe.whitelist()
    def make_purchase_receipt(self):
        """Tạo Draft PR pre-fill từ PO items + warehouse + rate.
        Trả {message: <pr_name>, url} để ActionPanel auto-navigate."""
        from supplycore.utils.guards import need_create, need_write  # UX-R4-G4: kiểm quyền ngay trong hàm
        need_create("SC Purchase Receipt", _("phiếu nhập kho"))
        pr_name = make_pr_from_po(self.name)  # giữ cho API/tự động hoá; giao diện dùng pr_draft_from_po (UX-U11)
        return {
            "message": pr_name,
            "purchase_receipt": pr_name,
            "url": f"/supplycore/doc/SC Purchase Receipt/{pr_name}",
        }


# ----------------------------------------------------------------------
# Existing make_pr_from_po (preserved)
# ----------------------------------------------------------------------
@frappe.whitelist()
def make_pr_from_po(po_name: str) -> str:
    from supplycore.utils.guards import need_create
    need_create("SC Purchase Receipt", _("phiếu nhập kho"))  # UX-R5-G4-04: hàm module whitelisted — tự kiểm quyền tạo
    pr = build_pr_from_po(po_name)
    pr.flags.ignore_permissions = True
    pr.insert()
    return pr.name


@frappe.whitelist()
def pr_draft_from_po(po_name: str) -> dict:
    """UX-U11: dữ liệu phiếu nhập chưa lưu — form mở ra, chỉ sinh số khi người dùng bấm Lưu."""
    frappe.has_permission("SC Purchase Receipt", "create", throw=True)
    pr = build_pr_from_po(po_name)
    keep = lambda k, v: not k.startswith("__") and v not in (None, "", 0, 0.0) and not isinstance(v, list)
    d = {k: v for k, v in pr.as_dict(no_default_fields=True).items() if keep(k, v) and k != "name"}
    d["items"] = [{k: v for k, v in r.as_dict(no_default_fields=True).items() if keep(k, v)} for r in pr.items]
    return d


def build_pr_from_po(po_name: str):
    po = frappe.get_doc("SC Purchase Order", po_name)
    po.check_permission("read")
    if po.docstatus != 1:
        frappe.throw(_("Đơn mua chưa được duyệt — chưa lập phiếu nhập được"), title=_("Đơn mua chưa duyệt"))  # UX-R10-G1-04
    if po.status == "Received":
        frappe.throw(_("Đơn mua {0} đã nhận đủ — không lập phiếu nhập mới").format(po.name),
                      title="SC-E-PO-RECEIVED")
    if po.status == "Cancelled":
        frappe.throw(_("Đơn mua {0} đã hủy — không lập phiếu nhập").format(po.name), title=_("Đơn mua đã hủy"))  # UX-R10-G1-04

    pending = []
    for poi in po.items:
        # UX-R6-G1-02: phần "Đóng phần NCC không giao" (sc_closed_qty) không còn nhận theo đơn này
        remaining = flt(poi.qty) - flt(poi.received_qty or 0) - flt(poi.get("sc_closed_qty"))
        if remaining > 1e-9:
            pending.append((poi, remaining))
    if not pending:
        frappe.throw(_("Đơn mua {0} không còn vật tư nào phải nhận (đã nhận đủ hoặc phần còn lại đã đóng vì NCC không giao)").format(po.name),
                      title="SC-E-PO-RECEIVED")

    # UX-R13-G1-06: NCC đã xác nhận một phần → điền sẵn SL theo phần NCC xác nhận còn chưa nhận (po_qty vẫn là SL
    # đơn còn được nhận — nhận vượt xác nhận chỉ cảnh báo ở phiếu nhập); không dòng nào còn phần xác nhận → giữ SL đơn
    from supplycore.utils.po_dispatch import PARTIAL
    if po.get("sc_supplier_ack") == PARTIAL:
        conf = [(poi, remaining, min(remaining, max(0.0, flt(poi.get("sc_confirmed_qty")) - flt(poi.received_qty or 0))))
                for poi, remaining in pending]
        if any(c > 1e-9 for _p, _r, c in conf):
            pending = [(poi, remaining, c) for poi, remaining, c in conf if c > 1e-9]
    pending = [x if len(x) == 3 else (x[0], x[1], x[1]) for x in pending]
    first_wh = pending[0][0].warehouse or po.get("to_warehouse")  # UX-R3-G1-08: dòng trống kho → kho nhận đầu đơn
    pr = frappe.new_doc("SC Purchase Receipt")
    pr.supplier = po.supplier
    pr.purchase_order = po.name
    pr.posting_date = today()
    pr.to_warehouse = first_wh
    pr.qc_required = 1
    pr.remarks = f"Auto từ PO {po.name}"
    for poi, remaining, fill in pending:
        pr.append("items", {
            "item": poi.item,
            "qty": fill,
            "uom": poi.uom,
            "rate": flt(poi.rate),
            "warehouse": poi.warehouse or first_wh,
            "po_qty": remaining,  # UX-R6-G1-02: SL còn phải nhận (đã trừ phần nhận/đóng)
            "po_item_ref": poi.name,
        })
    return pr
