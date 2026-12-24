"""SC Inventory Count Sheet — phiếu kiểm kê (M9, UC-27)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, today, now


class SCInventoryCountSheet(Document):

    def on_update(self):
        _sync_campaign_book_lines(self)

    def onload(self):
        """UX-R3-G2-04: đếm mù — người đếm lần 1 không thấy cờ "Đếm lại" của dòng mình đếm (cờ lộ ra tồn sổ có lệch hay không);
        người đếm lại (người khác) và quản lý vẫn thấy để làm việc."""
        if not self.get("blind_active"):
            return
        from supplycore.utils.stock_count import _is_manager
        if _is_manager():
            return
        me = frappe.session.user
        for r in self.items:
            if r.get("counted_by_1") == me and not r.get("counted_by_2"):
                r.needs_recount = 0

    def _mask_rows_for(self):
        """UX-R5-G2-03: đếm mù — tên dòng mà người dùng hiện tại là người đếm lần 1 và chưa phải người đếm lại
        (những dòng này phải che cờ / kết quả đếm lại, nếu không người đếm suy ra được dòng nào lệch sổ)."""
        if not self.get("blind_active"):
            return set()
        from supplycore.utils.stock_count import _is_manager
        if _is_manager():
            return set()
        me = frappe.session.user
        return {r.name for r in self.items if r.get("counted_by_1") == me and r.get("counted_by_2") != me}

    def as_dict(self, *args, **kwargs):
        # UX-R5-G2-03: che cả khi đọc qua REST / frappe.client.get (đều đi qua as_dict), không chỉ onload của giao diện
        d = super().as_dict(*args, **kwargs)
        # UX-R9-G2-08: cột "Vị trí" của bảng nhập đếm — mã ô đang giữ lô (chỉ mã, không số lượng)
        # UX-R10-G2-06: cả sau Hoàn tất (CSV / bảng phiếu đã chốt vẫn có cột vị trí kệ)
        if self.docstatus < 2 and self.warehouse and d.get("items") and not kwargs.get("no_child_table_fields"):
            try:
                from supplycore.utils.stock_count import lot_bin_codes
                codes = lot_bin_codes(self.warehouse, list({r.get("item") for r in d["items"] if r.get("item")}))
                for r in d["items"]:
                    r["bin_codes"] = codes.get((r.get("item"), r.get("batch") or "")) or ""
            except Exception:
                pass
        rows = self._mask_rows_for()
        if rows:
            for r in d.get("items") or []:
                if r.get("name") in rows:
                    r["needs_recount"] = 0
                    r["counted_by_2"] = None
                    r["recount_actual_qty"] = None
        # UX-R7-G2-03 (tạm, chờ BA xác nhận): đếm mù — người đếm lần 2 (người khác người đếm lần 1) không thấy số đếm lần 1,
        # để lần đếm lại độc lập (như che tồn sổ). Quản lý vẫn thấy; số trong DB giữ nguyên (validate khôi phục).
        hide1 = self._hide_first_count_rows()
        if hide1:
            for r in d.get("items") or []:
                if r.get("name") in hide1:
                    r["actual_qty"] = None
                    r["difference"] = None
                    r["variance_pct"] = None
                    r["variance_value"] = None
                    r["actual_qty_hidden"] = 1
        return d

    def before_print(self, settings=None):
        """UX-R9-G2-02 (R7-G2-03): bản in / printview đi thẳng từ đối tượng phiếu (không qua as_dict) → che như as_dict:
        đang đếm mù, người không phải quản lý không thấy số đếm lần 1 của người khác, cờ / kết quả đếm lại của dòng mình."""
        # UX-R12-G2-01: dùng hàm che chung (cũng gọi từ render mẫu tự cấu hình / xem trước)
        from supplycore.utils.stock_count import mask_blind_for_print
        mask_blind_for_print(self)

    def _mask_print_rows(self):
        rows, hide1 = self._mask_rows_for(), self._hide_first_count_rows()
        for r in self.items:
            if r.name in rows:
                r.needs_recount, r.counted_by_2, r.recount_actual_qty = 0, None, None
            if r.name in hide1:
                r.actual_qty = r.final_qty = None
                r.difference = r.variance_pct = r.variance_value = None
            r.system_qty = None  # tồn sổ chưa mở
        self.total_variance_qty = self.total_variance_value = None
        self.mismatched_items = None  # UX-R12-G2-01: số dòng chênh cũng lộ tồn sổ

    def _hide_first_count_rows(self):
        """UX-R7-G2-03: dòng đã có số đếm lần 1 của NGƯỜI KHÁC trong lúc đếm mù → che số lần 1 với người dùng hiện tại."""
        if not self.get("blind_active"):
            return set()
        from supplycore.utils.stock_count import _is_manager
        if _is_manager():
            return set()
        me = frappe.session.user
        return {r.name for r in self.items if r.get("counted_by_1") and r.get("counted_by_1") != me}

    def _check_count_bounds(self):
        """UX-R7-G2-02: số đếm quá lớn (quét nhầm mã vạch vào ô SL) → câu báo tiếng Việt, không lỗi tràn cột 500."""
        from supplycore.utils.stock_count import _check_count_max
        labels = {"actual_qty": _("SL thực tế"), "recount_actual_qty": _("SL đếm lại"),
                  "third_count_qty": _("SL đếm lần 3"), "damaged_qty": _("SL hỏng / hết hạn")}
        for r in self.items or []:
            for f, lb in labels.items():
                v = r.get(f)
                if v in (None, ""):
                    continue
                try:
                    fv = float(str(v).strip().replace(",", ".")) if isinstance(v, str) else float(v)
                except (TypeError, ValueError):
                    frappe.throw(_("Dòng {0}: {1} không hợp lệ: {2}").format(
                        r.idx, lb, frappe.utils.escape_html(str(v))[:40]), title=_("Số đếm không hợp lệ"))
                import math
                if math.isnan(fv) or math.isinf(fv):
                    frappe.throw(_("Dòng {0}: {1} không hợp lệ").format(r.idx, lb), title=_("Số đếm không hợp lệ"))
                _check_count_max(fv, _("Dòng {0}: {1}").format(r.idx, lb))
                if isinstance(v, str):
                    r.set(f, fv)

    def validate(self):
        if self.get("blind_active") and not self.is_new():  # UX-R3-G2-04: cờ Đếm lại bị che lúc tải — giữ giá trị trong DB
            old = {r.name: r for r in frappe.get_all("SC ICS Item", filters={"parent": self.name},
                                                     fields=["name", "needs_recount", "counted_by_1", "counted_by_2",
                                                             "recount_actual_qty", "actual_qty"])}
            me = frappe.session.user
            from supplycore.utils.stock_count import _is_manager
            mgr = _is_manager()
            for r in self.items:
                o = old.get(r.name)
                if not o:
                    continue
                # UX-R7-G2-03: số đếm lần 1 của người khác bị che lúc tải — giữ số trong DB, không coi là sửa lần 1
                if not mgr and o.counted_by_1 and o.counted_by_1 != me and r.get("actual_qty") in (None, ""):
                    r.actual_qty = o.actual_qty
                # UX-R5-G2-03: người đếm lần 1 nhận bản đã che kết quả đếm lại của người khác — giữ số trong DB
                if o.counted_by_2 and o.counted_by_2 != me and o.counted_by_1 == me and not r.get("counted_by_2"):
                    r.counted_by_2 = o.counted_by_2
                    if r.get("recount_actual_qty") in (None, 0, ""):
                        r.recount_actual_qty = o.recount_actual_qty
                if not r.get("counted_by_2"):
                    r.needs_recount = o.needs_recount
        # QAv3-BUG-M9-01: Block user submit value tùy ý vào summary fields.
        # Schema có read_only=1 nhưng Frappe Desk admin có thể bypass.
        # Lưu giá trị user submit để so sánh — nếu khác giá trị compute thì
        # user đã cố ghi đè → log audit.
        user_submitted = {
            "total_items": flt(self.total_items),
            "mismatched_items": flt(self.mismatched_items),
            "total_variance_qty": flt(self.total_variance_qty),
            "total_variance_value": flt(self.total_variance_value),
        }
        self._check_count_bounds()  # UX-R7-G2-02
        self._snapshot_system_qty_if_new()
        self._mark_counted_from_table()
        self._compute_variances()
        self._check_batch_on_variance()
        self._compute_summary()  # overwrite summary fields từ items
        for fname, user_val in user_submitted.items():
            computed = flt(self.get(fname))
            if user_val and abs(user_val - computed) > 0.01:
                frappe.log_error(
                    message=f"ICS {self.name}: user gửi {fname}={user_val} nhưng "
                            f"system compute={computed}. Đã overwrite.",
                    title="SC-E025 ICS_SUMMARY_TAMPERING",
                )
        if self.docstatus == 0 and not self.status:
            self.status = "Draft"

    def _mark_counted_from_table(self):
        """UX-V34-08: nhập SL đếm ở bảng chi tiết (không qua bảng nhập nhanh) cũng tính là đã đếm."""
        before = self.get_doc_before_save()
        if not before or self.docstatus != 0:
            return
        old = {r.name: r for r in before.items}
        user = frappe.session.user
        # UX-V67-01: "hàng ngoài sổ" chỉ khi phiếu đã bắt đầu đếm (hoặc thuộc đợt kiểm kê) và dòng do người dùng thêm tay;
        # nạp vật tư theo phạm vi / phiếu nháp chưa đếm thì giữ tồn sổ thật
        counting = (before.status not in (None, "", "Draft")) or bool(self.get("campaign"))
        found_in_count = counting and not self.flags.get("sc_auto_load")
        for r in self.items:
            o = old.get(r.name)
            if o is None and r.item and not found_in_count:
                if r.system_qty in (None, ""):
                    r.system_qty = self._get_system_qty(r.item, self.warehouse, r.batch)
                continue
            # UX-V57-02: dòng thêm tay trên phiếu đã mở = hàng ngoài sổ phát hiện khi đếm (như add_line)
            if o is None and r.item:
                # UX-V68-03: vật tư quản lý lô phải có lô (chọn lô có sẵn hoặc nhập số lô mới)
                if frappe.get_cached_value("SC Item", r.item, "has_batch_no") and not r.batch:
                    frappe.throw(_("Dòng {0}: {1} quản lý theo lô — chọn hoặc nhập số lô của hàng phát hiện khi đếm").format(
                        r.idx, r.item), title=_("Thiếu lô"))
                r.added_in_count = 1
                r.system_qty = 0
                r.uom = r.uom or frappe.get_cached_value("SC Item", r.item, "uom")
                if not flt(r.valuation_rate):
                    from supplycore.utils.disposal import _valuation
                    r.valuation_rate = (_valuation(r.item, self.warehouse, r.batch) if r.batch else 0) \
                        or self._get_last_valuation(r.item, self.warehouse)
                if r.actual_qty not in (None, "") and not r.is_counted:
                    r.is_counted = 1
                    r.counted_by_1 = r.counted_by_1 or user
                self.flags.sc_new_rows = True
                continue
            # UX-V69-01: ghi người đếm lần 1 mỗi khi SL đếm đổi (bảng nhập đếm gửi kèm is_counted=1 nên không dựa vào cờ đó)
            if o is not None and flt(r.actual_qty) != flt(o.actual_qty):
                r.is_counted = 1
                if not r.counted_by_1 or not o.is_counted:
                    r.counted_by_1 = user
            elif r.is_counted and not r.counted_by_1 and o is not None and not o.is_counted:
                r.counted_by_1 = user
            # UX-V36-09: lần đếm 2 nhập ở bảng chi tiết — cùng quy tắc với bảng nhập nhanh (F26-BR02)
            if o is not None and flt(r.recount_actual_qty) != flt(o.recount_actual_qty) and getattr(frappe.local, "request", None):
                # UX-V69-01: chưa rõ người đếm lần 1 thì coi người đang sửa là người đếm lần 1 → cũng chặn
                if (not r.counted_by_1 or r.counted_by_1 == user) and user != "Administrator":
                    frappe.throw(_("Dòng {0}: lần đếm 2 phải do một người khác với người đếm lần 1 ({1}) nhập").format(
                        r.idx, frappe.utils.get_fullname(r.counted_by_1 or user)), title=_("Cần người khác đếm lại"))
                r.counted_by_2 = user

    def before_submit(self):
        # UX-V32-03: không ghi sổ khi còn dòng chưa đếm (dòng chưa đếm sẽ bị coi như tồn bằng 0)
        uncounted = [str(r.idx) for r in self.items
                     if not r.is_counted and not r.third_count_qty and not r.recount_actual_qty and not flt(r.actual_qty)]
        if uncounted and not self.flags.from_campaign:
            frappe.throw(_("Còn {0} dòng chưa đếm (dòng {1}). Nhập số đếm — kể cả 0 nếu thực tế không còn — rồi mới ghi sổ.").format(
                len(uncounted), ", ".join(uncounted[:20])), title=_("Chưa đếm xong"))
        # UX-V68-02 (F26-BR02): dòng lệch vượt ngưỡng phải có người khác đếm lần 2 trước khi ghi sổ
        need = [str(r.idx) for r in self.items if r.needs_recount and not r.counted_by_2 and not flt(r.third_count_qty)]
        if need and not self.flags.from_campaign:
            frappe.throw(_("Còn {0} dòng lệch vượt ngưỡng chưa đếm lần 2 (dòng {1}). Nhờ một người khác đếm lại và nhập "
                           "\"SL đếm lần 2\" rồi mới ghi sổ.").format(len(need), ", ".join(need[:20])), title=_("Cần đếm lại"))
        if self.get("campaign") and not self.flags.from_campaign:  # F26: chốt qua đợt kiểm kê
            frappe.throw(_("Phiếu thuộc đợt kiểm kê {0} — chốt bằng nút \"Chốt đếm\" trên đợt").format(self.campaign))
        """UC-27 6a: third_count_qty yêu cầu manager_witness."""
        has_third = any(flt(r.third_count_qty) > 0 for r in self.items)
        if has_third and not self.manager_witness:
            frappe.throw(_("Đếm lần 3 phải có quản lý chứng kiến — chọn người ở ô \"Quản lý chứng kiến\""),
                         title=_("Thiếu người chứng kiến"))  # UX-R3-G2-13
        if has_third:  # UX-D4-13: người chứng kiến đúng vai (Trưởng phòng VT / Thủ kho trưởng) và khác người đếm
            w = self.manager_witness
            if w != "Administrator" and not ({"SupplyCore Manager", "System Manager"} & set(frappe.get_roles(w))):
                frappe.throw(_("Người chứng kiến đếm lần 3 ({0}) phải là Trưởng phòng Vật tư").format(w))
            counters = {self.counted_by} | {r.counted_by_1 for r in self.items} | {r.counted_by_2 for r in self.items}
            if w in counters - {None, ""}:
                frappe.throw(_("Người chứng kiến đếm lần 3 ({0}) phải khác người đã đếm lần 1 / lần 2").format(w))

    def on_submit(self):
        # Submit = đã đếm xong, đợi reconcile
        self.db_set("status", "Counted")

    @frappe.whitelist()
    def start_counting(self):
        """UC-27 step 4: chuyển ICS sang In Progress để track partial counting."""
        if self.docstatus != 0:
            frappe.throw(_("Chỉ start khi Draft"))
        self.db_set("status", "In Progress")
        return {"status": "In Progress"}

    @frappe.whitelist()
    def get_count_sheet_print_data(self, hide_system_qty: int = None):
        """UC-27 step 2: data in phiếu kiểm kê. Default ẩn system_qty."""
        hide = self.hide_system_qty if hide_system_qty is None else int(hide_system_qty)
        if self.get("blind_active"):
            hide = 1  # UX-R9-G2-02: đang đếm mù không mở tồn sổ qua bản in
        # UX-R9-G2-08: cột Vị trí có dữ liệu (mã ô đang giữ lô), ngày dd/mm/yyyy
        from supplycore.utils.stock_count import lot_bin_codes
        codes = lot_bin_codes(self.warehouse, list({r.item for r in self.items if r.item})) if self.items else {}
        items = []
        for r in self.items:
            row_data = {
                "item": r.item, "item_name": r.item_name, "uom": r.uom,
                "batch": r.batch,
                "bin_location": codes.get((r.item, r.batch or "")) or (
                    frappe.get_cached_value("Bin Location", r.bin_location, "bin_code") if r.bin_location else "") or "",
            }
            if not hide:
                row_data["system_qty"] = flt(r.system_qty)
            items.append(row_data)
        return {
            "name": self.name,
            "count_date": frappe.utils.formatdate(self.count_date, "dd/MM/yyyy") if self.count_date else "",
            "warehouse": self.warehouse,
            "planned_by": self.planned_by,
            "counted_by": self.counted_by,
            "count_scope": self.count_scope,
            "hide_system_qty": hide,
            "items": items,
            "url": f"/app/sc-inventory-count-sheet/{self.name}",
        }

    def before_cancel(self):
        # UX-V69-06: còn phiếu đối soát kho nháp lập từ phiếu này → xử lý phiếu đó trước (tránh hai phiếu khóa liên kết nhau)
        sr = self.get("stock_reconciliation")
        if sr and frappe.db.get_value("SC Stock Reconciliation", sr, "docstatus") == 0 \
                and frappe.db.get_value("SC Stock Reconciliation", sr, "status") != "Rejected":
            frappe.throw(_("Còn phiếu điều chỉnh tồn {0} (nháp) lập từ phiếu kiểm kê này. Trưởng phòng VT mở phiếu đối soát đó, bấm "
                           "\"Trưởng phòng VT từ chối\" (hoặc Xóa nháp), rồi mới hủy phiếu kiểm kê.").format(sr), title=_("Còn phiếu đối soát nháp"))
        # UX-V58-05: phiếu đếm thuộc đợt còn hiệu lực chỉ hủy qua "Hủy đợt"
        if self.get("campaign") and not self.flags.get("sc_campaign_cancel") \
                and frappe.db.get_value("SC Stock Count Campaign", self.campaign, "status") not in ("Đã hủy",):
            frappe.throw(_("Phiếu đếm thuộc đợt kiểm kê {0} — hủy qua nút \"Hủy đợt\" trên đợt.").format(self.campaign),
                         title=_("Không hủy được"))
        self.ignore_linked_doctypes = tuple(set(getattr(self, "ignore_linked_doctypes", ()) or ()) | {"SC Stock Count Campaign"})

    def on_cancel(self):
        self.db_set("status", "Cancelled")

    # ------------------------------------------------------------------
    def _snapshot_system_qty_if_new(self):
        """Lần đầu save: snapshot system_qty + valuation_rate từ SC SLE."""
        for row in self.items:
            if row.system_qty is None:  # chưa snapshot
                row.system_qty = self._get_system_qty(row.item, self.warehouse, row.batch)
            if not row.valuation_rate:
                row.valuation_rate = self._get_last_valuation(row.item, self.warehouse, row.batch)  # UX-R3-G2-01

    def _compute_variances(self):
        if self.get("blind_active"):  # F26-BR01: đang đếm mù — tồn sổ nằm trên đợt kiểm kê, chưa so chênh lệch
            return
        threshold = flt(self.recount_threshold_pct or 5)
        for row in self.items:
            # UX-V32-03: dòng chưa đếm không tính lệch (trước đây coi như đếm 0 → lệch 100%, cờ Đếm lại)
            if not row.is_counted and not row.third_count_qty and not row.recount_actual_qty and not flt(row.actual_qty):
                row.difference = row.variance_pct = row.variance_value = 0
                row.needs_recount = 0
                continue
            # UC-27 6a priority: third_count > recount > actual
            if row.third_count_qty:
                actual = flt(row.third_count_qty)
            elif row.recount_actual_qty:
                actual = flt(row.recount_actual_qty)
            else:
                actual = flt(row.actual_qty if row.actual_qty is not None else 0)
            row.difference = actual - flt(row.system_qty or 0)
            if flt(row.system_qty or 0) > 0:
                row.variance_pct = flt(row.difference) / flt(row.system_qty) * 100  # UX-V37-08: giữ dấu (thiếu = âm)
            else:
                row.variance_pct = (100 if flt(row.difference) > 0 else -100) if row.difference else 0
            # UX-V69-05: đã có người khác đếm lần 2 (hoặc đếm lần 3 có chứng kiến) → lệch được ghi nhận, tắt cờ "Đếm lại"
            row.needs_recount = 1 if (abs(flt(row.variance_pct)) > threshold and not row.counted_by_2
                                      and not flt(row.third_count_qty)) else 0
            row.variance_value = flt(flt(row.difference) * flt(row.valuation_rate or 0), 0)  # UX-R4-G2-06: tiền VND tròn đồng

    def _check_batch_on_variance(self):
        """UX-RT-G1-05 / D3-06: dòng vật tư quản lý lô có chênh lệch mà không ghi lô → không lưu / ghi sổ
        (trước đây ghi sổ thành tồn âm không lô)."""
        from supplycore.m9_stocktake.doctype.sc_stock_reconciliation.sc_stock_reconciliation import _legacy_loose_writedown  # UX-R4-G2-08
        bad = [f"{r.idx} ({r.item})" for r in self.items
               if r.item and not r.batch and abs(flt(r.difference)) > 1e-9
               and frappe.get_cached_value("SC Item", r.item, "has_batch_no") and not _legacy_loose_writedown(r)]
        if bad:
            frappe.throw(_("Dòng {0}: vật tư quản lý theo lô có chênh lệch nhưng chưa chọn lô — chọn lô cho dòng "
                           "(tách dòng theo từng lô nếu cần) rồi lưu lại. Tồn cũ chưa gắn lô chỉ được ghi giảm "
                           "khi đếm thiếu; đếm thừa phải ghi theo lô.").format(", ".join(bad[:20])), title=_("Thiếu lô"))

    def _compute_summary(self):
        self.total_items = len(self.items)
        self.mismatched_items = sum(1 for r in self.items if abs(flt(r.difference or 0)) > 0.01)
        self.total_variance_qty = sum(flt(r.difference or 0) for r in self.items)
        self.total_variance_value = sum(flt(r.variance_value or 0) for r in self.items)

    def _batch_valuation(self, item, batch):
        if not batch:
            return 0
        from supplycore.utils.disposal import _valuation
        return flt(_valuation(item, self.warehouse, batch))

    @staticmethod
    def _get_system_qty(item, warehouse, batch=None) -> float:
        sql = """
            SELECT COALESCE(SUM(qty_change), 0)
            FROM `tabSC Stock Ledger Entry`
            WHERE item = %s AND warehouse = %s AND is_cancelled = 0
        """
        params = [item, warehouse]
        if batch:
            sql += " AND batch = %s"
            params.append(batch)
        return flt(frappe.db.sql(sql, tuple(params))[0][0])

    @staticmethod
    def _get_last_valuation(item, warehouse, batch=None) -> float:
        if batch:  # UX-R3-G2-01: lô có giá vốn riêng — lấy giá vốn lô tại kho (bình quân phần đang tồn), không lấy giá lô khác
            from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import _source_valuation
            v = flt(_source_valuation(item, warehouse, batch))
            if v > 0:
                return v
        else:
            # UX-R4-G2-02: dòng không lô — giá vốn bình quân phần đang tồn không lô của vật tư tại kho (như báo cáo giá trị
            # tồn), không lấy giá của giao dịch cuối (phiếu chuyển vào/ra trong ngày có thể mang giá khác hẳn)
            for cond in ("AND IFNULL(batch, '') = ''", ""):
                q, v = frappe.db.sql(f"""SELECT SUM(qty_change), SUM(qty_change * valuation_rate)
                    FROM `tabSC Stock Ledger Entry` WHERE item = %s AND warehouse = %s AND is_cancelled = 0 {cond}""",
                                     (item, warehouse))[0]
                if flt(q) > 0 and flt(v) > 0:
                    return flt(v) / flt(q)
        rate = frappe.db.sql("""
            SELECT valuation_rate FROM `tabSC Stock Ledger Entry`
            WHERE item = %s AND warehouse = %s AND is_cancelled = 0
              AND valuation_rate > 0
            ORDER BY posting_date DESC, creation DESC LIMIT 1
        """, (item, warehouse))
        if rate:
            return flt(rate[0][0])
        # UX-V68-03: chưa từng có ở kho này → giá nhập gần nhất ở kho bất kỳ
        rate = frappe.db.sql("""SELECT valuation_rate FROM `tabSC Stock Ledger Entry` WHERE item = %s AND is_cancelled = 0
                                AND valuation_rate > 0 ORDER BY posting_date DESC, creation DESC LIMIT 1""", item)
        return flt(rate[0][0]) if rate else 0

    # ------------------------------------------------------------------
    # Action: auto-load items theo scope
    # ------------------------------------------------------------------
    @frappe.whitelist()
    def auto_load_items(self):
        """Tự nạp items đang có tồn kho > 0 ở warehouse, theo scope."""
        if self.docstatus != 0:
            frappe.throw(_("Chỉ load khi Draft"))

        params = {"wh": self.warehouse}
        scope_filter = ""
        if self.count_scope == "By Item Group" and self.item_group:
            scope_filter = "AND i.item_group = %(grp)s"
            params["grp"] = self.item_group

        rows = frappe.db.sql(f"""
            SELECT sle.item, i.item_name, sle.batch, i.uom,
                   SUM(sle.qty_change) AS qty
            FROM `tabSC Stock Ledger Entry` sle
            JOIN `tabSC Item` i ON i.name = sle.item
            WHERE sle.warehouse = %(wh)s AND sle.is_cancelled = 0
              {scope_filter}
            GROUP BY sle.item, sle.batch
            HAVING qty > 0
            ORDER BY sle.item, sle.batch
        """, params, as_dict=True)

        # Filter zone nếu count_scope=By Zone
        if self.count_scope == "By Zone" and self.bin_zone:
            zone_bins = frappe.get_all("Bin Location",
                {"warehouse": self.warehouse, "zone": self.bin_zone}, ["name"])
            if not zone_bins:
                frappe.throw(_("Không có vị trí kệ nào ở khu {0}").format(self.bin_zone))
            # UX-R9-G2-08: trước tính zone_bins mà không lọc — chỉ giữ (vật tư, lô) đang nằm ở ô thuộc khu này
            from supplycore.m4_wms.doctype.bin_location.bin_location import lot_bin_splits
            zb = {b.name for b in zone_bins}
            splits = lot_bin_splits(items=list({r.item for r in rows}), warehouse=self.warehouse) if rows else {}
            rows = [r for r in rows if any(b in zb and flt(q) > 1e-9 for b, q in
                                           ((splits.get((r.item, self.warehouse, r.batch or "")) or {}).get("bins") or {}).items())]

        self.items = []
        for r in rows:
            row_data = {
                "item": r.item, "item_name": r.item_name,
                "uom": r.uom, "batch": r.batch,
                "system_qty": flt(r.qty),
                # UX-V69-04: dòng có lô dùng giá vốn của lô
                "valuation_rate": self._batch_valuation(r.item, r.batch) or self._get_last_valuation(r.item, self.warehouse),
            }
            self.append("items", row_data)
        self.flags.sc_auto_load = True  # UX-V67-01
        self.save(ignore_permissions=True)
        return {"items_loaded": len(self.items)}

    # ------------------------------------------------------------------
    # Action: tạo SC Stock Reconciliation từ ICS đã Counted
    # ------------------------------------------------------------------
    @frappe.whitelist()
    def make_stock_reconciliation(self):
        from supplycore.utils.guards import need_create, need_write  # UX-R4-G4: kiểm quyền ngay trong hàm
        need_create("SC Stock Reconciliation", _("phiếu điều chỉnh tồn"))
        if self.docstatus != 1:
            frappe.throw(_("Phiếu kiểm kê phải ghi sổ (đã đếm xong) trước"))
        if self.status == "Reconciled" or self.stock_reconciliation:
            frappe.throw(_("Phiếu đếm đã có phiếu điều chỉnh tồn {0}").format(self.stock_reconciliation))
        # UX-V36-03: phiếu đếm thuộc đợt kiểm kê — điều chỉnh tồn do đợt tự lập sau khi hội đồng ký và duyệt
        if self.get("campaign") and not self.flags.get("from_campaign"):
            frappe.throw(_("Phiếu đếm thuộc đợt kiểm kê {0} — phiếu điều chỉnh tồn được lập tự động khi đợt được ký "
                           "biên bản và duyệt.").format(self.campaign), title=_("Không lập riêng"))

        diff_rows = [r for r in self.items if abs(flt(r.difference or 0)) > 0.01]
        if not diff_rows:
            frappe.throw(_("Không có dòng nào chênh lệch — không cần điều chỉnh tồn"))

        sr = frappe.new_doc("SC Stock Reconciliation")
        sr.posting_date = today()
        sr.count_sheet = self.name
        sr.warehouse = self.warehouse
        from supplycore.utils.stock_count import _sle_qty
        for r in diff_rows:
            # UX-D4-05: có phát sinh giữa lúc đếm và lúc lập phiếu → giữ nguyên chênh lệch lúc đếm (như đợt kiểm kê)
            now_qty = _sle_qty(r.item, self.warehouse, r.batch)
            sr.append("items", {
                "item": r.item, "uom": r.uom, "batch": r.batch,
                "bin_location": r.bin_location,
                "system_qty": flt(r.system_qty),
                "actual_qty": now_qty + flt(r.difference) if abs(now_qty - flt(r.system_qty)) > 0.0001 else final_count_qty(r),
                "difference": flt(r.difference),
                "valuation_rate": flt(r.valuation_rate),
                "amount_change": flt(r.variance_value),
                "reason": r.reason,
                "remarks": r.remarks,
            })
        sr.flags.ignore_permissions = True
        sr.insert()
        self.db_set("stock_reconciliation", sr.name)
        return sr.name


def final_count_qty(r):
    """Số đếm cuối của một dòng phiếu kiểm kê: lần 3 (có chứng kiến) > lần 2 (người khác) > lần 1."""
    if flt(r.get("third_count_qty")):
        return flt(r.third_count_qty)
    if r.get("counted_by_2") or flt(r.get("recount_actual_qty")):
        return flt(r.recount_actual_qty)
    return flt(r.actual_qty)


def _sync_campaign_book_lines(doc, method=None):
    """UX-V57-02: dòng ngoài sổ thêm tay → ghi vào sổ của đợt (tồn sổ 0) để chốt / điều chỉnh tính đúng."""
    camp = doc.get("campaign")
    if not camp or not doc.flags.get("sc_new_rows"):
        return
    c = frappe.get_doc("SC Stock Count Campaign", camp)
    have = {b.row for b in c.book_lines}
    added = False
    for r in doc.items:
        if r.added_in_count and r.name not in have:
            c.append("book_lines", {"sheet": doc.name, "row": r.name, "item": r.item, "batch": r.batch,
                                    "warehouse": doc.warehouse, "book_qty": 0, "valuation_rate": r.valuation_rate})
            added = True
    if added:
        c.flags.ignore_permissions = True
        c.save()
