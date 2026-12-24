"""SC Recall Notice — quy trình thu hồi lô vật tư (M10, UC-30)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now


class SCRecallNotice(Document):

    def validate(self):
        # batch + item phải khớp
        batch_item = frappe.db.get_value("SC Batch", self.batch_no, "item")
        if batch_item and batch_item != self.item:
            frappe.throw(_("Item {0} không khớp item của batch {1} ({2})")
                         .format(self.item, self.batch_no, batch_item))
        self._compute_summary()
        if self.docstatus == 0:
            self.status = "Draft"

    def before_submit(self):
        # UX-D4-01: lưu trạng thái khóa trước khi thu hồi để hủy lệnh thì khôi phục (vd. Tạm khóa "QC không đạt")
        st, reason = frappe.db.get_value("SC Batch", self.batch_no, ["sc_batch_status", "block_reason"]) or (None, None)
        self.prev_batch_status, self.prev_block_reason = st, reason

    def before_cancel(self):
        # UX-RT-G2-04b: câu báo tiếng Việt thay cho lỗi liên kết của Frappe
        done = [n for n in self._write_off_list() if frappe.db.get_value("SC Stock Entry", n, "docstatus") == 1]
        if done:
            # UX-R11-G2-05: hướng dẫn đúng thứ tự — phiếu hủy hàng hủy được trước (không còn bị lệnh chặn liên kết)
            frappe.throw(_("Lệnh thu hồi đã có phiếu hủy hàng đang ghi sổ ({0}). Làm theo thứ tự: mở từng phiếu hủy hàng → "
                           "bấm Hủy (hàng trở lại kho Biệt trữ), sau đó mới hủy lệnh thu hồi này.").format(
                ", ".join(done)), title=_("Hủy phiếu hủy hàng trước"))
        self.ignore_linked_doctypes = ("SC Stock Entry",)

    def _posted_destroyed(self):
        """UX-R9-G2-05: {dòng: SL đã lập phiếu hủy} — chỉ tính khi còn ít nhất một phiếu hủy đang ghi sổ."""
        import json
        names = self._write_off_list()
        if not names or not frappe.db.exists("SC Stock Entry", {"name": ["in", names], "docstatus": 1}):
            return {}
        try:
            done = json.loads(self.write_off_rows or "{}") or {}
        except Exception:
            done = {}
        if not done:  # dữ liệu cũ (1 phiếu / lệnh) — coi như đã hủy đủ số ghi lúc đó
            done = {r.name: flt(r.destroyed_qty) for r in self.affected_items
                    if r.location_type == "Warehouse" and flt(r.destroyed_qty) > 0}
        return {k: flt(v) for k, v in done.items()}

    def on_write_off_cancelled(self, se):
        """UX-R11-G2-05: phiếu hủy hàng `se` của lệnh vừa bị hủy → bỏ khỏi danh sách phiếu hủy, trừ lại phần "đã lập phiếu"
        của các dòng (write_off_rows). Số tiêu hủy đã ghi giữ nguyên (lập lại phiếu hủy, sửa số hủy, hoặc hủy lệnh đều được)."""
        import json
        if self.docstatus != 1:
            return
        names = self._write_off_list()
        if se.name not in names:
            return
        try:
            done = json.loads(self.write_off_rows or "{}") or {}
        except Exception:
            done = {}
        if not done:  # dữ liệu cũ (1 phiếu / lệnh) — số đã lập phiếu = số hủy đã ghi
            done = {r.name: flt(r.destroyed_qty) for r in self.affected_items
                    if r.location_type == "Warehouse" and flt(r.destroyed_qty) > 0}
        left = sum(flt(i.get("stock_qty") or i.qty) for i in se.items if (i.batch or "") == (self.batch_no or ""))
        from supplycore.utils.batch_status import main_store
        store = main_store(se.from_warehouse) if se.from_warehouse else None
        rows = [r for r in self.affected_items if r.location_type == "Warehouse" and flt(done.get(r.name)) > 1e-9]
        rows.sort(key=lambda r: 0 if (r.warehouse == se.from_warehouse or (store and r.warehouse and main_store(r.warehouse) == store)) else 1)
        for r in rows:
            if left <= 1e-9:
                break
            take = min(flt(done.get(r.name)), left)
            done[r.name] = flt(flt(done.get(r.name)) - take, 6)
            left -= take
        rest = [n for n in names if n != se.name]
        posted = [n for n in rest if frappe.db.get_value("SC Stock Entry", n, "docstatus") == 1]
        self.db_set({"write_off_rows": json.dumps(done) if posted else "{}",
                     "write_off_entries": "\n".join(rest),
                     "write_off_entry": (posted or rest or [None])[0] if posted else None})
        self.add_comment("Info", _("Phiếu hủy hàng {0} đã bị hủy — hàng trở lại kho {1}. Có thể lập lại phiếu hủy hoặc hủy lệnh thu hồi.").format(
            se.name, se.from_warehouse or ""))

    def _write_off_list(self):
        names = [x.strip() for x in (self.write_off_entries or "").replace(",", "\n").split("\n") if x.strip()]
        if self.write_off_entry and self.write_off_entry not in names:
            names.insert(0, self.write_off_entry)
        return names

    def on_submit(self):
        # Block batch — đẩy thông tin sang SC Batch
        frappe.db.set_value("SC Batch", self.batch_no, {
            "blocked": 1,
            "block_reason": f"Thu hồi {self.name}: {self.recall_reason or ''}",
            "blocked_by": frappe.session.user
                if frappe.session.user not in (None, "", "Guest") else "Administrator",
            "blocked_at": now(),
        })
        self.db_set("status", "Issued")
        self.db_set("approved_by", frappe.session.user
            if frappe.session.user not in (None, "", "Guest") else "Administrator")
        self.db_set("approved_at", now())

    def on_cancel(self):
        # UX-D4-01: còn lệnh thu hồi khác hiệu lực trên lô → giữ khóa, ghi lý do theo lệnh đó
        other = other_active_recall(self.batch_no, self.name)
        if other:
            frappe.db.set_value("SC Batch", self.batch_no, {
                "blocked": 1,
                "block_reason": "Thu hồi {0}: {1}".format(other, frappe.db.get_value("SC Recall Notice", other, "recall_reason") or ""),
            })
        else:
            frappe.db.set_value("SC Batch", self.batch_no, {
                "blocked": 0,
                "block_reason": None,
            })
        self.db_set("status", "Cancelled")

    # ------------------------------------------------------------------
    def _compute_summary(self):
        recovered = sum(flt(r.recovered_qty) for r in self.affected_items)
        destroyed = sum(flt(r.destroyed_qty) for r in self.affected_items)
        # Compute outstanding per row + total
        total_affected = 0
        outstanding = 0
        missing_destruction_audit = []
        for r in self.affected_items:
            r.outstanding_qty = flt(r.qty_dispensed) - flt(r.recovered_qty or 0) - flt(r.destroyed_qty or 0)
            if r.status == "Used (No Recovery)":  # HDND-C-07: đã dùng cho người bệnh — không còn gì để thu
                r.outstanding_qty = 0
            total_affected += flt(r.qty_dispensed)
            outstanding += flt(r.outstanding_qty)
            # BUG-007: SL hủy > 0 → phải có audit trail (reason + witness + date)
            if flt(r.destroyed_qty) > 0:
                if not (r.destruction_reason and str(r.destruction_reason).strip()
                        and r.destruction_witnessed_by and r.destruction_date):
                    missing_destruction_audit.append(r.idx)
        if missing_destruction_audit and self.docstatus == 0:
            frappe.throw(_(
                "SC-E016 DESTRUCTION_AUDIT: Các dòng {0} có SL hủy > 0 nhưng "
                "thiếu Lý do hủy / Người chứng kiến / Ngày hủy. "
                "Tiêu hủy thuốc cần audit trail đầy đủ chống gian lận."
            ).format(missing_destruction_audit), title="SC-E016 DESTRUCTION_AUDIT")
        self.total_affected_qty = total_affected
        self.recovered_qty = recovered
        self.destroyed_qty = destroyed
        self.outstanding_qty = outstanding
        if total_affected > 0:
            self.recall_resolution_pct = round((recovered + destroyed) / total_affected * 100, 2)
        else:
            self.recall_resolution_pct = 0

        # Auto status nếu fully resolved
        if self.docstatus == 1 and outstanding <= 0.01 and total_affected > 0:
            self.status = "Completed"
        elif self.docstatus == 1 and (recovered + destroyed) > 0:
            self.status = "In Progress"

    # ------------------------------------------------------------------
    @frappe.whitelist()
    def populate_affected_items(self):
        """Auto-load affected items từ batch trace.

        Query SC SLE để tìm tất cả vị trí batch đã đến:
          - Còn ở warehouse → tồn kho hiện tại
          - Đã cấp phát qua SC Patient Dispensing → BN-specific
          - Đã chuyển qua SC Stock Entry Material Transfer → khoa khác
        """
        self.check_permission("write")  # UX-V34-07: nút hành động cần quyền sửa
        if self.docstatus != 0:
            frappe.throw(_("Chỉ populate khi Draft"))
        if not self.batch_no:
            frappe.throw(_("Chọn batch trước"))

        self.affected_items = []

        # 1. Tồn kho hiện tại theo warehouse
        wh_qty = frappe.db.sql("""
            SELECT warehouse, SUM(qty_change) AS qty
            FROM `tabSC Stock Ledger Entry`
            WHERE batch = %s AND is_cancelled = 0
            GROUP BY warehouse
            HAVING qty > 0
        """, self.batch_no, as_dict=True)
        for row in wh_qty:
            self.append("affected_items", {
                "location_type": "Warehouse",
                "warehouse": row.warehouse,
                "voucher_type": "Stock Balance",
                "voucher_no": "—",
                "qty_dispensed": flt(row.qty),
                "recovered_qty": 0,
                "status": "Notified",
            })

        # 2. Đã cấp phát cho BN qua SC Patient Dispensing
        patient_dispensings = frappe.db.sql("""
            SELECT pd.name AS pd_name, pd.encounter_id, pd.dispensing_date,
                   pd.ward, pdi.qty
            FROM `tabSC PD Item` pdi
            JOIN `tabSC Patient Dispensing` pd ON pd.name = pdi.parent
            WHERE pdi.batch = %s AND pd.docstatus = 1
        """, self.batch_no, as_dict=True)
        for pd in patient_dispensings:
            self.append("affected_items", {
                "location_type": "Patient",
                "encounter_id": pd.encounter_id,
                "department": pd.ward,
                "voucher_type": "SC Patient Dispensing",
                "voucher_no": pd.pd_name,
                "voucher_date": pd.dispensing_date,
                "qty_dispensed": flt(pd.qty),
                "recovered_qty": 0,
                "status": "Notified",
            })

        self._append_used_rows()  # HDND-C-07 / TH-03
        self._compute_summary()
        self.save(ignore_permissions=True)
        return {"affected_items_loaded": len(self.affected_items)}

    def _append_used_rows(self):
        """HDND-C-07: thêm phần lô ĐÃ DÙNG ngoài tồn kho và phiếu cấp người bệnh:
        - tiêu hao HIS (SC Consumption Record, theo mã lượt khám, không có tên người bệnh) — "Đã dùng";
        - phiếu xuất theo yêu cầu cấp phát cho khoa (Material Issue, purpose "Dispensing Request …"), trừ phiếu đã có
          phiếu cấp người bệnh (đã liệt kê ở trên) — khoa được thông báo để trả phần chưa dùng."""
        his = frappe.db.sql("""SELECT c.name, c.encounter_id, c.department, c.warehouse, DATE(c.consumed_on) d, -SUM(s.qty_change) qty
            FROM `tabSC Stock Ledger Entry` s JOIN `tabSC Consumption Record` c ON c.name = s.voucher_no
            WHERE s.voucher_type = 'SC Consumption Record' AND s.batch = %s AND s.is_cancelled = 0 AND c.docstatus = 1
            GROUP BY c.name HAVING qty > 0 ORDER BY c.consumed_on""", self.batch_no, as_dict=True) \
            if frappe.db.table_exists("SC Consumption Record") else []
        for c in his:
            self.append("affected_items", {
                "location_type": "Patient", "encounter_id": c.encounter_id, "department": c.department,
                "warehouse": c.warehouse, "voucher_type": "SC Consumption Record", "voucher_no": c.name,
                "voucher_date": c.d, "qty_dispensed": flt(c.qty), "recovered_qty": 0, "status": "Used (No Recovery)",
                "remarks": _("Tiêu hao HIS — đã dùng")})
        issues = frappe.db.sql("""SELECT se.name, se.posting_date, se.from_warehouse, dr.name dr, dr.department, -SUM(s.qty_change) qty
            FROM `tabSC Stock Ledger Entry` s JOIN `tabSC Stock Entry` se ON se.name = s.voucher_no
            JOIN `tabSC Dispensing Request` dr ON dr.name = TRIM(SUBSTRING(se.purpose, 20))
            WHERE s.voucher_type = 'SC Stock Entry' AND s.batch = %s AND s.is_cancelled = 0 AND se.docstatus = 1
              AND se.entry_type = 'Material Issue' AND se.purpose LIKE 'Dispensing Request %%'
              AND NOT EXISTS (SELECT 1 FROM `tabSC Patient Dispensing` pd WHERE pd.docstatus = 1
                              AND (pd.stock_entry = se.name OR (IFNULL(pd.stock_entry, '') = '' AND pd.dispensing_request = dr.name)))
            GROUP BY se.name HAVING qty > 0 ORDER BY se.posting_date""", self.batch_no, as_dict=True)
        for e in issues:
            self.append("affected_items", {
                "location_type": "Department", "department": e.department,
                "voucher_type": "SC Stock Entry", "voucher_no": e.name, "voucher_date": e.posting_date,
                "qty_dispensed": flt(e.qty), "recovered_qty": 0, "status": "Notified",
                "remarks": _("Cấp phát cho khoa theo {0}, xuất từ {1}").format(e.dr, e.from_warehouse)[:140]})

    # ==================================================================
    # UC-30 main flow steps 5-7 + alt 3a/7a + ngoại lệ
    # ==================================================================
    @frappe.whitelist()
    def notify_departments(self):
        """UC-30 step 5: group affected_items theo department cho Print Format."""
        self.check_permission("write")  # UX-V34-07: nút hành động cần quyền sửa
        if self.docstatus != 1:
            frappe.throw(_("Lệnh thu hồi chưa ban hành — ban hành rồi mới gửi phiếu cho khoa"))
        by_dept = {}
        for r in self.affected_items:
            # UX-D4-11: gom cả hàng đang ở kho / tủ của khoa và hàng đã cấp cho người bệnh theo khoa
            dept = r.department or (frappe.db.get_value("SC Warehouse", r.warehouse, "department")
                                    if r.location_type == "Warehouse" and r.warehouse else None)
            if not dept:
                continue
            by_dept.setdefault(dept, []).append({
                "row_name": r.name,
                "voucher_type": r.voucher_type,
                "voucher_no": r.voucher_no,
                "voucher_date": str(r.voucher_date) if r.voucher_date else None,
                "qty_dispensed": flt(r.qty_dispensed),
                "outstanding": flt(r.outstanding_qty),
                "status": r.status,
            })
        # UX-R2-G2-07: gửi thông báo trong hệ thống cho người được giao phạm vi khoa liên quan, báo kết quả cho người bấm
        notified = 0
        if by_dept:
            users = set(frappe.db.sql("""SELECT DISTINCT s.user FROM `tabSC User Scope` s
                JOIN `tabSC User Scope Department` d ON d.parent = s.name AND d.parenttype = 'SC User Scope'
                WHERE d.department IN %(d)s AND s.user IS NOT NULL""", {"d": tuple(by_dept)}, pluck=True))
            users = [u for u in users if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")]
            for u in users[:50]:
                try:
                    frappe.get_doc({"doctype": "Notification Log", "for_user": u, "type": "Alert",
                                    "document_type": self.doctype, "document_name": self.name,
                                    "subject": _("Thu hồi lô {0} ({1}) — kiểm tra và trả hàng tại khoa").format(
                                        self.batch_no or "", self.item_name if self.get("item_name") else self.item)
                                    }).insert(ignore_permissions=True)
                    notified += 1
                except Exception:
                    frappe.log_error(title="SupplyCore: thông báo thu hồi cho khoa")
            self.add_comment("Info", _("Gửi phiếu thu hồi cho {0} khoa ({1}), thông báo {2} người").format(
                len(by_dept), ", ".join(by_dept), notified))
        msg = (_("Đã lập phiếu thu hồi cho {0} khoa ({1}); đã thông báo {2} người dùng của khoa.").format(
            len(by_dept), ", ".join(by_dept), notified) if by_dept
            else _("Không có khoa nào đang giữ / đã cấp lô này — không có phiếu cần gửi."))
        return {
            "recall_notice": self.name,
            "batch_no": self.batch_no,
            "item": self.item,
            "recall_reason": self.recall_reason,
            "by_department": by_dept,
            "letter_count": len(by_dept),
            "notified_users": notified,
            "message": msg,
        }

    @frappe.whitelist()
    def notify_clinical_staff(self):
        """UC-30 3a: gửi alert Pharmacy Officer + SupplyCore Manager khi có BN bị ảnh hưởng."""
        self.check_permission("write")  # UX-V34-07: nút hành động cần quyền sửa
        if self.docstatus != 1:
            frappe.throw(_("Lệnh thu hồi chưa ban hành — ban hành rồi mới gửi thông báo"))
        patient_rows = [r for r in self.affected_items if r.location_type == "Patient"]
        if not patient_rows:
            return {"notified": 0, "msg": "Không có BN bị ảnh hưởng"}
        role_users = frappe.get_all(
            "Has Role",
            filters={"role": ["in", ["Pharmacy Officer", "SupplyCore Manager"]]},
            pluck="parent",
        )
        recipients = []
        if role_users:
            recipients = frappe.get_all(
                "User",
                filters={"enabled": 1, "name": ["in", role_users]},
                pluck="name",
            )
        if recipients:
            try:
                frappe.sendmail(
                    recipients=recipients,
                    subject=f"[RECALL] {self.name} — {len(patient_rows)} BN bị ảnh hưởng",
                    message=(
                        f"Recall Notice <b>{self.name}</b> (batch {self.batch_no}) "
                        f"đã ảnh hưởng <b>{len(patient_rows)}</b> bệnh nhân.<br>"
                        f"Lý do: {self.recall_reason}<br>"
                        f"Chi tiết: /app/sc-recall-notice/{self.name}"
                    ),
                    now=False,
                )
            except Exception:
                # Email config có thể chưa setup — vẫn cho flag clinical_notified=1
                pass
        for r in patient_rows:
            r.clinical_notified = 1
            r.db_update()
        self.db_set("clinical_notified_at", frappe.utils.now())
        return {"notified": len(patient_rows), "recipients": len(recipients)}

    @frappe.whitelist()
    def update_recovery(self, row_name, recovered_qty=0, destroyed_qty=0,
                         status="In Progress", remarks=None, destruction_reason=None,
                         destruction_witnessed_by=None, destruction_date=None):
        """UC-30 step 6: cập nhật recovery của 1 affected_item row (allow_on_submit)."""
        self.check_permission("write")  # UX-V34-07: nút hành động cần quyền sửa
        if self.docstatus != 1:
            frappe.throw(_("Lệnh thu hồi chưa ban hành (hoặc đã đóng) — chỉ cập nhật thu hồi khi lệnh đang hiệu lực"))
        row = next((r for r in self.affected_items if r.name == row_name), None)
        if not row:
            frappe.throw(_("Không tìm thấy dòng {0} trong lệnh thu hồi — tải lại trang rồi thử lại").format(row_name))  # UX-R4-G2-07
        # UX-D4-10: số không âm, tổng thu hồi + hủy không vượt SL ảnh hưởng; hủy phải có lý do, người chứng kiến, ngày
        if flt(recovered_qty) < 0 or flt(destroyed_qty) < 0:
            frappe.throw(_("Số thu hồi / tiêu hủy không được âm"))
        if flt(recovered_qty) + flt(destroyed_qty) > flt(row.qty_dispensed) + 1e-9:
            from supplycore.utils.labels import qty_label  # UX-R3-G2-13
            frappe.throw(_("Thu hồi {0} + tiêu hủy {1} vượt số lượng ảnh hưởng {2}").format(
                qty_label(recovered_qty), qty_label(destroyed_qty), qty_label(row.qty_dispensed)))
        # UX-R9-G2-05: số đã hủy không giảm dưới SL trên phiếu hủy ĐÃ GHI SỔ của dòng; số đã thu không giảm khi phiếu trả NCC
        # đã lập (nháp / ghi sổ) — trước nút "Thu" đặt hủy = 0 ghi đè số đã xuất hủy, lệch tồn với phiếu trả NCC
        from supplycore.utils.labels import qty_label
        posted_d = self._posted_destroyed().get(row.name, 0)
        if flt(destroyed_qty) + 1e-9 < posted_d:
            frappe.throw(_("Dòng này đã có phiếu hủy ghi sổ {0} — số tiêu hủy không nhỏ hơn {1}. Muốn sửa thì hủy phiếu hủy trước.").format(
                ", ".join(self._write_off_list()), qty_label(posted_d)), title=_("Không giảm được số đã hủy"))
        if (self.return_pr and row.location_type == "Warehouse"
                and (frappe.db.get_value("SC Purchase Receipt", self.return_pr, "docstatus") or 0) < 2
                and flt(recovered_qty) + 1e-9 < flt(row.recovered_qty)):
            frappe.throw(_("Đã lập phiếu trả NCC {0} theo số thu hồi {1} — không giảm số thu hồi của dòng này. "
                           "Muốn sửa thì hủy / xóa phiếu trả NCC trước.").format(self.return_pr, qty_label(row.recovered_qty)),
                         title=_("Không giảm được số đã thu"))
        if flt(destroyed_qty) > 0:
            witness = destruction_witnessed_by or row.destruction_witnessed_by
            reason_d = destruction_reason or row.destruction_reason
            if not witness or not (reason_d or "").strip():
                frappe.throw(_("Ghi số tiêu hủy phải kèm lý do tiêu hủy và người chứng kiến"))
            if witness == frappe.session.user:
                frappe.throw(_("Người chứng kiến tiêu hủy phải khác người cập nhật"))
            # UX-RT-G2-02: người chứng kiến phải là tài khoản có thật, đang hoạt động
            if not frappe.db.get_value("User", witness, "enabled"):
                frappe.throw(_("Người chứng kiến {0} không phải tài khoản đang hoạt động").format(witness))
            row.destruction_witnessed_by, row.destruction_reason = witness, reason_d
            row.destruction_date = destruction_date or row.destruction_date or frappe.utils.today()
        row.recovered_qty = flt(recovered_qty)
        row.destroyed_qty = flt(destroyed_qty)
        row.status = status
        row.recovery_date = frappe.utils.today()
        row.recovered_by = frappe.session.user
        if remarks:
            row.remarks = remarks
        row.outstanding_qty = flt(row.qty_dispensed) - flt(row.recovered_qty) - flt(row.destroyed_qty)
        if row.status in ("Recovered", "Destroyed") and flt(row.outstanding_qty) > 1e-9:
            row.status = "In Progress"  # UX-R4-G2-07 / R3-G2-13: hủy / thu một phần (5/28) chưa phải "Đã hủy"
        row.db_update()
        # Recompute aggregate on parent
        self.reload()
        self._compute_summary()
        self.db_update()
        return {
            "outstanding_qty": flt(self.outstanding_qty),
            "resolution_pct": flt(self.recall_resolution_pct),
            "status": self.status,
        }

    @frappe.whitelist()
    def create_return_to_supplier(self):
        """UC-30 step 7: tạo SC Purchase Receipt is_return=1 cho qty thu hồi từ kho."""
        self.check_permission("write")  # UX-V34-07: nút hành động cần quyền sửa
        if self.docstatus != 1:
            frappe.throw(_("Lệnh thu hồi chưa ban hành — ban hành rồi mới lập phiếu trả NCC"))
        if self.return_pr:
            frappe.throw(_("Lệnh thu hồi đã có phiếu trả NCC {0}").format(self.return_pr))  # UX-R8-G2-07
        if not self.supplier:
            # UX-R8-G2-07: câu tiếng Việt (giữ mã lỗi để tra cứu)
            frappe.throw(_("Lô {0} chưa có nhà cung cấp — không lập phiếu trả NCC được. "
                           "Ghi nhà cung cấp cho lệnh thu hồi (hoặc cho lô) rồi thử lại. (Mã: SC-E-RCL-NO-SUPPLIER)").format(self.batch_no or ""))
        rows = [r for r in self.affected_items
                if r.location_type == "Warehouse" and flt(r.recovered_qty) > 0]
        if not rows:
            frappe.throw(_("Chưa có số lượng thu hồi về kho để trả NCC — ghi số đã thu ở các dòng kho trước (Mã: SC-E-RCL-NO-AFFECTED)"))  # UX-R9-G2-08
        uom = frappe.db.get_value("SC Item", self.item, "uom")
        # UX-D4-03: xuất từ kho đang thực giữ lô (thường là kho Biệt trữ sau khi ban hành), đơn giá = giá vốn lô
        from supplycore.utils.disposal import _valuation
        alloc = self._holding(sum(flt(r.recovered_qty) for r in rows))
        primary_wh = alloc[0][0]
        pr = frappe.new_doc("SC Purchase Receipt")
        pr.supplier = self.supplier
        pr.posting_date = frappe.utils.today()
        pr.to_warehouse = primary_wh
        pr.is_return = 1
        pr.return_reason = f"Thu hồi {self.name}: {self.recall_reason or ''}"[:140]  # UX-R2-G2-07
        # HDND-C-08 / TH-02: gắn phiếu nhập gốc của lô → giấy báo nợ lấy đơn giá chưa thuế + thuế suất của dòng hóa đơn gốc
        from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import batch_source_receipt
        src = batch_source_receipt(self.batch_no, self.supplier, sum(q for _w, q in alloc))
        if src and not frappe.db.exists("SC Purchase Receipt Item", {  # phiếu gốc nhập theo ĐVT quy đổi → không đối chiếu SL được
                "parent": src, "batch_no": self.batch_no, "conversion_factor": ["not in", [0, 1]]}):
            pr.return_against = src
        _bm = frappe.db.get_value("SC Batch", self.batch_no, ["supplier_batch_no", "expiry_date", "manufacturing_date"],
                                  as_dict=True) or {}
        for wh, q in alloc:
            pr.append("items", {
                "item": self.item,
                "batch_no": self.batch_no,
                # UX-R9-G2-08: dòng trả NCC ghi lô NCC + hạn dùng (đối chiếu với NCC)
                "supplier_batch_no": _bm.get("supplier_batch_no"),
                "expiry_date": _bm.get("expiry_date"),
                "manufacturing_date": _bm.get("manufacturing_date"),
                "warehouse": wh,
                "qty": q,
                "uom": uom,
                "rate": _valuation(self.item, wh, self.batch_no),
            })
        pr.flags.ignore_permissions = True
        pr.insert()
        self.db_set("return_pr", pr.name)
        self.db_set("resolution", "Return to Supplier")
        self.db_set("resolution_date", frappe.utils.today())
        return {"return_pr": pr.name, "url": f"/app/sc-purchase-receipt/{pr.name}"}

    def _holding(self, need):
        """UX-D4-02/03: [(kho, SL)] lấy từ các kho đang thực giữ lô (ưu tiên kho tạm Biệt trữ / Chờ hủy)."""
        from supplycore.utils.batch_status import stock_by_wh, wh_role, NORMAL
        stocks = sorted(stock_by_wh(self.batch_no), key=lambda s: (wh_role(s.warehouse) == NORMAL, -flt(s.qty)))
        out, left = [], flt(need)
        for st in stocks:
            if left <= 1e-9:
                break
            q = min(flt(st.qty), left)
            out.append((st.warehouse, q))
            left -= q
        if left > 1e-9 or not out:
            frappe.throw(_("Lô {0} chỉ còn {1} trong kho, không đủ {2} cần xử lý.").format(
                self.batch_no, f"{flt(need) - left:g}", f"{flt(need):g}"), title=_("Không đủ tồn"))
        return out

    def _holding_at(self, row_wh, need, taken):
        """UX-D4-02: [(kho, SL)] trong chính kho của dòng (kho đó hoặc kho tạm Biệt trữ / Chờ hủy của nó)."""
        from supplycore.utils.batch_status import stock_by_wh, wh_role, main_store, NORMAL
        store = main_store(row_wh)
        stocks = [s for s in stock_by_wh(self.batch_no)
                  if s.warehouse == row_wh or (store and main_store(s.warehouse) == store)]
        stocks.sort(key=lambda s: (wh_role(s.warehouse) == NORMAL, -flt(s.qty)))
        out, left = [], flt(need)
        for st in stocks:
            if left <= 1e-9:
                break
            q = min(flt(st.qty) - taken.get(st.warehouse, 0), left)
            if q <= 1e-9:
                continue
            out.append((st.warehouse, q))
            taken[st.warehouse] = taken.get(st.warehouse, 0) + q
            left -= q
        if left > 1e-9:
            frappe.throw(_("Lô {0} tại {1} chỉ còn {2}, không đủ {3} cần hủy.").format(
                self.batch_no, row_wh, f"{flt(need) - left:g}", f"{flt(need):g}"), title=_("Không đủ tồn"))
        return out

    @frappe.whitelist()
    def create_write_off(self):
        """UC-30 7a: tạo SC Stock Entry Material Issue purpose 'Write Off — Recall'.

        UX-D4-02: trừ hàng ở kho của từng dòng (kho đó / kho Biệt trữ của nó), mỗi kho một phiếu; ghi thêm số hủy
        sau thì lập phiếu cho phần chưa hủy (không giới hạn 1 phiếu / lệnh)."""
        import json
        self.check_permission("write")  # UX-V34-07: nút hành động cần quyền sửa
        if self.docstatus != 1:
            frappe.throw(_("Lệnh thu hồi chưa ban hành — ban hành rồi mới lập phiếu hủy"))
        frappe.db.sql("SELECT name FROM `tabSC Recall Notice` WHERE name = %s FOR UPDATE", self.name)
        self.reload()
        done = json.loads(self.write_off_rows or "{}")
        if self.write_off_entry and not done:
            # dữ liệu cũ (1 phiếu / lệnh): coi như đã hủy hết số ghi lúc đó
            done = {r.name: flt(r.destroyed_qty) for r in self.affected_items
                    if r.location_type == "Warehouse" and flt(r.destroyed_qty) > 0}
        todo = [(r, flt(r.destroyed_qty) - flt(done.get(r.name))) for r in self.affected_items
                if r.location_type == "Warehouse" and flt(r.destroyed_qty) - flt(done.get(r.name)) > 1e-9]
        if not todo:
            if self.write_off_entry:
                frappe.throw(_("Đã lập phiếu hủy cho toàn bộ số hủy đã ghi ({0})").format(", ".join(self._write_off_list())))
            frappe.throw(_("Chưa có số lượng tiêu hủy ở các dòng kho để lập phiếu hủy — ghi số hủy trước (Mã: SC-E-RCL-NO-AFFECTED)"))  # UX-R9-G2-08
        by_wh, taken = {}, {}
        for r, q in todo:
            if r.warehouse:
                alloc = self._holding_at(r.warehouse, q, taken)
            else:
                alloc = self._holding(q)
            for wh, qq in alloc:
                by_wh[wh] = by_wh.get(wh, 0) + qq
        uom = frappe.db.get_value("SC Item", self.item, "uom")
        names = []
        for wh, qty in by_wh.items():
            se = frappe.new_doc("SC Stock Entry")
            se.entry_type = "Material Issue"
            se.posting_date = frappe.utils.today()
            se.from_warehouse = wh
            # UX-R7-G2-06: mục đích tiếng Việt (trước: "Write Off — Recall …"); bắt đầu bằng "Hủy" → báo cáo nhập-xuất xếp vào xuất hủy
            se.purpose = _("Hủy hàng theo lệnh thu hồi {0}: {1}").format(self.name, (self.recall_reason or "")[:120])
            se.recall_notice = self.name
            se.append("items", {"item": self.item, "uom": uom, "batch": self.batch_no, "qty": qty})
            se.flags.ignore_permissions = True
            se.flags.sc_status_change = True  # UX-D4-02: xuất hủy lô đang khóa do chính lệnh thu hồi — tồn thực, không FEFO
            se.insert()
            se.submit()
            from supplycore.utils.disposal import post_disposal_gl  # UX-R4-G2-09: hạch toán như Đề nghị hủy
            post_disposal_gl("SC Stock Entry", se.name, flt(se.total_value), se.posting_date, _("Thu hồi {0}").format(self.name))
            names.append(se.name)
        for r, q in todo:
            done[r.name] = flt(done.get(r.name)) + q
        all_names = self._write_off_list() + names
        if not self.write_off_entry:
            self.db_set("write_off_entry", names[0])
        self.db_set("write_off_entries", "\n".join(all_names))
        self.db_set("write_off_rows", json.dumps(done))
        self.db_set("resolution", "Destroy")
        self.db_set("resolution_date", frappe.utils.today())
        return {"write_off_entry": names[0], "write_off_entries": names,
                "url": f"/app/sc-stock-entry/{names[0]}"}

    @frappe.whitelist()
    def audit_dispensings_in_period(self, start_date=None, end_date=None):
        """UC-30 ngoại lệ: list cấp phát giai đoạn recall để xử lý case
        không xác định khoa phòng đã nhận."""
        start_date = start_date or frappe.utils.add_days(frappe.utils.today(), -90)
        end_date = end_date or frappe.utils.today()
        rows = frappe.db.sql("""
            SELECT pd.name AS pd, pd.dispensing_date, pd.encounter_id, pd.ward,
                   pdi.batch, pdi.item, pdi.qty,
                   CASE WHEN pdi.batch IS NOT NULL THEN 1 ELSE 0 END AS has_batch_link
            FROM `tabSC PD Item` pdi
            JOIN `tabSC Patient Dispensing` pd ON pd.name = pdi.parent
            WHERE pd.docstatus = 1
              AND pdi.item = %(item)s
              AND pd.dispensing_date BETWEEN %(start)s AND %(end)s
            ORDER BY pd.dispensing_date DESC
        """, {"item": self.item, "start": start_date, "end": end_date}, as_dict=True)
        return {
            "dispensings": rows,
            "count": len(rows),
            "period": f"{start_date} → {end_date}",
            "item": self.item,
        }


def other_active_recall(batch_no, exclude=None):
    """UX-D4-01: lệnh thu hồi khác còn hiệu lực (đã ban hành, chưa hủy) trên cùng lô."""
    if not batch_no:
        return None
    return frappe.db.get_value("SC Recall Notice", {"batch_no": batch_no, "docstatus": 1, "name": ["!=", exclude or ""],
                                                    "status": ["!=", "Cancelled"]}, "name")
