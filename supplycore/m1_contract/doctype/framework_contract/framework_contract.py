"""Framework Contract — Hợp đồng khung NCC (M1) + UC-03 3-tier approval workflow."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, getdate, today, flt, date_diff, now, formatdate


# Default threshold nếu Settings chưa cấu hình
DEFAULT_FC_EXECUTIVE_THRESHOLD = 100_000_000


class FrameworkContract(Document):

    def _validate_links(self):
        # UX-R7-G1-03: v16 kiểm link trước before_validate → báo câu riêng về mã vật tư sai trước câu lõi
        from supplycore.utils.item_master import check_item_links
        check_item_links(self, title=_("Dòng hợp đồng không hợp lệ"))
        super()._validate_links()


    def validate(self):
        self._check_contract_number_unique()  # UX-R2-G3-08
        self._guard_locked_after_approval()
        self._default_dates()
        self._validate_dates()
        self._validate_supplier_active()
        self._validate_item_rows()
        self._compute_items()
        self._compute_totals()
        self._derive_status()

    def _guard_locked_after_approval(self):
        """Khoá sửa khi HĐ đã duyệt 3-tier (stage=Approved & docstatus=0).

        Lý do: HĐ đã qua đủ Manager + Executive nhưng chưa Submit kích hoạt —
        chỉ cho phép 2 action: Submit (kích hoạt) hoặc Reject (gửi lại Kế toán).
        Sửa nội dung sau khi duyệt = phá vỡ audit trail của 3-tier approval.

        Bypass:
        - is_new() → đang tạo mới, không có gì để khoá.
        - docstatus != 0 → docstatus=1 đã được Frappe khoá tự nhiên (chỉ db_set
          đi qua được); docstatus=2 (Cancelled) thì cũng không sửa được.
        - flags.allow_edit_after_approval → cho phép code nội bộ bypass (vd
          reset_to_draft sau khi Reject).
        """
        if self.is_new():
            return
        if (self.docstatus or 0) != 0:
            return
        if (self.approval_stage or "") != "Approved":
            return
        if self.flags.get("allow_edit_after_approval"):
            return
        frappe.throw(
            _("Hợp đồng đã được duyệt (Approved) — không cho phép sửa. "
              "Hãy bấm Submit để kích hoạt HĐ, hoặc Reject để gửi lại Kế toán."),
            title="SC-E-FC-LOCKED",
        )

    def on_submit(self):
        self.db_set("status", self._compute_active_or_expired())

    def _award_missing(self):
        """UX-V14-03: hợp đồng ký theo kết quả trúng thầu — đủ số, ngày ký, bản scan, bảo đảm thực hiện trước khi trình / hiệu lực."""
        if not self.get("award_decision"):
            return []
        miss = []
        if not self.contract_number:
            miss.append(_("Số hợp đồng"))
        if not self.contract_date:
            miss.append(_("Ngày ký"))
        if not (self.get("attachments") or self.get("attachment")):
            miss.append(_("Bản scan hợp đồng đã ký"))
        if flt(self.get("performance_bond_amount")) <= 0:
            miss.append(_("Bảo đảm thực hiện hợp đồng"))
        return miss

    def _check_contract_number_unique(self):
        """UX-R2-G3-08: trùng số hợp đồng báo tiếng Việt (trước đây lỗi cơ sở dữ liệu thô IntegrityError)."""
        no = (self.get("contract_number") or "").strip()
        if not no:
            return
        self.contract_number = no
        other = frappe.db.get_value("Framework Contract", {"contract_number": no, "name": ["!=", self.name or ""]}, "name")
        if other:
            frappe.throw(_("Số hợp đồng {0} đã có ở hợp đồng khung {1} — nhập số hợp đồng khác.").format(no, other),
                         frappe.UniqueValidationError, title=_("Trùng số hợp đồng"))

    def before_approval_start(self):
        from supplycore.utils.supplier_onboarding import assert_not_blacklisted
        assert_not_blacklisted(self)  # UX-D6-02: bộ máy duyệt đổi trạng thái bằng db_set nên validate không chặn kịp
        self._validate_item_rows(force=True)  # UX-RT-G1-02
        self._check_out_of_group()  # UX-V31-Q3
        miss = self._award_missing()
        if miss:
            frappe.throw(_("Hợp đồng theo kết quả {0} còn thiếu: {1} — nhập khi ký rồi mới trình duyệt")
                         .format(self.award_decision, ", ".join(miss)), title=_("Chưa đủ hồ sơ ký"))

    def before_submit(self):
        self._validate_item_rows(force=True)  # UX-RT-G1-02
        self._check_out_of_group()  # UX-V31-Q3
        miss = self._award_missing()
        if miss:
            frappe.throw(_("Hợp đồng chưa hiệu lực được — còn thiếu: {0}").format(", ".join(miss)), title=_("Chưa đủ hồ sơ ký"))

    def _out_of_group(self):
        from supplycore.utils.supplier_onboarding import out_of_group_items
        return out_of_group_items(self.supplier, [r.item_code for r in self.items or []])

    def _check_out_of_group(self):
        """UX-V31-Q3 (BUG-M1-4, BA 22/12): hợp đồng có vật tư ngoài nhóm hàng NCC được duyệt bị chặn,
        trừ khi nhập "Lý do ngoại lệ nhóm hàng" — Trưởng phòng VT (bậc 1 duyệt hợp đồng) thấy cảnh báo trên khung phê duyệt."""
        bad = self._out_of_group()
        if bad and not (self.get("out_of_group_reason") or "").strip():
            sname = self.supplier_name or self.supplier
            frappe.throw(_("Vật tư ngoài nhóm hàng {0} được duyệt: {1}. Bỏ các dòng này, hoặc nhập \"Lý do ngoại lệ nhóm hàng\" "
                           "để Trưởng phòng VT xem xét khi duyệt.").format(sname, ", ".join(bad[:10])),
                         title=_("Vật tư ngoài nhóm hàng NCC"))

    def approval_warnings(self):
        """UX-V31-Q3: cảnh báo cho người duyệt trước khi duyệt."""
        bad = self._out_of_group()
        if not bad:
            return []
        return [_("Có vật tư ngoài nhóm hàng NCC được duyệt: {0}. Lý do ngoại lệ: {1}").format(
            ", ".join(bad[:10]), (self.get("out_of_group_reason") or "").strip() or _("(chưa nhập)"))]

    def before_cancel(self):
        # UX-V14-01: hợp đồng sinh từ kết quả trúng thầu hủy được (khi chưa có đơn hàng — Frappe vẫn chặn nếu có PO):
        # gỡ liên kết ở dòng kết quả để kết quả không khóa ngược hợp đồng; kết quả sau đó hủy được hoặc tạo lại hợp đồng
        self._unlink_award()

    def on_trash(self):
        self._unlink_award()

    def _unlink_award(self):
        if not self.get("award_decision"):
            return
        rows = frappe.get_all("SC Award Decision Item", filters={"framework_contract": self.name}, pluck="name")
        for r in rows:
            frappe.db.set_value("SC Award Decision Item", r, "framework_contract", None, update_modified=False)
        if rows:
            cur = frappe.db.get_value("SC Award Decision", self.award_decision, "contracts_created") or ""
            left = ", ".join(x.strip() for x in cur.split(",") if x.strip() and x.strip() != self.name)
            frappe.db.set_value("SC Award Decision", self.award_decision, "contracts_created", left or None, update_modified=False)
            frappe.get_doc("SC Award Decision", self.award_decision).add_comment(
                "Info", _("Gỡ hợp đồng {0} khỏi kết quả ({1})").format(self.name, _("hủy") if self.docstatus == 2 or
                                                                    self.flags.in_cancel else _("xóa")))

    def on_cancel(self):
        self.db_set("status", "Terminated")
        # Block các Release Order đang draft tham chiếu HĐ này
        for ro in frappe.get_all("Release Order",
                                  filters={"framework_contract": self.name, "docstatus": 0},
                                  fields=["name"]):
            frappe.db.set_value("Release Order", ro.name, "status", "Cancelled")

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def _default_dates(self):
        """L04: mặc định Hiệu lực từ = Ngày ký; Hết hạn = Ngày ký + 1 năm khi
        chưa nhập (vẫn cho sửa). Backstop cho luồng API/import (UI đã tự điền)."""
        if not self.contract_date:
            return
        if not self.valid_from:
            self.valid_from = self.contract_date
        if not self.valid_to:
            from frappe.utils import add_days, add_years
            # UX-V43-07: 12 tháng tính trọn — ký 18/12/2026 hết hạn 17/12/2027 (cùng quy tắc với hợp đồng tạo từ kết quả)
            self.valid_to = add_days(add_years(getdate(self.contract_date), 1), -1)

    def _validate_dates(self):
        if getdate(self.valid_to) <= getdate(self.valid_from):
            frappe.throw(_("Ngày hết hạn phải sau ngày hiệu lực"), title="SC-E-DATE")
        if self.contract_date and getdate(self.contract_date) > getdate(self.valid_from):
            frappe.throw(_("Ngày ký không được sau ngày hiệu lực"), title="SC-E-DATE")

    def _guard_blacklist_override(self):
        """UX-D6-02: chỉ Giám đốc (Executive) / quản trị bật hoặc tắt cờ override danh sách đen; ghi người bật, lúc nào."""
        before = None if self.is_new() else self.get_doc_before_save()
        old = before.get("executive_override_blacklist") if before else 0
        new = self.get("executive_override_blacklist")
        if bool(old) == bool(new):
            return
        if frappe.session.user != "Administrator" and not {"SupplyCore Executive", "System Manager"} & set(frappe.get_roles()):
            self.executive_override_blacklist = old
            frappe.throw(_("Chỉ Giám đốc được bật / tắt \"Cho phép NCC danh sách đen\""), frappe.PermissionError)  # UX-R4-G3-05
        if not self.is_new():
            self.add_comment("Info", _("{0} {1} cho phép NCC danh sách đen lúc {2}").format(
                frappe.utils.get_fullname(frappe.session.user), _("bật") if new else _("tắt"),
                frappe.format(frappe.utils.now_datetime(), {"fieldtype": "Datetime"})))

    def _validate_supplier_active(self):
        self._guard_blacklist_override()
        from supplycore.utils.validators import validate_supplier
        sup = validate_supplier(self.supplier)
        if sup and sup.blacklist_flag:
            # UC-03 ngoại lệ: NCC danh sách đen → cần Giám đốc cho phép
            if not self.executive_override_blacklist:
                # UX-R5-G3 (R4-G3-05): thông báo tiếng Việt, nêu tên NCC và nhãn trường đúng như trên màn hình
                _nm = frappe.db.get_value("SC Supplier", self.supplier, "supplier_name") or self.supplier
                msg = _("NCC {0} ({1}) đang trong danh sách đen. Đề nghị Giám đốc tích \"Cho phép NCC danh sách đen\" "
                        "trên hợp đồng khung này để tiếp tục.").format(_nm, self.supplier)
                if self.docstatus == 0 and self.approval_stage in (None, "", "Draft"):
                    # Cho draft nhưng warning
                    frappe.msgprint(msg, indicator="orange", alert=True)
                else:
                    frappe.throw(msg, title=_("NCC trong danh sách đen"))

    # ------------------------------------------------------------------
    # Computations
    # ------------------------------------------------------------------
    def import_row_errors(self):
        """HDND-B-03: mọi lỗi dòng của phiếu (nhập Excel gom báo một lần)."""
        errs = []
        self._validate_item_rows(collect=errs)
        return errs

    def _validate_item_rows(self, force=False, collect=None):
        """UX-M1-1/5/6/7/8c: kiểm từng dòng khi còn nháp — vật tư có thật, SL và đơn giá > 0, không trùng, ĐVT hợp lệ.
        UX-RT-G1-02: kiểm lại khi trình duyệt và khi ghi sổ (HĐ lỗi trình từ trước).
        HDND-B-03: collect=list → gom mọi lỗi dòng ({idx, item, kind, msg}) thay vì dừng ở lỗi đầu (nhập Excel)."""
        if self.docstatus != 0 and not force and collect is None:
            return
        from supplycore.utils.item_master import conversion_map

        def bad(r, kind, msg, title):
            if collect is None:
                frappe.throw(msg, title=title)
            collect.append({"idx": r.idx, "item": r.item_code, "kind": kind, "msg": msg})

        seen = {}
        for r in self.items or []:
            label = _("Dòng {0}").format(r.idx)
            if not r.item_code:
                bad(r, "no_item", _("{0}: chưa chọn vật tư").format(label), _("Dòng hợp đồng không hợp lệ"))
                continue
            if not frappe.db.exists("SC Item", r.item_code):  # UX-M1-1
                bad(r, "missing_item", _("{0}: vật tư {1} không tồn tại trong danh mục").format(label, r.item_code),
                    _("Dòng hợp đồng không hợp lệ"))
                continue
            if flt(r.contract_qty) <= 0:  # UX-M1-5 / M1-8c
                bad(r, "qty", _("{0} ({1}): số lượng hợp đồng phải lớn hơn 0").format(label, r.item_code),
                    _("Dòng hợp đồng không hợp lệ"))
            if flt(r.unit_price) <= 0:
                bad(r, "price", _("{0} ({1}): đơn giá phải lớn hơn 0").format(label, r.item_code),
                    _("Dòng hợp đồng không hợp lệ"))
            if r.item_code in seen:  # UX-M1-6
                bad(r, "dup", _("{0} trùng vật tư {1} với dòng {2} — gộp thành một dòng (một đơn giá cho mỗi vật tư).").format(
                    label, r.item_code, seen[r.item_code]), _("Dòng hợp đồng trùng"))
            else:
                seen[r.item_code] = r.idx
            if r.uom:  # UX-M1-7
                allowed = conversion_map(r.item_code) or {}
                base = frappe.db.get_value("SC Item", r.item_code, "uom")
                if r.uom != base and r.uom not in allowed:
                    bad(r, "uom", _("{0} ({1}): ĐVT {2} không thuộc vật tư (ĐVT gốc {3}{4}).").format(
                        label, r.item_code, r.uom, base or "—",
                        (", quy đổi: " + ", ".join(sorted(u for u in allowed if u != base))) if len(allowed) > 1 else ""),
                        _("Sai đơn vị tính"))
        if collect is not None:
            return
        # F39: cỡ của dòng (mỗi cỡ một mã) — cùng ĐVT, cùng nhóm hàng, một mã chỉ thuộc một dòng (NT-09)
        from supplycore.utils.contract_rows import validate_sizes
        validate_sizes(self, strict=force)

    def _compute_items(self):
        from supplycore.utils.po_source import option_cap_total, option_left
        for row in self.items:
            row.total_amount = flt(row.contract_qty) * flt(row.unit_price)
            row.remaining_qty = flt(row.contract_qty) - flt(row.ordered_qty or 0)
            # FC-OPT-ADD: SL mua thêm tối đa theo % tùy chọn / còn được
            row.option_cap_qty = option_cap_total(row) if flt(row.option_pct) else 0
            row.option_remaining_qty = option_left(row)

    def _compute_totals(self):
        # Tổng giá trị HĐ luôn = Σ thành tiền items (read-only đối với user)
        # FC-OPT-ADD: total_value = hạn mức gốc; dòng thêm theo phụ lục "Thêm mặt hàng" ghi riêng amendment_added_value
        from supplycore.utils.po_source import split_totals
        self.total_value, self.amendment_added_value, self.option_max_value = split_totals(self.items)
        used = flt(self.used_value or 0)
        committed = flt(self.committed_value or 0)
        self.remaining_value = flt(self.total_value) - used - committed
        if self.docstatus == 1 and self.name and not self.is_new():
            # HDND-B-01: còn lại = Σ SL còn lại × giá hiện hành
            # UX-R11-G1-01: tổng giá trị sau phụ lục đổi giá = đã đặt theo giá đã đặt + SL còn lại × giá mới
            from supplycore.utils.po_source import amended_totals
            self.total_value, _used, self.remaining_value = amended_totals(self.name, self.items)

    def _derive_status(self):
        if self.docstatus == 0:
            self.status = "Draft"
        elif self.docstatus == 2:
            self.status = "Terminated"
        elif self.status in ("Terminated", "Liquidated"):
            pass  # F16: đã chấm dứt / thanh lý giữ nguyên
        else:
            self.status = self._compute_active_or_expired()
        # Cờ sắp hết hạn
        days_left = date_diff(self.valid_to, today())
        self.expiring_soon = 1 if 0 <= days_left <= 30 else 0

    def _compute_active_or_expired(self) -> str:
        """Đã submit (docstatus=1) → Exhausted/Expired/Active tùy state.

        QA-BUG-M1-02: HĐ remaining_value <= 0 → Exhausted (đã dùng hết
        hạn mức) — KHÔNG được cho tạo PO mới dù chưa đến valid_to.

        Thứ tự ưu tiên:
          - Exhausted: remaining_value <= 0 (đã dùng hết)
          - Expired:   today > valid_to (quá hạn)
          - Active:    còn hạn + còn hạn mức
        """
        today_d = getdate(today())
        # FC-OPT-ADD: hết hạn mức gốc nhưng còn dòng thêm theo phụ lục chưa đặt hết → vẫn hiệu lực cho các dòng đó
        extra_left = any(cint(r.get("added_by_amendment")) and flt(r.contract_qty) > flt(r.ordered_qty) for r in self.items or [])
        if flt(self.remaining_value) <= 0 and flt(self.total_value) > 0 and not extra_left:
            return "Exhausted"
        if today_d > getdate(self.valid_to):
            return "Expired"
        return "Active"

    # ------------------------------------------------------------------
    # UC-03 Approval Workflow — 3-tier (Kế toán → Quản lý → Lãnh đạo)
    # ------------------------------------------------------------------
    @frappe.whitelist()
    def submit_for_review(self):
        """Trình duyệt (F03). Các bậc lấy từ SC Approval Rule của Framework Contract."""
        from supplycore.utils import approval

        if (frappe.db.get_value("Framework Contract", self.name, "docstatus") or 0) != 0:
            frappe.throw(_("Chỉ trình xem xét khi hợp đồng còn nháp"), title="SC-E-FC-STAGE")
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

        status = approval.approve(self, (comment or "").strip() or None)
        return {"stage": self.approval_stage, "approval_status": status}

    @frappe.whitelist()
    def reject_approval(self, reason: str):
        from supplycore.utils import approval

        if not reason or not reason.strip():
            frappe.throw(_("Bắt buộc nhập lý do từ chối"), title="SC-E-FC-REJECT")
        approval.reject(self, reason.strip())
        return {"stage": self.approval_stage, "approval_status": self.approval_status}

    # ------------------------------------------------------------------
    # UC-04 Renewal & Termination
    # ------------------------------------------------------------------
    @frappe.whitelist()
    def request_renewal(self, new_valid_to: str, reason: str):
        """Bước 5: Gia hạn HĐ — append row Pending vào renewal_history.

        Quyền: Accountant/Manager (FC create permission).
        Validate: new_valid_to > valid_to + chưa hết hạn quá 90 ngày.
        """
        if self.docstatus != 1:
            frappe.throw(_("Chỉ gia hạn hợp đồng đã ký"), title="SC-E-FC-STAGE")
        if self.status == "Terminated":
            frappe.throw(_("HĐ đã thanh lý — không thể gia hạn"), title="SC-E-FC-TERMINATED")
        if not reason or not reason.strip():
            frappe.throw(_("Bắt buộc nhập lý do gia hạn"), title="SC-E-FC-RENEWAL")
        if not new_valid_to:
            frappe.throw(_("Bắt buộc nhập ngày hết hạn mới"), title="SC-E-FC-RENEWAL")

        # Ngoại lệ: hết hạn quá 90 ngày → không gia hạn lùi (UX-R10-G1-04)
        days_expired = date_diff(today(), self.valid_to)
        if days_expired > 90:
            frappe.throw(
                _("Hợp đồng đã hết hạn quá 90 ngày ({0} ngày) — không gia hạn lùi được, lập hợp đồng mới.").format(days_expired),
                title="SC-E-FC-EXPIRED-90D")

        if any(r.approval_status == "Pending" for r in (self.renewal_history or [])):  # UX-D6-07
            frappe.throw(_("Hợp đồng đang có yêu cầu gia hạn chờ duyệt — duyệt / từ chối yêu cầu đó trước."),
                         title="SC-E-FC-RENEWAL")
        if frappe.db.exists("SC Contract Amendment", {"framework_contract": self.name, "docstatus": 0,
                                                      "amendment_type": "Gia hạn"}):
            frappe.throw(_("Hợp đồng đang có phụ lục gia hạn chưa duyệt — xử lý phụ lục đó trước."), title="SC-E-FC-RENEWAL")

        if getdate(new_valid_to) <= getdate(self.valid_to):
            frappe.throw(
                _("Ngày hết hạn mới ({0}) phải sau ngày hết hạn hiện tại ({1})").format(  # UX-R11-G1-04: dd/mm/yyyy, chữ thường
                    formatdate(new_valid_to, "dd/MM/yyyy"), formatdate(self.valid_to, "dd/MM/yyyy")),
                title="SC-E-FC-RENEWAL")

        row = self.append("renewal_history", {
            "request_date": now(),
            "old_valid_to": self.valid_to,
            "new_valid_to": new_valid_to,
            "renewed_by": frappe.session.user,
            "approval_status": "Pending",
            "reason": reason.strip(),
        })
        self.flags.ignore_permissions = True
        self.flags.ignore_validate_update_after_submit = True
        self.save()
        return {"row_idx": row.idx, "approval_status": "Pending"}

    @frappe.whitelist()
    def approve_renewal(self, row_idx: int, comment: str = None):
        """Manager (hoặc Executive nếu ≥ threshold) duyệt 1 renewal request Pending."""
        from supplycore.utils.scope import assert_not_self_approval

        assert_not_self_approval(self)  # F02-BR01
        idx = int(row_idx)
        target = None
        for r in (self.renewal_history or []):
            if r.idx == idx:
                target = r; break
        if not target:
            frappe.throw(_("Không tìm thấy renewal row idx={0}").format(idx),
                          title="SC-E-FC-RENEWAL")
        if target.approval_status != "Pending":
            frappe.throw(_("Renewal đã ở trạng thái {0}").format(target.approval_status),
                          title="SC-E-FC-RENEWAL")
        if target.renewed_by == frappe.session.user and frappe.session.user != "Administrator":  # UX-D6-03
            frappe.throw(_("Người yêu cầu gia hạn không tự duyệt yêu cầu của mình"), frappe.PermissionError,
                         title="SC-E-FC-SELF-APPROVE")
        # Role gating — Executive nếu FC ≥ threshold, ngược lại Manager đủ
        threshold = _get_executive_threshold()
        if flt(self.total_value) >= threshold:
            _require_role("SupplyCore Executive")
        else:
            _require_role("SupplyCore Manager")

        new_valid_to = target.new_valid_to
        target.approval_status = "Approved"
        target.approved_by = frappe.session.user
        target.approved_at = now()
        if comment:
            target.reason = (target.reason or "") + f"\n[Duyệt] {comment}"
        # Update FC.valid_to
        self.valid_to = new_valid_to
        self.flags.ignore_permissions = True
        self.flags.ignore_validate_update_after_submit = True
        self.save()
        # Recompute status (Active nếu trong hạn mới)
        self.db_set("status", self._compute_active_or_expired())
        # Reset expiring_soon
        days_left = date_diff(self.valid_to, today())
        self.db_set("expiring_soon", 1 if 0 <= days_left <= 30 else 0)
        return {"row_idx": idx, "new_valid_to": new_valid_to,
                "fc_status": self.status}

    @frappe.whitelist()
    def reject_renewal(self, row_idx: int, comment: str = None):
        """Reject renewal Pending. Quyền: Manager hoặc Executive."""
        idx = int(row_idx)
        target = None
        for r in (self.renewal_history or []):
            if r.idx == idx:
                target = r; break
        if not target:
            frappe.throw(_("Không tìm thấy renewal row idx={0}").format(idx),
                          title="SC-E-FC-RENEWAL")
        if target.approval_status != "Pending":
            frappe.throw(_("Renewal đã ở trạng thái {0}").format(target.approval_status),
                          title="SC-E-FC-RENEWAL")
        if not (comment or "").strip():  # UX-D6-07
            frappe.throw(_("Bắt buộc nhập lý do từ chối gia hạn"), title="SC-E-FC-RENEWAL")
        # Manager hoặc Executive đều reject được
        roles = frappe.get_roles(frappe.session.user)
        if not any(r in roles for r in ("SupplyCore Manager", "SupplyCore Executive", "System Manager")):
            frappe.throw(_("Cần role Manager hoặc Executive để reject"),
                          frappe.PermissionError, title="SC-E-FC-ROLE")
        target.approval_status = "Rejected"
        target.approved_by = frappe.session.user
        target.approved_at = now()
        if comment:
            target.reason = (target.reason or "") + f"\n[Reject] {comment}"
        self.flags.ignore_permissions = True
        self.flags.ignore_validate_update_after_submit = True
        self.save()
        return {"row_idx": idx, "approval_status": "Rejected"}

    @frappe.whitelist()
    def terminate_contract(self, reason: str, attachment_url: str = None):
        """Bước 5a: Thanh lý HĐ — set status=Terminated + ghi biên bản.

        Quyền: Manager. Block tất cả RO draft tham chiếu (đã có ở on_cancel).
        """
        _require_role("SupplyCore Manager")
        if self.docstatus != 1:
            frappe.throw(_("Chỉ thanh lý hợp đồng đã ký"), title="SC-E-FC-STAGE")
        if self.status == "Terminated":
            frappe.throw(_("HĐ đã thanh lý"), title="SC-E-FC-TERMINATED")
        if not reason or not reason.strip():
            frappe.throw(_("Bắt buộc nhập lý do thanh lý"), title="SC-E-FC-TERMINATE")
        # UX-V31-Q8 (BUG-D6-08, BA 22/12): thanh lý bắt buộc có biên bản thanh lý (tệp đính kèm)
        if not ((attachment_url or "").strip() or self.termination_minutes):
            frappe.throw(_("Đính kèm biên bản thanh lý hợp đồng trước khi thanh lý."), title=_("Thiếu biên bản thanh lý"))
        self.db_set({
            "status": "Terminated",
            "termination_date": today(),
            "termination_reason": reason.strip(),
            "termination_minutes": attachment_url or self.termination_minutes,
        })
        # Block RO draft
        for ro in frappe.get_all("Release Order",
                                  filters={"framework_contract": self.name, "docstatus": 0},
                                  fields=["name"]):
            frappe.db.set_value("Release Order", ro.name, "status", "Cancelled")
        return {"status": "Terminated", "termination_date": today()}

    # ------------------------------------------------------------------
    # Public API — gọi từ Release Order / Purchase Order
    # ------------------------------------------------------------------
    @frappe.whitelist()
    def recalculate_used_value(self):
        """Tính lại used_value, committed_value, ordered_qty / remaining_qty / qty_received / option_qty_used.
        F17: một chỗ duy nhất — supplycore.utils.po_source.recalc_fc (dòng PO trỏ dòng HĐ + PO cũ theo header)."""
        from supplycore.utils.guards import need_write, called_directly  # UX-R4-G4: kiểm quyền ngay trong hàm
        # tính lại cũng chạy nội bộ khi duyệt / hủy PO, RO (người duyệt có thể không có quyền ghi HĐ) → chỉ chặn khi gọi thẳng
        if called_directly("recalculate_used_value") and not frappe.has_permission("SC Purchase Order", "create"):
            need_write(self, _("hợp đồng"))
        from supplycore.utils.po_source import recalc_fc
        recalc_fc(self.name)
        self.reload()

    def get_item_unit_price(self, item_code: str) -> float:
        """Tra đơn giá HĐK cho 1 item (mã gốc hoặc mã cỡ của dòng) — gọi từ Release Order."""
        from supplycore.utils.contract_rows import find_row_doc
        row = find_row_doc(self, item_code)
        if row:
            return flt(row.unit_price)
        frappe.throw(_("Vật tư {0} không có trong hợp đồng khung {1}").format(item_code, self.name))

    def get_item_remaining_qty(self, item_code: str) -> float:
        """Còn lại chung của dòng chứa mã (F39: mọi cỡ dùng chung khối lượng dòng)."""
        from supplycore.utils.contract_rows import find_row_doc
        row = find_row_doc(self, item_code)
        return flt(row.remaining_qty) if row else 0

    @frappe.whitelist()
    def make_material_request(self, items=None, schedule_date=None, warehouse=None):
        """Tạo SC Material Request từ FC items (UC-07 luồng 2: gọi hàng theo HĐ).

        Args:
          items: list [{item_code, qty}] — None → dùng tất cả items với remaining_qty
          schedule_date: ngày cần (default: today+14)
          warehouse: kho nhận (default: from Settings hoặc kho đầu tiên)
        """
        import json
        # UX-V44-03: chỉ vai được lập yêu cầu vật tư (QL, thủ kho, khoa) — tránh phiếu bỏ dở không ai sửa được
        if not frappe.has_permission("SC Material Request", "create"):
            frappe.throw(_("Vai trò của anh/chị không được lập yêu cầu vật tư — đề nghị Trưởng phòng VT / thủ kho / khoa lập."),
                         frappe.PermissionError, title=_("Không có quyền"))
        if self.docstatus != 1 or self.status != "Active":
            frappe.throw(_("Chỉ lập yêu cầu vật tư từ hợp đồng đang hiệu lực (hiện: {0})").format(self.status),
                          title="SC-E-FC-MR-NOT-ACTIVE")

        if isinstance(items, str):
            items = json.loads(items)
        # Default: lấy items từ FC với remaining > 0
        if not items:
            items = [{"item_code": r.item_code, "qty": flt(r.remaining_qty)}
                      for r in self.items if flt(r.remaining_qty) > 0]
        if not items:
            frappe.throw(_("Không còn vật tư nào còn số lượng hợp đồng chưa mua"))

        if not warehouse:
            warehouse = frappe.db.get_single_value("SupplyCore Settings", "default_warehouse")
            if not warehouse:
                # UX-V54-01: chỉ kho chính dùng được (không kho tạm Đang chuyển / Chờ hủy…), trong phạm vi người lập
                from supplycore.utils.scope import allowed_warehouses
                f = {"is_group": 0, "disabled": 0, "sc_is_usable": 1, "sc_warehouse_role": "Bình thường"}
                whs = allowed_warehouses()
                if whs is not None:
                    f["name"] = ["in", whs or [""]]
                # UX-V55-10: ưu tiên kho chính đang giữ nhiều nhất các vật tư của hợp đồng (vd bơm tiêm → Kho Vật tư tiêu hao)
                cands = frappe.get_all("SC Warehouse", filters=f, pluck="name", order_by="name asc")
                codes = [r.item_code for r in self.items if r.item_code]
                if cands and codes:
                    best = frappe.db.sql("""SELECT warehouse, SUM(qty_change) q FROM `tabSC Stock Ledger Entry`
                        WHERE is_cancelled = 0 AND item IN %s AND warehouse IN %s GROUP BY warehouse ORDER BY q DESC LIMIT 1""",
                                         (tuple(codes), tuple(cands)))
                    warehouse = best[0][0] if best and best[0][1] and best[0][1] > 0 else None
                warehouse = warehouse or (cands[0] if cands else None)
        if not warehouse:
            frappe.throw(_("Chọn kho nhận cho yêu cầu vật tư"))

        sched = schedule_date or frappe.utils.add_days(today(), 14)
        mr = frappe.new_doc("SC Material Request")
        mr.request_type = "Purchase"
        mr.transaction_date = today()
        mr.schedule_date = sched
        mr.warehouse = warehouse
        mr.remarks = f"Auto từ HĐ khung {self.name} (NCC: {self.supplier_name or self.supplier})"
        mr.framework_contract = self.name if frappe.db.has_column("SC Material Request", "framework_contract") else None
        # Map item_code → dòng FC Item, để lấy đơn giá / ĐVT / tên vật tư
        # ngay từ hợp đồng khung — user KHÔNG phải chọn lại HĐ khung ở bảng chi tiết.
        from supplycore.utils.contract_rows import find_row_doc
        for it in items:
            item_code = it.get("item_code") or it.get("item")
            qty = flt(it.get("qty"))
            if not item_code or qty <= 0:
                continue
            fc_row = find_row_doc(self, item_code)  # F39: mã cỡ → dòng hợp đồng chứa nó
            uom = (fc_row.uom if fc_row else None) \
                or frappe.db.get_value("SC Item", item_code, "uom")
            unit_price = flt(fc_row.unit_price) if fc_row else 0.0
            item_name = (fc_row.item_name if fc_row and fc_row.item_code == item_code else None) \
                or frappe.db.get_value("SC Item", item_code, "item_name")
            mr.append("items", {
                "item": item_code,
                "item_name": item_name,
                "uom": uom,
                "qty": qty,
                "schedule_date": sched,
                # UC-07 luồng 2: gắn sẵn HĐ khung + đơn giá vào từng dòng
                "framework_contract": self.name,
                "estimated_unit_cost": unit_price,
                "estimated_amount": qty * unit_price,
            })
        mr.flags.ignore_permissions = True
        mr.insert()
        return {"material_request": mr.name, "url": f"/supplycore/doc/SC Material Request/{mr.name}"}


# ============================================================
# Helpers cho UC-03 approval workflow
# ============================================================
def _require_role(role: str):
    """Throw nếu user hiện tại không có role được yêu cầu (System Manager bypass)."""
    user_roles = frappe.get_roles(frappe.session.user)
    if role not in user_roles and "System Manager" not in user_roles:
        frappe.throw(_("Cần role '{0}' để thực hiện thao tác này").format(role),
                      frappe.PermissionError, title="SC-E-FC-ROLE")


def _get_executive_threshold() -> float:
    try:
        v = frappe.db.get_single_value("SupplyCore Settings", "fc_executive_threshold")
        return flt(v) if v else DEFAULT_FC_EXECUTIVE_THRESHOLD
    except Exception:
        return DEFAULT_FC_EXECUTIVE_THRESHOLD


