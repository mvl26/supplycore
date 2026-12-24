"""SC Stock Reconciliation — đối soát tồn kho + ghi SLE adjustment + GL (M9, UC-19/28)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class SCStockReconciliation(Document):

    def validate(self):
        from supplycore.utils.stock_count import check_doc_qty_max
        check_doc_qty_max(self)  # UX-R8-G2-03: SL quá lớn → câu tiếng Việt, không lỗi tràn cột 500
        self._auto_fill_system_qty()
        self._compute_per_row()
        self._compute_totals()
        self._validate_reason_per_row()
        # UX-RT-G1-05 / D3-06: điều chỉnh vật tư quản lý lô phải ghi lô (không sinh tồn âm không lô)
        bad = [f"{r.idx} ({r.item})" for r in self.items
               if r.item and not r.batch and abs(flt(r.difference)) > 0.01
               and frappe.get_cached_value("SC Item", r.item, "has_batch_no") and not _legacy_loose_writedown(r)]
        if bad:
            frappe.throw(_("Dòng {0}: vật tư quản lý theo lô có chênh lệch nhưng chưa chọn lô — chọn lô cho dòng "
                           "rồi lưu lại. (Tồn cũ chưa gắn lô chỉ được ghi giảm khi đếm thiếu; đếm thừa phải ghi theo lô.)")
                         .format(", ".join(bad[:20])), title=_("Thiếu lô"))
        self._set_investigation_flag()
        self._lock_while_in_review()  # UX-R7-G2-04
        if self.docstatus == 0 and self.status not in ("Rejected", REVIEW_STATUS):
            self.status = "Draft"

    def _lock_while_in_review(self):
        """UX-R7-G2-04: phiếu đã "Trình duyệt" → khóa nội dung (dòng, kho, ngày, phiếu kiểm nguồn), như các chứng từ chờ duyệt khác.
        Muốn sửa: người lập "Rút lại để sửa" hoặc người duyệt "Trưởng phòng VT từ chối". Người duyệt vẫn ghi được
        ghi chú điều tra (bắt buộc khi chênh lệch lớn) trước khi ghi sổ."""
        if self.is_new() or self.docstatus != 0 or self.flags.allow_review_edit:
            return
        if frappe.db.get_value(self.doctype, self.name, "status") != REVIEW_STATUS:
            return
        before = self.get_doc_before_save()
        if not before:
            return

        def sig(d):
            # UX-R8-G2-07: cả "Diễn giải" (remarks) — trước đây sửa được qua set_value khi đang khóa
            return ([(d.get(f) or None) for f in ("warehouse", "count_sheet")] + [str(d.get("posting_date") or "")]
                    + [(d.get("remarks") or "").strip()]
                    + [(r.item, r.batch or None, flt(r.actual_qty), r.reason or None, r.bin_location or None,
                        flt(r.valuation_rate), (r.remarks or "").strip()) for r in d.items])
        if sig(self) != sig(before):
            frappe.throw(_("Phiếu điều chỉnh tồn {0} đã gửi duyệt — nội dung đã khóa. Người lập bấm \"Rút lại để sửa\" "
                           "(hoặc người duyệt \"Trưởng phòng VT từ chối\") rồi mới sửa.").format(self.name),
                         title=_("Đã gửi duyệt"))

    def _set_investigation_flag(self):
        """UC-28 ngoại lệ: |Δ value| > threshold → flag investigation."""
        from frappe.utils import flt as _flt
        threshold = _flt(frappe.db.get_single_value(
            "SupplyCore Settings", "large_variance_threshold") or 10_000_000)
        if abs(flt(self.total_difference_value)) > threshold:
            self.requires_investigation = 1
            if self.is_new() and self.docstatus == 0:
                frappe.msgprint(
                    _("⚠ Chênh lệch giá trị {0} > {1} — cần ghi kết quả điều tra "
                      "trước khi ghi sổ").format(
                        frappe.format(abs(flt(self.total_difference_value)),
                                       {"fieldtype": "Currency"}),
                        frappe.format(threshold, {"fieldtype": "Currency"})),
                    indicator="orange", alert=True,
                )
        else:
            self.requires_investigation = 0

    def before_submit(self):
        # UX-V69-02: phiếu đã bị Trưởng phòng từ chối không ghi sổ được (tránh điều chỉnh tồn hai lần khi đã lập phiếu mới)
        if self.status == "Rejected":
            frappe.throw(_("Phiếu điều chỉnh tồn này đã bị từ chối{0} — không ghi sổ được. Lập phiếu mới từ phiếu kiểm kê nếu cần.").format(
                f" ({self.rejection_reason})" if self.rejection_reason else ""), title=_("Phiếu đã bị từ chối"))
        # UX-V31-Q5 (BUG-D3-09, BA 22/12): Thủ kho lập phiếu, Quản lý duyệt — người ghi sổ khác người lập
        if (not self.flags.from_campaign and frappe.session.user != "Administrator"
                and self.owner and self.owner == frappe.session.user):
            frappe.throw(_("Người lập phiếu điều chỉnh tồn không tự ghi sổ được — chuyển Trưởng phòng VT / Kế toán khác duyệt."),
                         title=_("Không tự duyệt"))
        # UC-19 step 6: Manager / Accountant role bắt buộc
        user_roles = set(frappe.get_roles(frappe.session.user))
        allowed = {"SupplyCore Manager", "SupplyCore Accountant", "System Manager"}
        # F26: phiếu sinh từ đợt kiểm kê đã qua hội đồng ký + duyệt F03
        if not (user_roles & allowed) and not self.flags.from_campaign:
            frappe.throw(_(
                "Chỉ Trưởng phòng VT hoặc Kế toán được ghi sổ phiếu điều chỉnh tồn (Mã: SC-E-SR-MANAGER-REQUIRED)"
            ), frappe.PermissionError)  # UX-R9-G2-08
        # UX-R3-G2-02: dòng có chênh lệch mà chưa có đơn giá → không ghi sổ (giá trị / bút toán sẽ bằng 0)
        zero = [f"{r.idx} ({r.item})" for r in self.items if abs(flt(r.difference)) > 0.01 and not flt(r.valuation_rate)]
        if zero and not self.flags.from_campaign:
            frappe.throw(_("Dòng {0}: chưa có đơn giá (vật tư chưa từng có giá nhập) — nhập đơn giá rồi ghi sổ.").format(
                ", ".join(zero[:20])), title=_("Thiếu đơn giá"))
        # UC-19 ngoại lệ: actual_qty âm
        for r in self.items:
            if flt(r.actual_qty) < 0:
                frappe.throw(_(
                    "Vật tư {0}: SL thực tế không được âm (Mã: SC-E-SR-NEGATIVE)"
                ).format(r.item))
        # UC-28 ngoại lệ: investigation reqd
        if self.requires_investigation:
            if not (self.investigation_notes and str(self.investigation_notes).strip()):
                threshold = flt(frappe.db.get_single_value(
                    "SupplyCore Settings", "large_variance_threshold") or 10_000_000)
                frappe.throw(_(
                    "Chênh lệch giá trị > {0} — "
                    "phải nhập \"Kết quả điều tra\" trước khi ghi sổ (Mã: SC-E-SR-INVESTIGATION-REQUIRED)"
                ).format(frappe.format(threshold, {"fieldtype": "Currency"})))
            if not self.investigated_by:
                self.investigated_by = frappe.session.user
                self.investigated_at = frappe.utils.now()

    def on_submit(self):
        self._post_stock_ledger()
        self._post_gl_entries()
        self.db_set("status", "Approved")
        close_review_todos(self.name)  # UX-R6-G2-06
        # Update ICS link nếu có
        if self.count_sheet and frappe.db.exists("SC Inventory Count Sheet", self.count_sheet):
            frappe.db.set_value("SC Inventory Count Sheet", self.count_sheet,
                                 "status", "Reconciled")

    def before_cancel(self):
        # UX-V37-03: phiếu điều chỉnh do đợt kiểm kê đã hoàn tất sinh ra — kết quả biên bản hội đồng đã ký, không hủy riêng
        camp = frappe.db.get_value("SC Inventory Count Sheet", self.count_sheet, "campaign") if self.count_sheet else None
        if camp and frappe.db.get_value("SC Stock Count Campaign", camp, "docstatus") == 1:
            frappe.throw(_("Phiếu điều chỉnh theo biên bản đợt kiểm kê {0} (đã hoàn tất) — không hủy riêng; "
                           "sai lệch phát hiện sau xử lý bằng phiếu điều chỉnh tồn mới.").format(camp), title=_("Không hủy được"))
        # UX-V36-04: phiếu đếm trỏ ngược về phiếu điều chỉnh — không coi là "đang liên kết" khi hủy phiếu điều chỉnh
        self.ignore_linked_doctypes = ("SC Inventory Count Sheet", "SC Stock Count Campaign", "SC GL Entry",
                                       "SC Stock Ledger Entry")

    def on_cancel(self):
        from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
        self._reverse_stock_ledger()
        SCGLEntry.cancel_voucher("SC Stock Reconciliation", self.name)
        self.db_set("status", "Cancelled")
        if self.count_sheet:
            frappe.db.set_value("SC Inventory Count Sheet", self.count_sheet, {"status": "Counted", "stock_reconciliation": None})

    def on_trash(self):
        """UX-V70-04: xóa phiếu đối soát nháp → phiếu kiểm kê bỏ liên kết (không khóa vòng)."""
        # UX-R9-G2-06: phiếu "Đã gửi duyệt" không xóa được (kể cả người duyệt / người lập) — người lập "Rút lại để sửa"
        # trước, như hóa đơn chờ duyệt. Chỉ Quản trị hệ thống xóa được (dọn dữ liệu).
        from supplycore.utils.approval import block_trash_when_locked
        block_trash_when_locked(self, self.status == REVIEW_STATUS, _("Phiếu điều chỉnh tồn"), _("đã gửi duyệt"))
        close_review_todos(self.name)  # UX-R6-G2-06
        if self.count_sheet and frappe.db.get_value("SC Inventory Count Sheet", self.count_sheet, "stock_reconciliation") == self.name:
            frappe.db.set_value("SC Inventory Count Sheet", self.count_sheet, "stock_reconciliation", None)

    @frappe.whitelist(methods=["POST"])
    def resolve_shortage(self, account: str = None, note: str = None):
        """UX-V31-Q2 (D5-02 / D4-02, BA chốt (b)): hàng thiếu kiểm kê treo TK 1381 (tài sản thiếu chờ xử lý). Khi có quyết định
        xử lý: Nợ 632 / 811 (hoặc 1388 bắt bồi thường) / Có 1381. Chỉ Kế toán trưởng; mỗi phiếu xử lý một lần; hủy phiếu thì đảo cả bút toán này."""
        from frappe.utils import today
        from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
        if not ({"SupplyCore Chief Accountant", "System Manager"} & set(frappe.get_roles())):
            frappe.throw(_("Chỉ Kế toán trưởng xử lý hàng thiếu chờ xử lý (TK 1381)"), frappe.PermissionError)
        if self.docstatus != 1:
            frappe.throw(_("Chỉ xử lý hàng thiếu của phiếu điều chỉnh tồn đã ghi sổ"))
        if self.get("shortage_resolved_on"):
            frappe.throw(_("Hàng thiếu của phiếu {0} đã xử lý ngày {1}").format(
                self.name, frappe.utils.formatdate(self.shortage_resolved_on, "dd/MM/yyyy")))
        if len((note or "").strip()) < 5:
            frappe.throw(_("Nhập quyết định xử lý (tối thiểu 5 ký tự), ví dụ số biên bản xử lý hàng thiếu"))
        pending = frappe.db.get_single_value("SupplyCore Settings", "count_shortage_account") or "1381"
        rows = frappe.db.sql("""SELECT COALESCE(SUM(debit - credit), 0) FROM `tabSC GL Entry`
            WHERE voucher_type = 'SC Stock Reconciliation' AND voucher_no = %s AND account = %s AND is_cancelled = 0""",
            (self.name, pending))
        value = flt(rows[0][0]) if rows else 0
        if value <= 0.5:
            frappe.throw(_("Phiếu {0} không có hàng thiếu treo TK {1}").format(self.name, pending))
        acc = account or "811"
        acc = frappe.db.get_value("SC GL Account", acc, "name") or frappe.db.get_value("SC GL Account", {"account_code": acc}, "name")
        if not acc:
            frappe.throw(_("Không tìm thấy tài khoản {0}").format(account or "811"))
        code = str(frappe.db.get_value("SC GL Account", acc, "account_code") or acc)
        if not code.startswith(("632", "811", "1388", "334")):
            frappe.throw(_("TK xử lý hàng thiếu phải là 632, 811, 1388 hoặc 334 — đang chọn {0}").format(code))
        d = today()
        SCGLEntry.post_journal(entries=[
            {"account": acc, "debit": value, "voucher_detail_no": "SHORTAGE-RESOLVE",
             "remarks": _("SR {0} — xử lý hàng thiếu: {1}").format(self.name, note.strip())[:140]},
            {"account": pending, "credit": value, "voucher_detail_no": "SHORTAGE-RESOLVE",
             "remarks": _("SR {0} — tất toán tài sản thiếu chờ xử lý").format(self.name)},
        ], voucher_type="SC Stock Reconciliation", voucher_no=self.name, posting_date=d)
        self.db_set({"shortage_resolution_account": acc, "shortage_resolved_by": frappe.session.user,
                     "shortage_resolved_on": d, "shortage_resolution_note": note.strip()})
        self.add_comment("Info", _("Xử lý hàng thiếu {0}: Nợ {1} / Có {2}. {3}").format(
            frappe.utils.fmt_money(value, precision=0) + " ₫", code, pending, note.strip()))
        return {"account": acc, "value": value}

    @frappe.whitelist(methods=["POST"])
    def request_review(self, note: str = None):
        """UX-R6-G2-06 (Q5: thủ kho lập, quản lý duyệt — người ghi sổ khác người lập): người lập gửi phiếu nháp cho người duyệt.
        Thủ kho lập → Trưởng phòng VT; Trưởng phòng lập → Kế toán. Giao việc (ToDo) + thông báo; phiếu hiện ở "Chờ tôi duyệt"
        của người được giao. Người duyệt mở phiếu → "Ghi sổ" hoặc "Trưởng phòng VT từ chối"."""
        if self.docstatus != 0 or self.status == "Rejected":
            frappe.throw(_("Chỉ gửi duyệt phiếu điều chỉnh tồn còn nháp (chưa bị từ chối)"))
        if frappe.session.user not in (self.owner, "Administrator") and "System Manager" not in frappe.get_roles():
            frappe.throw(_("Chỉ người lập phiếu được gửi duyệt"), frappe.PermissionError)
        if not self.items:
            frappe.throw(_("Phiếu chưa có dòng nào — thêm dòng điều chỉnh rồi gửi duyệt"))
        users = review_approvers(self)
        if not users:
            frappe.throw(_("Không tìm thấy người duyệt (Trưởng phòng VT / Kế toán) khác người lập — báo quản trị hệ thống."))
        from supplycore.utils.labels import wh_label
        desc = _("{0} Phiếu điều chỉnh tồn {1} ({2}, chênh lệch {3}) do {4} lập — chờ duyệt và ghi sổ.").format(
            REVIEW_MARK, self.name, wh_label(self.warehouse) if self.warehouse else "",
            frappe.utils.fmt_money(flt(self.total_difference_value), precision=0).replace(",", ".") + " ₫",
            frappe.utils.get_fullname(self.owner))
        if note and str(note).strip():
            desc += " " + _("Ghi chú: {0}").format(frappe.utils.escape_html(str(note).strip()[:300]))
        new = 0
        for u in users:
            if frappe.db.exists("ToDo", {"reference_type": self.doctype, "reference_name": self.name, "allocated_to": u,
                                         "status": "Open", "description": ["like", f"%{REVIEW_MARK}%"]}):
                continue
            frappe.get_doc({"doctype": "ToDo", "allocated_to": u, "reference_type": self.doctype, "reference_name": self.name,
                            "description": desc, "priority": "Medium", "assigned_by": frappe.session.user,
                            "date": frappe.utils.today()}).insert(ignore_permissions=True)
            frappe.get_doc({"doctype": "Notification Log", "for_user": u, "type": "Assignment", "document_type": self.doctype,
                            "document_name": self.name, "from_user": frappe.session.user,
                            "subject": _("Phiếu điều chỉnh tồn {0} chờ anh/chị duyệt").format(self.name)}).insert(ignore_permissions=True)
            new += 1
        from supplycore.utils.labels import people_label  # UX-R9-G2-08: trùng họ tên → kèm email
        self.add_comment("Info", _("Gửi duyệt cho: {0}").format(people_label(users)))
        self.db_set("status", REVIEW_STATUS)  # UX-R7-G2-04: hiện "Đã gửi duyệt" trên form / danh sách; nội dung khóa
        return {"message": _("Đã gửi duyệt cho {0}").format(people_label(users)),
                "assigned": new}

    @frappe.whitelist(methods=["POST"])
    def withdraw_review(self):
        """UX-R7-G2-04: người lập rút phiếu đã gửi duyệt về nháp để sửa — đóng các việc duyệt cũ (số cũ); sửa xong "Trình duyệt"
        lại thì người duyệt nhận việc mới với chênh lệch mới."""
        if self.docstatus != 0 or self.status != REVIEW_STATUS:
            frappe.throw(_("Phiếu chưa gửi duyệt (hoặc đã ghi sổ / bị từ chối) — không cần rút lại"))
        if frappe.session.user not in (self.owner, "Administrator") and "System Manager" not in frappe.get_roles():
            frappe.throw(_("Chỉ người lập phiếu được rút lại"), frappe.PermissionError)
        close_review_todos(self.name)
        self.db_set("status", "Draft")
        self.add_comment("Info", _("Rút lại để sửa — các việc duyệt đã gửi được đóng; sửa xong bấm \"Trình duyệt\" lại."))
        return {"status": "Draft", "message": _("Đã rút lại phiếu về nháp — sửa xong bấm \"Trình duyệt\" lại")}

    @frappe.whitelist()
    def reject(self, reason: str = None):
        """UC-19 6a: Manager reject SR Draft kèm lý do."""
        # UX-V68-01: chỉ Trưởng phòng VT / Trưởng khoa Dược (hoặc quản trị) từ chối
        if not ({"SupplyCore Manager", "System Manager"} & set(frappe.get_roles())) and frappe.session.user != "Administrator":
            frappe.throw(_("Chỉ Trưởng phòng VT / Trưởng khoa Dược từ chối phiếu điều chỉnh tồn"), frappe.PermissionError)
        if not reason or not str(reason).strip():
            frappe.throw(_("Phải nhập lý do từ chối"))
        if self.docstatus != 0:
            frappe.throw(_("Chỉ từ chối phiếu điều chỉnh còn nháp"))
        self.db_set("status", "Rejected")
        self.db_set("rejection_reason", reason)
        close_review_todos(self.name)  # UX-R6-G2-06
        # UX-V68-09: trả phiếu kiểm kê về trạng thái chờ lập phiếu điều chỉnh mới (bỏ liên kết hai chiều)
        if self.count_sheet and frappe.db.get_value("SC Inventory Count Sheet", self.count_sheet, "stock_reconciliation") == self.name:
            frappe.db.set_value("SC Inventory Count Sheet", self.count_sheet, "stock_reconciliation", None)
        return {"status": "Rejected"}

    @frappe.whitelist()
    def get_reconciliation_minutes_data(self):
        """UC-28 step 5: data cho biên bản đối soát + chữ ký placeholders."""
        return {
            "name": self.name,
            "posting_date": str(self.posting_date) if self.posting_date else "",
            "warehouse": self.warehouse,
            "count_sheet": self.count_sheet,
            "items": [{
                "item": r.item, "uom": r.uom, "batch": r.batch,
                "bin_location": r.bin_location,
                "system_qty": flt(r.system_qty),
                "actual_qty": flt(r.actual_qty),
                "difference": flt(r.difference),
                "amount_change": flt(r.amount_change),
                "reason": r.reason,
                "remarks": r.remarks,
            } for r in self.items],
            "total_difference_qty": flt(self.total_difference_qty),
            "total_difference_value": flt(self.total_difference_value),
            "requires_investigation": int(self.requires_investigation or 0),
            "investigation_notes": self.investigation_notes,
            "investigated_by": self.investigated_by,
            "investigated_at": str(self.investigated_at) if self.investigated_at else "",
            "signatures": {
                "storekeeper": "_____________________",
                "accountant": "_____________________",
                "manager": "_____________________",
            },
            "url": f"/app/sc-stock-reconciliation/{self.name}",
        }

    @frappe.whitelist()
    def load_from_count_sheet(self):
        """UC-19 3a: copy items từ SC Inventory Count Sheet vào SR.items."""
        self.check_permission("write")  # UX-V68-01: người chỉ xem không tải lại dòng
        if not self.count_sheet:
            frappe.throw(_("Phải set count_sheet trước"))
        if self.docstatus != 0:
            frappe.throw(_("Chỉ tải lại khi phiếu còn nháp"))
        if self.status == REVIEW_STATUS:  # UX-R7-G2-04
            frappe.throw(_("Phiếu đã gửi duyệt — bấm \"Rút lại để sửa\" rồi mới tải lại dòng"), title=_("Đã gửi duyệt"))
        if self.status == "Rejected":  # UX-V70-02
            frappe.throw(_("Phiếu điều chỉnh tồn đã bị từ chối — lập phiếu mới từ phiếu kiểm kê"), title=_("Phiếu đã bị từ chối"))
        from supplycore.m9_stocktake.doctype.sc_inventory_count_sheet.sc_inventory_count_sheet import final_count_qty
        cs = frappe.get_doc("SC Inventory Count Sheet", self.count_sheet)
        self.items = []
        for ci in cs.items:
            if abs(flt(ci.difference or 0)) <= 0.01:  # chỉ dòng có chênh lệch, như khi lập phiếu
                continue
            self.append("items", {
                "item": ci.item,
                "uom": ci.uom,
                "batch": ci.batch,
                "bin_location": ci.get("bin_location"),
                "actual_qty": final_count_qty(ci),  # UX-V70-02: trước đây đọc trường không tồn tại → lỗi 500
                "valuation_rate": flt(ci.get("valuation_rate")),
                "reason": ci.get("reason"),
                "remarks": ci.get("remarks"),
            })
        self._auto_fill_system_qty()
        self._compute_per_row()
        self._compute_totals()
        self.save(ignore_permissions=False)
        return {"items_loaded": len(self.items)}

    # ------------------------------------------------------------------
    def _auto_fill_system_qty(self):
        """UC-19 step 3: auto-fill system_qty từ SC SLE."""
        for r in self.items:
            if not (r.item and self.warehouse):
                continue
            qty = flt(frappe.db.sql("""
                SELECT COALESCE(SUM(qty_change), 0)
                FROM `tabSC Stock Ledger Entry`
                WHERE item = %(item)s AND warehouse = %(wh)s AND is_cancelled = 0
                  AND (%(batch)s IS NULL OR batch = %(batch)s)
                  AND (%(loose)s = 0 OR IFNULL(batch, '') = '')
                  AND (%(bin)s IS NULL OR bin_location = %(bin)s)
            """, {"item": r.item, "wh": self.warehouse,
                   "batch": r.batch or None, "bin": r.bin_location,
                   # UX-R4-G2-08: dòng không lô của vật tư quản lý lô = phần tồn cũ chưa gắn lô (không cộng các lô)
                   "loose": 1 if (not r.batch and frappe.get_cached_value("SC Item", r.item, "has_batch_no")) else 0})[0][0])
            r.system_qty = qty
            # UX-R3-G2-02: phiếu lập tay để trống đơn giá → lấy giá vốn lô (hoặc vật tư) tại kho để giá trị và bút toán đúng
            if not flt(r.valuation_rate) and self.docstatus == 0:
                from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import _source_valuation
                r.valuation_rate = flt(_source_valuation(r.item, self.warehouse, r.batch))

    def _validate_reason_per_row(self):
        """UC-19 step 5: row có difference≠0 phải có reason (chỉ enforce ở submit)."""
        if self.docstatus == 0:
            return
        for r in self.items:
            if abs(flt(r.difference)) > 0.01 and not r.reason:
                frappe.throw(_(  # UX-R4-G2-07
                    "Dòng {0} ({1}): có chênh lệch — nhập \"Lý do điều chỉnh\" trước khi ghi sổ"
                ).format(r.idx, r.item), title=_("Thiếu lý do điều chỉnh"))

    def _compute_per_row(self):
        for r in self.items:
            r.difference = flt(r.actual_qty) - flt(r.system_qty)
            r.amount_change = flt(flt(r.difference) * flt(r.valuation_rate), 0)  # UX-R4-G2-06: tròn đồng → bút toán không lẻ

    def _compute_totals(self):
        self.total_difference_qty = sum(flt(r.difference) for r in self.items)
        self.total_difference_value = sum(flt(r.amount_change) for r in self.items)

    # ------------------------------------------------------------------
    def _post_stock_ledger(self):
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        for r in self.items:
            if abs(flt(r.difference)) < 0.01:
                continue
            SCStockLedgerEntry.post(
                item=r.item, warehouse=self.warehouse,
                qty_change=flt(r.difference), valuation_rate=flt(r.valuation_rate),
                voucher_type="SC Stock Reconciliation",
                voucher_no=self.name, voucher_detail_no=r.name,
                batch=r.batch, bin_location=r.bin_location,
                posting_date=self.posting_date, posting_time=self.posting_time,
                remarks=__import__("supplycore.utils.stock_reports", fromlist=["sr_remark"]).sr_remark(r.reason),
            )

    def _reverse_stock_ledger(self):
        sles = frappe.get_all("SC Stock Ledger Entry",
            filters={"voucher_type": "SC Stock Reconciliation",
                     "voucher_no": self.name, "is_cancelled": 0},
            fields=["name", "item", "warehouse", "batch", "bin_location",
                    "qty_change", "valuation_rate"])
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        for s in sles:
            SCStockLedgerEntry.post(
                item=s.item, warehouse=s.warehouse,
                qty_change=-flt(s.qty_change), valuation_rate=flt(s.valuation_rate),
                voucher_type="SC Stock Reconciliation", voucher_no=self.name,
                voucher_detail_no=s.name + "-CANCEL",
                batch=s.batch, bin_location=s.bin_location,
                remarks=f"Cancel SLE {s.name}",
            )
            frappe.db.set_value("SC Stock Ledger Entry", s.name, "is_cancelled", 1)
            # Cặp gốc + đối ứng cùng is_cancelled = 1: tổng (lọc is_cancelled = 0) không bị trừ hai lần
            frappe.db.sql("UPDATE `tabSC Stock Ledger Entry` SET is_cancelled = 1 WHERE voucher_detail_no = %s",
                          (s.name + "-CANCEL",))

    # ------------------------------------------------------------------
    def _post_gl_entries(self):
        """
        Tổng Δ giá trị > 0 (thừa kho):
            Dr 152 Hàng tồn kho       |total|
                Cr 642 CP QLDN (hoặc 711 TN khác)
        Tổng Δ giá trị < 0 (thiếu kho):
            Dr 642 CP QLDN            |total|
                Cr 152 Hàng tồn kho
        """
        from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry

        delta = flt(self.total_difference_value)
        if abs(delta) < 0.01:
            return

        acc_inventory = _resolve_account("152")
        acc_expense = self.expense_account or _resolve_account("642")

        # F26-AC03: không chọn TK riêng → thừa / thiếu hạch toán tách theo TK cấu hình (thu nhập khác / chờ xử lý)
        s_sur = frappe.db.get_single_value("SupplyCore Settings", "count_surplus_account")
        s_sho = frappe.db.get_single_value("SupplyCore Settings", "count_shortage_account")
        if not self.expense_account and acc_inventory and (s_sur or s_sho):
            sur = sum(flt(r.amount_change) for r in self.items if flt(r.amount_change) > 0)
            sho = -sum(flt(r.amount_change) for r in self.items if flt(r.amount_change) < 0)
            entries = []
            if sur > 0.01:
                entries += [{"account": acc_inventory, "debit": sur, "remarks": f"SR {self.name} — hàng thừa"},
                            {"account": s_sur or acc_expense, "credit": sur, "remarks": f"SR {self.name} — ghi nhận hàng thừa"}]
            if sho > 0.01:
                entries += [{"account": s_sho or acc_expense, "debit": sho, "remarks": f"SR {self.name} — hàng thiếu chờ xử lý"},
                            {"account": acc_inventory, "credit": sho, "remarks": f"SR {self.name} — giảm tồn kho thiếu"}]
            if entries:
                SCGLEntry.post_journal(entries=entries, voucher_type="SC Stock Reconciliation", voucher_no=self.name,
                                       posting_date=self.posting_date)
            return

        if not (acc_inventory and acc_expense):
            frappe.msgprint(_("Chưa cấu hình SC GL Account 152/642 — bỏ qua GL post"),
                             indicator="orange", alert=True)
            return

        if delta > 0:
            entries = [
                {"account": acc_inventory, "debit": abs(delta),
                 "remarks": f"SR {self.name} — thừa tồn kho"},
                {"account": acc_expense, "credit": abs(delta),
                 "remarks": f"SR {self.name} — ghi nhận TN bất thường"},
            ]
        else:
            entries = [
                {"account": acc_expense, "debit": abs(delta),
                 "remarks": f"SR {self.name} — thiếu tồn kho"},
                {"account": acc_inventory, "credit": abs(delta),
                 "remarks": f"SR {self.name} — giảm tồn kho thiếu hụt"},
            ]
        SCGLEntry.post_journal(
            entries=entries,
            voucher_type="SC Stock Reconciliation", voucher_no=self.name,
            posting_date=self.posting_date,
        )


def _legacy_loose_writedown(r):
    """UX-R4-G2-08: tồn cũ chưa gắn lô của vật tư quản lý lô — cho ghi giảm (đếm thiếu) về đúng số đếm, không âm.
    Đếm thừa vẫn phải chọn lô (không sinh thêm tồn không lô)."""
    if flt(r.system_qty) > 0 and flt(r.difference) < 0 and flt(r.system_qty) + flt(r.difference) >= -1e-9:
        return True
    # UX-V31-Q13/D1: tồn "không lô" bị âm (đã xuất không lô trước khi bắt buộc lô) — cho đưa về đúng 0;
    # phần chênh được gán vào lô bằng dòng lô ghi giảm tương ứng trên cùng phiếu.
    return flt(r.system_qty) < 0 and abs(flt(r.actual_qty)) < 1e-9


def _resolve_account(code: str) -> str:
    return frappe.db.get_value("SC GL Account", code, "name") or \
           frappe.db.get_value("SC GL Account", {"account_code": code}, "name")


# ---------------------------------------------------------------------------
# UX-R6-G2-06: gửi duyệt phiếu điều chỉnh tồn (Q5)
# ---------------------------------------------------------------------------
REVIEW_MARK = "[Duyệt điều chỉnh tồn]"
REVIEW_STATUS = "Review Requested"  # UX-R7-G2-04: giá trị lưu; giao diện hiện "Đã gửi duyệt"
_MANAGER, _ACCOUNTANT = "SupplyCore Manager", "SupplyCore Accountant"


def _role_users(role):
    users = frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent", distinct=True)
    return sorted(set(frappe.get_all("User", filters={"name": ["in", users or [""]], "enabled": 1, "user_type": "System User"},
                                     pluck="name")) - {"Administrator", "Guest"})


def review_approvers(doc):
    """Thủ kho / người khác lập → Trưởng phòng VT; Trưởng phòng lập → Kế toán. Bỏ người lập, chỉ người đọc được phiếu."""
    owner_roles = set(frappe.get_roles(doc.owner)) if doc.owner else set()
    role = _ACCOUNTANT if _MANAGER in owner_roles else _MANAGER
    pool = _role_users(role)
    if role == _MANAGER and doc.get("warehouse"):
        # HDND-D-15 (UX-R10-G2-07): Trưởng phòng / Quản lý phụ trách kho của phiếu (phạm vi kho — managers_of), không gửi
        # mọi Quản lý; chưa ai được giao kho này thì như cũ (mọi Quản lý đọc được phiếu)
        from supplycore.utils.batch_status import managers_of
        scoped = [u for u in managers_of(doc.warehouse, scoped_first=True) if u]
        narrowed = [u for u in pool if u in set(scoped) and u != doc.owner]
        if narrowed:
            out = _readers(doc, narrowed)
            if out:
                return out
    # HDND-D-15 (UX-R11-G4-HDND-D-15): người được cấu hình phạm vi (nếu có) nhận việc duyệt; không ai thì như cũ
    from supplycore.utils.assign import configured_only
    return _readers(doc, configured_only([u for u in pool if u != doc.owner])) or _readers(doc, pool)


def _readers(doc, users):
    out = []
    for u in users:
        if u == doc.owner:
            continue
        try:
            if frappe.has_permission(doc.doctype, "read", doc=doc, user=u):
                out.append(u)
        except Exception:
            continue
    return out


def close_review_todos(name):
    for t in frappe.get_all("ToDo", filters={"reference_type": "SC Stock Reconciliation", "reference_name": name,
                                             "status": "Open", "description": ["like", f"%{REVIEW_MARK}%"]}, pluck="name"):
        frappe.db.set_value("ToDo", t, "status", "Closed", update_modified=False)


def review_rows(user):
    """Dòng cho màn "Chờ tôi duyệt": phiếu điều chỉnh tồn nháp đã gửi cho người này."""
    rows = frappe.db.sql("""SELECT t.reference_name AS name, t.creation, sr.owner, sr.warehouse, sr.total_difference_value
        FROM `tabToDo` t JOIN `tabSC Stock Reconciliation` sr ON sr.name = t.reference_name
        WHERE t.reference_type = 'SC Stock Reconciliation' AND t.allocated_to = %s AND t.status = 'Open'
          AND t.description LIKE %s AND sr.docstatus = 0 AND IFNULL(sr.status, '') != 'Rejected'""",
        (user, f"%{REVIEW_MARK}%"), as_dict=True)
    return rows
