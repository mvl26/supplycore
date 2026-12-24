"""SC Stock Entry — chứng từ di chuyển kho.

Submit → ghi SC Stock Ledger Entry (1 entry per item-warehouse-batch-bin).
Material Receipt: tạo +qty ở to_warehouse.
Material Issue: tạo -qty ở from_warehouse.
Material Transfer: tạo cả -qty (from) và +qty (to).
Cancel → tạo SLE đối ứng + đánh dấu is_cancelled.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, today


from supplycore.utils.item_master import stock_qty as _sq  # F08-BR03: sổ kho theo ĐVT gốc


def _source_valuation(item, warehouse, batch=None):
    """Đơn giá tồn kho nguồn của 1 item/lô — Moving Average từ SLE.

    BUG-003: Chuyển/Xuất kho phải kế thừa đơn giá đúng. Thứ tự fallback:
      1. SLE gần nhất của item+warehouse(+batch) với valuation > 0
      2. SLE gần nhất của item bất kỳ warehouse khác (cùng item, val > 0)
      3. SC Item.standard_rate (giá chuẩn)
      4. 0 (cuối cùng — caller phải kiểm tra)
    """
    if not item or not warehouse:
        return 0.0
    # UX-V34-03: bước 0 — bình quân gia quyền phần đang tồn (cả lớp giá 0) của lô / vật tư tại kho nguồn,
    # để hàng nhập giá 0 không "sinh" giá trị khi chuyển đi
    p0 = {"i": item, "w": warehouse, "b": batch}
    tot = frappe.db.sql(f"""
        SELECT SUM(qty_change), SUM(qty_change * valuation_rate) FROM `tabSC Stock Ledger Entry`
        WHERE item = %(i)s AND warehouse = %(w)s AND is_cancelled = 0 {"AND batch = %(b)s" if batch else ""}
    """, p0)
    if tot and flt(tot[0][0]) > 0 and flt(tot[0][1]) > 0:
        return flt(tot[0][1]) / flt(tot[0][0])
    # Bước 1: SLE cùng item+warehouse(+batch)
    conds = ["item = %(i)s", "warehouse = %(w)s", "is_cancelled = 0", "valuation_rate > 0"]
    params = {"i": item, "w": warehouse}
    if batch:
        conds.append("batch = %(b)s")
        params["b"] = batch
    v = frappe.db.sql(f"""
        SELECT valuation_rate FROM `tabSC Stock Ledger Entry`
        WHERE {' AND '.join(conds)}
        ORDER BY posting_date DESC, creation DESC LIMIT 1
    """, params)
    if v and flt(v[0][0]) > 0:
        return flt(v[0][0])

    # Bước 2: SLE cùng item ở warehouse khác — Moving Average toàn hệ thống
    v2 = frappe.db.sql("""
        SELECT valuation_rate FROM `tabSC Stock Ledger Entry`
        WHERE item = %s AND is_cancelled = 0 AND valuation_rate > 0
        ORDER BY posting_date DESC, creation DESC LIMIT 1
    """, item)
    if v2 and flt(v2[0][0]) > 0:
        return flt(v2[0][0])

    # Bước 3: PR rate gần nhất (đơn giá mua thực tế)
    pr = frappe.db.sql("""
        SELECT pri.rate FROM `tabSC Purchase Receipt Item` pri
        JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent
        WHERE pri.item = %s AND pr.docstatus = 1 AND pri.rate > 0
        ORDER BY pr.posting_date DESC LIMIT 1
    """, item)
    if pr and flt(pr[0][0]) > 0:
        return flt(pr[0][0])

    # Bước 4: PO rate gần nhất
    po = frappe.db.sql("""
        SELECT poi.rate FROM `tabSC Purchase Order Item` poi
        JOIN `tabSC Purchase Order` po ON po.name = poi.parent
        WHERE poi.item = %s AND po.docstatus = 1 AND poi.rate > 0
        ORDER BY po.transaction_date DESC LIMIT 1
    """, item)
    if po and flt(po[0][0]) > 0:
        return flt(po[0][0])

    return 0.0


ISSUE_TYPES = ("Material Issue", "Material Transfer")



def _fq(v):
    from supplycore.utils.printing import fmt_qty  # UX-R3-G1-06: 205 thay 205.0, kiểu Việt
    return fmt_qty(v)


def _min_balance_from(item, warehouse, batch, posting_date, posting_time=None, exclude_voucher=None):
    """UX-V31-D23-02: (tồn thấp nhất từ thời điểm ghi sổ trở đi, ngày đạt mức đó). None khi không có dòng sổ kho nào sau thời điểm này
    (tồn tại thời điểm = tổng tồn — đã kiểm ở trên)."""
    from frappe.utils import nowtime, to_timedelta
    ptime = to_timedelta(str(posting_time or nowtime()))
    cond, params = "", [item, warehouse, exclude_voucher or ""]
    if batch is not None:
        cond, params = " AND batch = %s", params + [batch]
    rows = frappe.db.sql(f"""SELECT posting_date, COALESCE(posting_time, '00:00:00') AS t, qty_change
        FROM `tabSC Stock Ledger Entry` WHERE item = %s AND warehouse = %s AND is_cancelled = 0
          AND voucher_no != %s{cond}
        ORDER BY posting_date, posting_time, creation, name""", params, as_dict=True)  # UX-R7-G3-05
    pdate = getdate(posting_date)
    bal, low, at, later = 0.0, None, pdate, False
    for r in rows:
        if (getdate(r.posting_date), to_timedelta(str(r.t))) <= (pdate, ptime):
            bal += flt(r.qty_change)
            continue
        if low is None:
            low, at = bal, pdate
        later = True
        bal += flt(r.qty_change)
        if bal < low:
            low, at = bal, r.posting_date
    return (low, at) if later else (None, None)


class SCStockEntry(Document):

    def _validate_links(self):
        # UX-R7-G1-03: v16 kiểm link trước before_validate → báo câu riêng về mã vật tư sai trước câu lõi
        from supplycore.utils.item_master import check_item_links
        check_item_links(self)
        super()._validate_links()


    def validate(self):
        from supplycore.utils.stock_count import check_doc_qty_max
        check_doc_qty_max(self)  # UX-R8-G2-03: SL quá lớn → câu tiếng Việt, không lỗi tràn cột 500
        self._validate_warehouses()
        self._validate_items_and_compute()
        self._validate_bin_consistency()
        self._enforce_fefo_rules()
        self._enforce_no_negative_stock()
        self._check_source_bin_stock()
        self._block_unusable_batches_for_dispensing()
        self._validate_dr_qty()

    def _check_source_bin_stock(self):
        """UX-R12-G2-05: dòng xuất / chuyển ghi ô nguồn (PDA "Lấy hàng từ ô", API, nhập Excel) → lúc ghi sổ kiểm tồn của lô
        tại đúng ô đó (lot_bin_splits — cùng nguồn với Tồn kho / hướng dẫn FEFO). Không đủ → chặn, nêu tồn thực của ô và
        gợi ý ô đang có hàng; không trừ lặng lẽ sang ô khác."""
        if self.docstatus != 1 or self.entry_type not in ("Material Issue", "Material Transfer") or not self.from_warehouse:
            return
        need = {}
        for r in self.items or []:
            if r.get("source_bin") and r.get("item") and _sq(r) > 0:
                k = (r.item, r.get("batch") or "", r.source_bin)
                need.setdefault(k, [0.0, r])[0] += _sq(r)
        if not need:
            return
        from supplycore.m4_wms.doctype.bin_location.bin_location import lot_bin_splits, ordered_bins
        splits = lot_bin_splits(items=list({k[0] for k in need}), warehouse=self.from_warehouse)
        code = lambda b: frappe.get_cached_value("Bin Location", b, "bin_code") or b
        for (item, batch, src), (q, r) in need.items():
            g = splits.get((item, self.from_warehouse, batch)) or {"bins": {}, "unplaced": 0}
            have = flt(g["bins"].get(src))
            if q <= have + 1e-9:
                continue
            uom = frappe.get_cached_value("SC Item", item, "uom") or ""
            others = [f"{code(b)} ({_fq(x)})" for b, x in ordered_bins(g["bins"]) if b != src and flt(x) > 1e-9]
            if flt(g.get("unplaced")) > 1e-9:
                others.append(_("chưa xếp ô ({0})").format(_fq(g["unplaced"])))
            hint = (_(" Lô này đang có ở: {0}.").format(", ".join(others)) if others
                    else _(" Lô này không còn ở ô nào khác của kho."))
            frappe.throw(_("Dòng {0}: ô {1} chỉ còn {2} {3} {4}{5} — không lấy được {6} {3}.{7} Chọn đúng ô đang giữ hàng, "
                           "hoặc để trống ô lấy hàng để hệ thống lấy theo hướng dẫn FEFO.").format(
                r.idx, code(src), _fq(have), uom, item, _(" lô {0}").format(batch) if batch else "", _fq(q), hint),
                title=_("Ô lấy hàng không đủ tồn"))

    def _validate_dr_qty(self):
        """UX-D3-03: phiếu xuất theo yêu cầu cấp phát không xuất vượt số đã duyệt (theo từng vật tư)."""
        dr = self._dispensing_request()
        if not dr or self.docstatus == 2:
            return
        from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import dr_issued_by_item
        approved = {}
        for r in frappe.get_all("SC DR Item", filters={"parent": dr}, fields=["item", "approved_qty"]):
            approved[r.item] = approved.get(r.item, 0) + flt(r.approved_qty)
        # UX-V31-Q4 (BA 22/12): xuất nhiều lần đến khi đủ SL duyệt — trừ phần các phiếu khác đã ghi sổ
        issued = dr_issued_by_item(dr, exclude=self.name)
        got = {}
        for r in self.items:
            got[r.item] = got.get(r.item, 0) + flt(r.qty)
        for item, q in got.items():
            if item not in approved:
                frappe.throw(_("{0} không có trong yêu cầu cấp phát {1}").format(item, dr), title=_("Ngoài yêu cầu"))
            left = approved[item] - issued.get(item, 0)
            if q > left + 1e-9:
                frappe.throw(_("{0}: xuất {1:g} vượt số còn được cấp {2:g} của yêu cầu {3} (duyệt {4:g}, đã xuất {5:g})").format(
                    item, q, max(left, 0), dr, approved[item], issued.get(item, 0)), title=_("Vượt số duyệt"))

    def _block_unusable_batches_for_dispensing(self):
        """UX-V69-03: phiếu xuất theo yêu cầu cấp phát không được xuất lô biệt trữ / tạm khóa / chưa đạt KCS."""
        if not str(self.get("purpose") or "").startswith("Dispensing Request "):
            return
        from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import batch_usable, usable_qty_at
        # UX-V70-01: vật tư quản lý lô mà để trống ô Lô → không xuất "chui" từ lô biệt trữ
        for r in self.items or []:
            if r.get("item") and not r.get("batch") and frappe.get_cached_value("SC Item", r.item, "has_batch_no"):
                src = r.get("s_warehouse") or self.get("from_warehouse")
                if src and usable_qty_at(r.item, src) <= 0:
                    frappe.throw(_("Dòng {0}: kho cấp không còn lô dùng được của {1} (lô biệt trữ / tạm khóa / chưa đạt KCS không xuất).")
                                 .format(r.idx, r.item), title=_("Không còn lô dùng được"))
                frappe.throw(_("Dòng {0}: {1} quản lý theo lô — chọn lô (theo hạn dùng sớm nhất trong các lô dùng được).")
                             .format(r.idx, r.item), title=_("Thiếu lô"))
        bad = [f"{r.batch} (dòng {r.idx})" for r in self.items or [] if r.get("batch") and not batch_usable(r.batch, self.from_warehouse)]
        if bad:
            frappe.throw(_("Không xuất cấp phát lô chưa dùng được (biệt trữ / tạm khóa / chưa đạt KCS): {0}. Chọn lô khác "
                           "hoặc xử lý trạng thái lô trước.").format(", ".join(bad)), title=_("Lô chưa dùng được"))

    def _from_in_transit(self):
        # UX-R6-G2-02: kho xuất là kho tạm "Đang chuyển" (hàng đang trên đường đến kho nhận)
        from supplycore.utils.batch_status import IN_TRANSIT, wh_role
        return wh_role(self.from_warehouse) == IN_TRANSIT

    def _guard_single_issue(self):
        """UX-D13-02: một yêu cầu cấp phát / yêu cầu chuyển kho chỉ ghi sổ MỘT phiếu xuất — khóa yêu cầu rồi kiểm lại."""
        dr = self._dispensing_request()
        if dr:
            from supplycore.utils.locking import locked_values  # UX-RT-G4-01: đọc bằng locking read
            v = locked_values("SC Dispensing Request", dr, ["status", "stock_entry"])
            st, se = v.get("status"), v.get("stock_entry")
            # UX-V31-Q4: cho xuất tiếp phần còn lại; đủ SL duyệt rồi thì không ghi sổ thêm phiếu
            if st == "Issued":
                frappe.throw(_("Yêu cầu cấp phát {0} đã cấp đủ số duyệt (phiếu {1}) — không ghi sổ thêm phiếu này (xóa phiếu nháp này).")
                             .format(dr, se or "—"), title=_("Đã cấp đủ"))
            self._validate_dr_qty()  # kiểm lại sau khi khóa yêu cầu (hai phiếu ghi sổ cùng lúc)
        tr = self.get("transfer_request")
        if tr and frappe.db.exists("SC Transfer Request", tr):
            from supplycore.utils.locking import locked_values, locked_first
            se = locked_values("SC Transfer Request", tr, ["stock_entry"]).get("stock_entry")
            if se and se != self.name and locked_first("SELECT docstatus FROM `tabSC Stock Entry` WHERE name = %s", (se,)) == 1:
                frappe.throw(_("Yêu cầu chuyển kho {0} đã có phiếu xuất {1} ghi sổ — không ghi sổ thêm phiếu này.")
                             .format(tr, se), title=_("Đã xuất kho"))

    def before_submit(self):
        self._guard_single_issue()
        # UX-V72-01 (UC-16 4a): phiếu có dòng "Bỏ qua FEFO" chỉ Trưởng phòng VT / Trưởng khoa Dược ghi sổ
        if any(r.get("fefo_override") and r.get("batch") for r in self.items or []):
            if not ({"SupplyCore Manager", "System Manager"} & set(frappe.get_roles())) and frappe.session.user != "Administrator":
                frappe.throw(_("Phiếu có dòng \"Bỏ qua FEFO\" — chỉ Trưởng phòng VT / Trưởng khoa Dược ghi sổ được. Nhờ Trưởng phòng mở phiếu và ghi sổ."),
                             title=_("Cần Trưởng phòng xác nhận"))
            if any(r.get("fefo_override") and r.get("batch") and not r.get("fefo_override_reason") for r in self.items):
                frappe.throw(_("Còn dòng tích \"Bỏ qua FEFO\" chưa ghi \"Lý do bỏ qua FEFO\"."), title=_("Thiếu lý do bỏ qua FEFO"))
        # F02-BR04: xuất/chuyển → người submit phải phụ trách kho xuất; nhập → kho nhập.
        # (Bước "xác nhận nhận" riêng cho chuyển kho thuộc F28, dùng assert_warehouse_scope(to_warehouse).)
        from supplycore.utils.scope import assert_warehouse_scope

        if self.entry_type == "Material Receipt":
            assert_warehouse_scope(self.to_warehouse, _("nhập kho"))
        elif self.from_warehouse and self.to_warehouse and self.entry_type == "Material Transfer" \
                and self._from_in_transit():
            # UX-R6-G2-02: chặng nhận từ kho "Đang chuyển" → kiểm phạm vi KHO NHẬN (F28-BR02), không theo kho trung gian
            assert_warehouse_scope(self.to_warehouse, _("nhận hàng vào kho"))
        elif self.from_warehouse:
            assert_warehouse_scope(self.from_warehouse, _("xuất kho"))

    def on_submit(self):
        self._post_stock_ledger()
        self._notify_linked_transfer_request("submit")
        self._log_fefo_override_audit()
        self._sync_dispensing_request("submit")

    def _dispensing_request(self):
        p = self.get("purpose") or ""
        name = p[len("Dispensing Request "):].strip() if p.startswith("Dispensing Request ") else None
        return name if name and frappe.db.exists("SC Dispensing Request", name) else None

    def _sync_dispensing_request(self, event):
        """UX-V23-02/03: phiếu xuất từ Yêu cầu cấp phát — ghi sổ thì cập nhật Đã cấp, Lô; hủy thì trả phần đã cấp.
        UX-V31-Q4 (BA 22/12): một yêu cầu xuất được nhiều phiếu đến khi đủ SL duyệt → tính lại từ mọi phiếu đã ghi sổ;
        trạng thái "Cấp một phần" / "Đã cấp đủ" (Issued); trường stock_entry trỏ phiếu ghi sổ gần nhất."""
        dr = self._dispensing_request()
        if not dr:
            return
        from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import sync_dr_issue
        sync_dr_issue(dr)
        if event == "submit":
            frappe.get_doc("SC Dispensing Request", dr)._notify_department()

    def before_cancel(self):
        # UX-V32-01: phiếu kho do chứng từ khác sinh ra (xác nhận nhận chuyển kho, biên bản kiểm nhập) chỉ đảo qua chứng từ đó
        if not self.flags.sc_status_change:
            for dt, label in (("SC Transfer Receipt", _("phiếu xác nhận nhận hàng")),
                              ("SC Receiving Inspection Record", _("biên bản kiểm nhập"))):
                owner = frappe.db.get_value(dt, {"docstatus": 1, "stock_entries": ["like", f'%"{self.name}"%']}, "name")
                if owner:
                    frappe.throw(_("Phiếu kho {0} do {1} {2} sinh ra — không hủy riêng. Xử lý chênh lệch bằng chứng từ đó "
                                   "(hủy {1} nếu được phép, hoặc lập phiếu điều chỉnh).").format(self.name, label, owner),
                                 title=_("Không hủy được"))
        # UX-V23-03: yêu cầu cấp phát trỏ tới phiếu này không chặn hủy — on_cancel trả yêu cầu về Đã duyệt
        self.ignore_linked_doctypes = tuple(set(getattr(self, "ignore_linked_doctypes", ()) or ()) | {"SC Dispensing Request"})
        # UX-R11-G2-05: phiếu hủy hàng của lệnh thu hồi hủy được trước lệnh (lệnh trỏ ngược tới phiếu không chặn);
        # on_cancel cập nhật lại lệnh thu hồi để sau đó hủy / lập lại phiếu hủy được
        if self.get("recall_notice"):
            self.ignore_linked_doctypes = tuple(set(self.ignore_linked_doctypes) | {"SC Recall Notice"})
        # UX-R07: báo bằng tiếng Việt TRƯỚC kiểm tra liên kết của Frappe (trước đây nối thêm câu tiếng Anh
        # "Cannot delete or cancel because … is linked with …")
        if self.get("transfer_request"):
            rc = frappe.db.get_value("SC Transfer Request", self.transfer_request, "sc_transfer_receipt")
            if rc and frappe.db.get_value("SC Transfer Receipt", rc, "docstatus") == 1:
                frappe.throw(_("Không hủy được phiếu xuất chuyển {0}: kho nhận đã xác nhận nhận hàng ({1}). "
                               "Chênh lệch xử lý bằng phiếu điều chỉnh hoặc phiếu chuyển trả.").format(self.name, rc),
                             title=_("Không hủy được"))
        # UX-V47-01 / V47-02: hàng phiếu này đưa vào kho / lô đã đi tiếp → không đảo (kể cả khi biên bản kiểm nhập hủy nó)
        from supplycore.utils.stock_guard import assert_reversible
        assert_reversible("SC Stock Entry", self.name, _("Phiếu kho"))

    def on_trash(self):
        # UX-V76-03: xóa phiếu chuyển NHÁP → gỡ liên kết trên yêu cầu chuyển kho để yêu cầu lập lại phiếu được
        # (kể cả yêu cầu đã hủy còn trỏ tới phiếu nháp mồ côi)
        if self.docstatus == 0:
            for tr in frappe.get_all("SC Transfer Request", filters={"stock_entry": self.name}, pluck="name"):
                frappe.db.set_value("SC Transfer Request", tr, "stock_entry", None, update_modified=False)

    def on_cancel(self):
        self._reverse_stock_ledger()
        if self.get("recall_notice"):  # UX-R4-G2-09: phiếu hủy theo lệnh thu hồi có bút toán hủy → đảo khi hủy phiếu
            from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
            SCGLEntry.cancel_voucher("SC Stock Entry", self.name)
            if frappe.db.exists("SC Recall Notice", self.recall_notice):  # UX-R11-G2-05
                frappe.get_doc("SC Recall Notice", self.recall_notice).on_write_off_cancelled(self)
        self._notify_linked_transfer_request("cancel")
        self._sync_dispensing_request("cancel")

    def _notify_linked_transfer_request(self, event: str):
        """Update linked SC Transfer Request status (M6 luân chuyển nội bộ)."""
        if not self.get("transfer_request"):
            return
        try:
            from supplycore.m6_transfer.doctype.sc_transfer_request.sc_transfer_request import (
                update_tr_on_se_submit, update_tr_on_se_cancel,
            )
            if event == "submit":
                update_tr_on_se_submit(self)
            elif event == "cancel":
                update_tr_on_se_cancel(self)
        except Exception as e:
            frappe.log_error(message=f"M6 TR sync failed SE={self.name}: {e}",
                              title="M6 TR sync")

    # ------------------------------------------------------------------
    def _validate_warehouses(self):
        if self.entry_type in ("Material Issue", "Material Transfer") and not self.from_warehouse:
            frappe.throw(_("Cần from_warehouse cho {0}").format(self.entry_type))
        if self.entry_type in ("Material Receipt", "Material Transfer") and not self.to_warehouse:
            frappe.throw(_("Cần to_warehouse cho {0}").format(self.entry_type))
        # QAv3-BUG-M6-01: cùng kho nguồn/đích → bút toán ảo
        if self.from_warehouse == self.to_warehouse and self.entry_type == "Material Transfer":
            frappe.throw(_(
                "SC-E024 SAME_WAREHOUSE: Material Transfer phải có from_warehouse "
                "({0}) KHÁC to_warehouse. Chuyển trong cùng kho tạo bút toán ảo."
            ).format(self.from_warehouse),
                title="SC-E024 SAME_WAREHOUSE")

    def _validate_items_and_compute(self):
        total_qty = 0
        total_value = 0
        for row in self.items:
            if flt(row.qty) <= 0:  # UX-D3-07
                frappe.throw(_("Dòng {0} ({1}): số lượng phải lớn hơn 0").format(row.idx, row.item), title=_("Số lượng không hợp lệ"))
            # Đơn giá theo tồn kho nguồn của lô — Chuyển/Xuất kho không nhập tay
            # UX-V34-03: chuyển / xuất luôn theo giá vốn kho nguồn (không nhận giá gõ tay)
            if self.entry_type in ("Material Transfer", "Material Issue") and self.docstatus == 0 \
                    and not self.flags.get("keep_rates"):
                row.valuation_rate = _source_valuation(row.item, self.from_warehouse, row.batch) or flt(row.valuation_rate)
            if self.entry_type == "Material Receipt" and flt(row.valuation_rate) <= 0 \
                    and getattr(frappe.local, "request", None):
                frappe.throw(_("Dòng {0} ({1}): nhập đơn giá nhập kho (lớn hơn 0) — giá trị tồn và giá xuất về sau tính theo đơn giá này.")
                             .format(row.idx, row.item), title=_("Thiếu đơn giá"))
            row.amount = _sq(row) * flt(row.valuation_rate)  # F08-BR03: đơn giá theo ĐVT gốc
            total_qty += _sq(row)
            total_value += flt(row.amount)
            # Batch phải thuộc đúng item
            if row.batch:
                batch_item = frappe.db.get_value("SC Batch", row.batch, "item")
                if batch_item and batch_item != row.item:
                    frappe.throw(_("Dòng {0}: lô {1} không thuộc vật tư {2}")
                                 .format(row.idx, row.batch, row.item))
            # has_batch_no = 1 → bắt buộc nhập batch khi NHẬP MỚI hàng.
            # Chuyển/Xuất kho di chuyển tồn sẵn có → tồn cũ chưa gắn lô vẫn cho đi.
            has_batch = frappe.db.get_value("SC Item", row.item, "has_batch_no")
            if (has_batch and not row.batch
                    and self.entry_type not in ("Material Transfer", "Material Issue")):
                frappe.throw(_("Dòng {0}: {1} quản lý theo lô — chọn hoặc nhập số lô").format(row.idx, row.item), title=_("Thiếu lô"))
            # UX-D7-02 / D3-06: chuyển / xuất vật tư quản lý lô mà để trống lô chỉ được với tồn cũ CHƯA gắn lô (nhập trước khi
            # bật quản lý lô); còn lại phải chọn lô — tránh trừ "chui" vào tổng tồn làm lệch tồn từng lô
            if (has_batch and not row.batch and self.entry_type in ("Material Transfer", "Material Issue")
                    and self.from_warehouse and not self.flags.sc_status_change):
                from supplycore.m6_transfer.doctype.sc_transfer_request.sc_transfer_request import _batchless_stock
                need = sum(_sq(r) for r in self.items if r.item == row.item and not r.batch)
                if need > _batchless_stock(row.item, self.from_warehouse) + 1e-9:
                    frappe.throw(_("Dòng {0}: {1} quản lý theo lô — chọn lô cần xuất (tồn chưa gắn lô tại {2} không đủ {3:g}).")
                                 .format(row.idx, row.item, self.from_warehouse, need), title=_("Thiếu lô"))
        self.total_qty = total_qty
        self.total_value = total_value

    def _validate_bin_consistency(self):
        for row in self.items:
            for fld, wh_fld in (("source_bin", "from_warehouse"), ("target_bin", "to_warehouse")):
                bin_name = row.get(fld)
                if not bin_name:
                    continue
                bin_data = frappe.db.get_value("Bin Location", bin_name,
                                                ["warehouse", "enabled", "is_quarantine"], as_dict=True)
                if not bin_data:
                    continue
                wh = self.get(wh_fld)
                if wh and bin_data.warehouse != wh:
                    frappe.throw(_("Dòng {0}: vị trí {2} ({1}) không thuộc {3}")
                                 .format(row.idx, _("vị trí lấy") if fld == "source_bin" else _("vị trí cất"), bin_name, wh))
                if not bin_data.enabled:
                    frappe.throw(_("Dòng {0}: vị trí {1} đã ngừng sử dụng").format(row.idx, bin_name))
                if fld == "source_bin" and bin_data.is_quarantine:
                    frappe.msgprint(_("Dòng {0}: vị trí lấy hàng {1} là khu biệt trữ — chỉ xuất sau khi KCS đạt")
                                     .format(row.idx, bin_name), indicator="orange", alert=True)

    # ------------------------------------------------------------------
    # M5 FEFO enforcement
    # ------------------------------------------------------------------
    def _enforce_fefo_rules(self):
        # UX-D14-01: lúc ghi sổ vẫn kiểm lô hết hạn / bị khóa (phiếu nháp cũ có thể chứa lô đã hết hạn hoặc vừa bị khóa);
        # thứ tự FEFO chỉ kiểm lúc lập / lưu nháp
        if self.docstatus == 2:
            return
        submitting = self.docstatus == 1
        if self.flags.sc_status_change:  # F23/F24: chuyển lô hết hạn / bị khóa sang kho tạm, xuất hủy — không áp FEFO
            return
        if self.entry_type not in ISSUE_TYPES:
            return

        today_d = getdate(today())
        selected = {}
        for row in self.items:
            if row.batch and row.item and self.from_warehouse:
                key = (row.item, self.from_warehouse)
                selected.setdefault(key, set()).add(row.batch)

        for row in self.items:
            if not (row.batch and row.item and self.from_warehouse):
                continue
            batch = frappe.db.get_value("SC Batch", row.batch,
                                         ["expiry_date", "blocked", "block_reason"], as_dict=True)
            if not batch:
                continue
            if batch.expiry_date and getdate(batch.expiry_date) < today_d:
                frappe.throw(_("Lô {0} đã hết hạn ({1}) — không xuất được.").format(row.batch, frappe.utils.formatdate(batch.expiry_date)),
                             title="SC-E003 EXPIRY_TOO_CLOSE")
            # UX-R4-G2-03: phiếu chuyển nội bộ do chứng từ đổi trạng thái lô sinh ra (vd. hủy lệnh thu hồi trả hàng từ Biệt trữ)
            if batch.blocked and not self.recall_notice and not (self.flags.sc_status_change and self.entry_type == "Material Transfer"):
                frappe.throw(_("Lô {0} đang bị khóa{1} — không xuất được. Chọn lô khác hoặc xử lý trạng thái lô trước.").format(  # UX-RT-G4-06
                    row.batch, (" (" + batch.block_reason + ")") if batch.block_reason else _(" (chưa ghi lý do khóa)")),
                             title="SC-E008 BATCH_RECALLED")
            if not batch.expiry_date or submitting:
                continue

            # Material Transfer giữa kho nội bộ: stock chưa rời hệ thống,
            # FEFO chỉ enforce khi cấp phát (Material Issue).
            if self.entry_type == "Material Transfer":
                continue

            used = selected.get((row.item, self.from_warehouse), set())
            earlier = frappe.db.sql("""
                SELECT b.name AS batch, b.expiry_date,
                       COALESCE(SUM(sle.qty_change), 0) AS qty
                FROM `tabSC Batch` b
                LEFT JOIN `tabSC Stock Ledger Entry` sle
                    ON sle.batch = b.name AND sle.warehouse = %(wh)s AND sle.is_cancelled = 0
                WHERE b.item = %(item)s
                  AND b.disabled = 0
                  AND COALESCE(b.blocked, 0) = 0
                  AND IFNULL(b.qc_status, '') IN ('', 'Accepted', 'Conditional')  -- UX-R9-G2-01 = batch_status.USABLE_QC
                  AND b.name != %(curr)s
                  AND b.expiry_date IS NOT NULL
                  AND b.expiry_date < %(curr_exp)s
                  AND b.expiry_date >= CURDATE()
                GROUP BY b.name, b.expiry_date
                HAVING qty > 0
                ORDER BY b.expiry_date ASC LIMIT 5
            """, {"wh": self.from_warehouse, "item": row.item,
                  "curr": row.batch, "curr_exp": batch.expiry_date}, as_dict=True)

            from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import batch_usable as _bu
            # UX-V71-02: lô không dùng được tại kho này (biệt trữ…) không tính là "lô hạn sớm hơn"
            unused_earlier = [b for b in earlier if b.batch not in used and _bu(b.batch, self.from_warehouse)]
            if not unused_earlier:
                continue

            if not row.fefo_override:
                strict = _is_fefo_strict()
                msg = _("Dòng {0} ({1}, lô {2}): còn lô hạn dùng sớm hơn — {3}").format(
                    row.idx, row.item, row.batch,
                    ", ".join(f"{b.batch} (hạn {frappe.utils.formatdate(b.expiry_date, 'dd/MM/yyyy')})" for b in unused_earlier[:3])
                )
                if strict:  # UX-V71-02: câu báo theo nhãn giao diện
                    frappe.throw(msg + "\n" + _("Chọn lô hạn sớm hơn, hoặc tích \"Bỏ qua FEFO\" và ghi \"Lý do bỏ qua FEFO\"."),
                                 title=_("Xuất không theo hạn dùng"))
                else:
                    frappe.msgprint(msg, indicator="orange", alert=True)
            elif not row.fefo_override_reason:
                frappe.throw(_("Dòng {0}: đã tích \"Bỏ qua FEFO\" — ghi \"Lý do bỏ qua FEFO\".").format(row.idx),
                             title=_("Thiếu lý do bỏ qua FEFO"))

        # UC-16 4a: kiểm vai trò Trưởng phòng chuyển sang before_submit (UX-V72-01) — thủ kho lưu nháp được, chỉ không ghi sổ được

    # ------------------------------------------------------------------
    # SLE posting
    # ------------------------------------------------------------------
    def _post_stock_ledger(self):
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        for row in self.items:
            if self.entry_type == "Material Receipt":
                SCStockLedgerEntry.post(
                    item=row.item, warehouse=self.to_warehouse,
                    qty_change=_sq(row), valuation_rate=flt(row.valuation_rate),
                    voucher_type="SC Stock Entry", voucher_no=self.name, voucher_detail_no=row.name,
                    batch=row.batch, bin_location=row.target_bin,
                    posting_date=self.posting_date, posting_time=self.posting_time,
                )
            elif self.entry_type in ("Material Issue", "Material Transfer"):
                # UX-R11-G2-01: dòng không ghi ô nguồn → ghi sổ theo đúng các ô của hướng dẫn lấy hàng FEFO (pick_plan)
                for src_bin, q in self._source_bin_plan(row):
                    SCStockLedgerEntry.post(
                        item=row.item, warehouse=self.from_warehouse,
                        qty_change=-q, valuation_rate=flt(row.valuation_rate),
                        voucher_type="SC Stock Entry", voucher_no=self.name, voucher_detail_no=row.name,
                        batch=row.batch, bin_location=src_bin or None,
                        posting_date=self.posting_date, posting_time=self.posting_time,
                    )
            if self.entry_type == "Material Transfer":
                SCStockLedgerEntry.post(
                    item=row.item, warehouse=self.to_warehouse,
                    qty_change=_sq(row), valuation_rate=flt(row.valuation_rate),
                    voucher_type="SC Stock Entry", voucher_no=self.name, voucher_detail_no=row.name,
                    batch=row.batch, bin_location=row.target_bin,
                    posting_date=self.posting_date, posting_time=self.posting_time,
                )

    def _source_bin_plan(self, row):
        """UX-R11-G2-01: [(ô nguồn, SL kho)] của một dòng xuất / chuyển.

        Dòng đã ghi ô nguồn → một dòng sổ ở ô đó. Không ghi ô (xuất theo lô, lấy theo hướng dẫn FEFO) → chia theo
        pick_plan trên tồn ô hiện tại của lô (cùng quy tắc với fefo_pick_guide), để tồn ô sau khi xuất khớp kệ thật.
        """
        qty = _sq(row)
        if row.source_bin or not row.batch or qty <= 0:
            return [(row.source_bin, qty)]
        from supplycore.m4_wms.doctype.bin_location.bin_location import lot_bin_splits, pick_plan
        g = lot_bin_splits(items=[row.item], warehouse=self.from_warehouse, batch=row.batch).get(
            (row.item, self.from_warehouse, row.batch))
        if not g or not g["bins"]:
            return [(None, qty)]
        return pick_plan(g["unplaced"], g["bins"], qty)

    def _reverse_stock_ledger(self):
        """Cancel: insert SLE đối ứng + đánh dấu original is_cancelled."""
        sles = frappe.get_all(
            "SC Stock Ledger Entry",
            filters={"voucher_type": "SC Stock Entry", "voucher_no": self.name, "is_cancelled": 0},
            fields=["name", "item", "warehouse", "batch", "bin_location",
                    "qty_change", "valuation_rate"],
        )
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        for s in sles:
            SCStockLedgerEntry.post(
                item=s.item, warehouse=s.warehouse, qty_change=-flt(s.qty_change),
                valuation_rate=flt(s.valuation_rate),
                voucher_type="SC Stock Entry", voucher_no=self.name,
                voucher_detail_no=s.name + "-CANCEL",
                batch=s.batch, bin_location=s.bin_location,
                remarks=f"Cancel của SLE {s.name}",
            )
            frappe.db.set_value("SC Stock Ledger Entry", s.name, "is_cancelled", 1)
            # Cặp gốc + đối ứng cùng is_cancelled = 1: tổng (lọc is_cancelled = 0) không bị trừ hai lần
            frappe.db.sql("UPDATE `tabSC Stock Ledger Entry` SET is_cancelled = 1 WHERE voucher_detail_no = %s",
                          (s.name + "-CANCEL",))


    # ------------------------------------------------------------------
    # BUG-001: chặn tồn kho âm + BUG-002: dùng available_qty
    # ------------------------------------------------------------------
    def _enforce_no_negative_stock(self):
        """Block submit nếu sau giao dịch xuất kho tồn khả dụng < 0.

        Áp dụng cho Material Issue + Material Transfer (only from_warehouse).
        Cộng dồn qty theo item+batch trong cùng SE để tránh double-debit khi
        có nhiều dòng cùng item.
        """
        # UX-D13-01: kiểm cả lúc ghi sổ (validate khi submit chạy với docstatus = 1) — trước đây chỉ kiểm lúc nháp,
        # hai phiếu nháp cùng lấy một lượng tồn vẫn ghi sổ được và làm âm kho
        if self.docstatus == 2:
            return
        if self.entry_type not in ISSUE_TYPES:
            return
        if not self.from_warehouse:
            return
        if self.docstatus == 1:  # khóa theo mặt hàng để hai phiếu ghi sổ đồng thời xếp hàng, phiếu sau thấy tồn đã trừ
            items = sorted({r.item for r in self.items if r.item})
            if items:
                frappe.db.sql("SELECT name FROM `tabSC Item` WHERE name IN %s ORDER BY name FOR UPDATE", (tuple(items),))

        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry

        # Gộp qty theo (item, batch) trong cùng SE
        demand = {}
        for row in self.items:
            key = (row.item, row.batch or None)
            demand[key] = demand.get(key, 0) + _sq(row)

        for (item, batch), need in demand.items():
            # F23: chuyển giữa kho tạm / đổi trạng thái lô → tồn thực tế (lô ở kho tạm vốn không "khả dụng")
            from supplycore.utils.batch_status import is_usable
            lock = self.docstatus == 1  # UX-RT-G4-01: locking read — thấy dòng sổ kho của phiếu vừa ghi sổ trước
            avail = (SCStockLedgerEntry.get_available_qty(item, self.from_warehouse, batch, for_update=lock)
                     if is_usable(self.from_warehouse) and not self.flags.sc_status_change
                     else SCStockLedgerEntry.get_qty(item, self.from_warehouse, batch, for_update=lock))
            if need > avail:
                batch_label = f" lô {batch}" if batch else ""
                frappe.throw(
                    _("Không đủ tồn khả dụng cho {0}{1} tại {2}: "
                      "cần {3}, còn {4} (không tính lô chờ kiểm nhập, không đạt hoặc bị khóa).")
                    .format(item, batch_label, __import__("supplycore.utils.labels", fromlist=["wh_label"]).wh_label(self.from_warehouse), _fq(need), _fq(avail)),  # UX-R2-G4-06 / UX-R3-G1-06
                    title=_("Không đủ tồn kho (Mã: SC-E010)"),  # UX-R10-G2-08
                )
            # UX-V31-D23-02: phiếu ghi lùi ngày — tồn TẠI NGÀY GHI SỔ (và mọi thời điểm sau đó) phải đủ.
            # Trước đây chỉ so tổng tồn hiện tại → xuất ngày 05/12 trước phiếu nhập ngày 15/12 vẫn qua, sổ kho âm
            # giữa kỳ rồi để lại chênh lệch giá trị khi nhập bù.
            low, at = _min_balance_from(item, self.from_warehouse, batch, self.posting_date or today(),
                                        self.posting_time, exclude_voucher=self.name)
            if low is not None and need > low + 1e-9:
                batch_label = f" lô {batch}" if batch else ""
                frappe.throw(
                    _("Không đủ tồn cho {0}{1} tại {2} vào ngày ghi sổ {3}: cần {4}, tồn thấp nhất từ ngày này "
                      "là {5} (ngày {6}). Hàng nhập sau ngày ghi sổ — chọn ngày ghi sổ từ ngày nhập hàng.")
                    .format(item, batch_label, __import__("supplycore.utils.labels", fromlist=["wh_label"]).wh_label(self.from_warehouse),
                            frappe.utils.formatdate(self.posting_date or today(), "dd/MM/yyyy"), _fq(need), _fq(max(low, 0)),
                            frappe.utils.formatdate(at, "dd/MM/yyyy")),
                    title=_("Không đủ tồn kho (Mã: SC-E010)"),  # UX-R10-G2-08
                )

    def _log_fefo_override_audit(self):
        """UC-16 4a: record approver + insert Frappe Comment để audit override."""
        for row in self.items:
            if row.fefo_override and row.batch:
                row.db_set("fefo_override_approved_by", frappe.session.user)
                row.db_set("fefo_override_approved_at", frappe.utils.now())
                try:
                    self.add_comment(
                        "Comment",
                        text=(f"<b>FEFO Override</b> — row {row.idx} batch {row.batch}: "
                              f"{frappe.utils.escape_html(row.fefo_override_reason or '')}"),
                    )
                except Exception as e:
                    frappe.log_error(message=str(e)[:500], title="UC-16 fefo_override audit")


def _is_fefo_strict():
    """Resolve FEFO strict mode từ SupplyCore Settings (F01-BR03: đã gộp enforce_fefo)."""
    from supplycore.utils.settings import fefo_strict

    return fefo_strict()
