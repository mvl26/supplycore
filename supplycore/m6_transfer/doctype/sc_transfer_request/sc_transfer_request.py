"""SC Transfer Request — Phiếu yêu cầu luân chuyển nội bộ (M6, UC-18).

Luồng:
  Draft → submit → Approved → make_stock_entry → SE Material Transfer draft
  → SE submit → TR.status = Received (tồn kho đã chuyển thực sự)
  → SE cancel → TR.status revert → Approved
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, today, now


class SCTransferRequest(Document):

    def on_update(self):
        from supplycore.utils.urgent_request import on_update as _urgent_on_update
        _urgent_on_update(self)  # UX-V31-D22-03: báo thủ kho ngay khi có yêu cầu khẩn

    def validate(self):
        from supplycore.utils.stock_count import check_doc_qty_max
        check_doc_qty_max(self)  # UX-R8-G2-03: SL quá lớn → câu tiếng Việt, không lỗi tràn cột 500
        self._guard_import_source()  # UX-V31-D22-01
        from supplycore.utils.urgent_request import validate as _urgent_validate
        _urgent_validate(self)  # UX-V31-D22-03: cờ khẩn + lý do khẩn
        # UC-18B: phiếu nhập từ HIS có dòng lỗi được tạo dạng staging Draft —
        # bỏ qua các check cứng (kho/ngày/tồn) để lưu được phiếu nháp kèm dòng
        # lỗi cho user sửa tay. Khi user sửa & save lại (không còn flag) hoặc
        # submit → validation đầy đủ áp dụng như luồng UC-18 chuẩn.
        if self.flags.get("his_import_staging"):
            self._compute_total()
            self.status = "Draft"
            return
        # HIS ghi nhận việc đã xuất bên HIS; phiếu bù tủ trực sinh từ cơ số đã duyệt (F29) → không duyệt lại
        if self.import_source == "HIS Import" or self.flags.from_cabinet:
            self.flags.ignore_approval = True
        self._validate_warehouses()
        self._validate_dates()
        for r in self.items:  # UX-D3-07
            if flt(r.requested_qty) <= 0:
                frappe.throw(_("Dòng {0} ({1}): SL yêu cầu phải lớn hơn 0").format(r.idx, r.item), title=_("Số lượng không hợp lệ"))
        self._fill_available_qty()
        self._compute_total()
        self._detect_cross_tier()
        from supplycore.utils.transfer_receipt import tr_validate
        tr_validate(self)  # F28: một bước / hai bước qua kho Đang chuyển
        if self.docstatus == 0:
            self.status = "Draft"

    def _guard_import_source(self):
        """UX-V31-D22-01: import_source = "HIS Import" bỏ qua bước duyệt — chỉ luồng nhập HIS ở server được đặt.
        Giá trị client gửi lên bị bỏ: phiếu mới → "Manual"; phiếu đã có → giữ giá trị trong CSDL."""
        if self.flags.get("sc_his_import"):
            self.import_source = "HIS Import"
            return
        if self.is_new():
            if self.import_source == "HIS Import":
                self.import_source = "Manual"
        else:
            self.import_source = frappe.db.get_value(self.doctype, self.name, "import_source") or "Manual"

    def on_submit(self):
        # UC-18 step 5: cross-tier → enforce Manager role.
        # UC-18B: phiếu nhập từ HIS là GHI NHẬN việc đã xuất kho thực tế bên HIS
        # (nguồn sự thật), không phải yêu cầu cần Manager phê duyệt → bỏ qua check.
        # F29: phiếu bù tủ trực sinh từ cơ số đã duyệt (F03) → không duyệt lại từng lần bù
        # UX-R02: duyệt qua bộ máy F03 (quy tắc "Yêu cầu chuyển kho"); người lập không tự duyệt (F02-BR01).
        # Người duyệt lấy từ lịch sử duyệt, không phải người bấm ghi sổ.
        approver = next((r.user for r in reversed(self.get("approval_log") or []) if r.action == "Duyệt"), None)
        self.db_set("status", "Approved")
        # UX-V31-D22-01: không lấy người bấm ghi sổ làm người duyệt; phiếu HIS / bù tủ trực không có bước duyệt → để trống
        self.db_set("approved_by", approver)
        self.db_set("approved_at", now())

    def on_cancel(self):
        self.db_set("status", "Cancelled")
        from supplycore.utils.urgent_request import sync_flags
        sync_flags(self.doctype, self.name)  # UX-R7-G1-05
        # Nếu có Stock Entry liên kết và chưa cancel — block
        if self.stock_entry and frappe.db.exists("SC Stock Entry", self.stock_entry):
            se_doc = frappe.db.get_value("SC Stock Entry", self.stock_entry, "docstatus")
            if se_doc == 1:
                frappe.throw(_("Hủy phiếu kho {0} trước, sau đó mới hủy yêu cầu chuyển kho").format(self.stock_entry))

    # ------------------------------------------------------------------
    def _validate_warehouses(self):
        # QAv3-BUG-M6-01: hard-stop khi from=to. Tester báo có thể tạo TR
        # với cùng kho — backend đã có check nhưng error code không rõ.
        if not self.from_warehouse:
            frappe.throw(_("Phải chọn kho nguồn"))
        if not self.to_warehouse:
            frappe.throw(_("Phải chọn kho đích"))
        if self.from_warehouse == self.to_warehouse:
            frappe.throw(_(
                "SC-E024 SAME_WAREHOUSE: Kho nguồn ({0}) và kho đích phải KHÁC "
                "nhau. Chuyển trong cùng 1 kho tạo bút toán ảo làm sai số liệu."
            ).format(self.from_warehouse),
                title="SC-E024 SAME_WAREHOUSE")
        for wh_field, wh_name in [("from_warehouse", self.from_warehouse),
                                    ("to_warehouse", self.to_warehouse)]:
            wh = frappe.db.get_value("SC Warehouse", wh_name,
                                       ["disabled", "is_group"], as_dict=True)
            if not wh:
                continue
            if wh.disabled:
                frappe.throw(_("{0} {1} đang disabled").format(wh_field, wh_name))
            if wh.is_group:
                frappe.throw(_("{0} {1} là group warehouse — không thể chứa stock")
                             .format(wh_field, wh_name))

    def _validate_dates(self):
        if getdate(self.required_by) < getdate(self.request_date):
            frappe.throw(_("Ngày cần phải sau hoặc bằng ngày yêu cầu"))

    def _fill_available_qty(self):
        """Tồn KHẢ DỤNG ở kho nguồn (theo lô nếu dòng chọn lô) — cùng nguồn với kiểm tra khi xuất kho.

        UX-R01: kiểm tra ngay khi lưu; trước đây chỉ biết thiếu tồn sau khi yêu cầu đã duyệt và bấm xuất.
        """
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry

        short = []
        for row in self.items:
            if not row.item or not self.from_warehouse:
                continue
            available = SCStockLedgerEntry.get_available_qty(row.item, self.from_warehouse, row.get("batch") or None)
            row.available_at_source = available
            if not row.approved_qty:
                row.approved_qty = row.requested_qty
            need = flt(row.approved_qty) if self.docstatus == 1 else flt(row.requested_qty)
            if need > available:
                lot = _(" lô {0}").format(row.batch) if row.get("batch") else ""
                short.append(_("Dòng {0}: {1}{2} cần {3}, kho nguồn còn {4} khả dụng").format(
                    row.idx, row.item, lot, frappe.format(need, "Float"), frappe.format(available, "Float")))
        if short:
            frappe.throw("<br>".join(short), title=_("Không đủ tồn ở kho nguồn"))

    def _compute_total(self):
        self.total_qty = sum(flt(r.requested_qty) for r in self.items)

    def _detect_cross_tier(self):
        """Cross-tier transfer (Sub→Department, Main→Department) → require Manager approval."""
        if not (self.from_warehouse and self.to_warehouse):
            return
        from_type = frappe.db.get_value("SC Warehouse", self.from_warehouse, "warehouse_type")
        to_type = frappe.db.get_value("SC Warehouse", self.to_warehouse, "warehouse_type")
        # Logic: bất kỳ transfer nào tới Department warehouse → require Manager approval
        cross_tier = (to_type == "Department" or from_type == "Department")
        if cross_tier:
            self.requires_manager_approval = 1

    # ------------------------------------------------------------------
    # Action — chuyển TR Approved → SC Stock Entry Material Transfer draft
    # ------------------------------------------------------------------
    @frappe.whitelist()
    def make_stock_entry(self):
        from supplycore.utils.guards import need_create, need_write  # UX-R4-G4: kiểm quyền ngay trong hàm
        need_create("SC Stock Entry", _("phiếu xuất chuyển kho"))
        from supplycore.utils.scope import assert_warehouse_scope

        assert_warehouse_scope(self.from_warehouse, _("xuất kho cho phiếu chuyển này"))  # F02-BR04
        if self.docstatus != 1:
            frappe.throw(_("Yêu cầu chuyển kho phải được ghi sổ (duyệt) trước khi lập phiếu kho"))
        # UX-D13-02: khóa yêu cầu chuyển kho, đọc lại phiếu xuất đã gắn
        from supplycore.utils.locking import locked_values  # UX-RT-G4-01: locking read
        v = locked_values(self.doctype, self.name, ["stock_entry", "status"])
        self.stock_entry, self.status = v.get("stock_entry"), v.get("status")
        if self.status not in ("Approved",):
            frappe.throw(_("TR phải ở status Approved (hiện: {0})").format(self.status))
        if self.stock_entry:
            frappe.throw(_("TR đã có Stock Entry: {0}").format(self.stock_entry))

        valid_items = [r for r in self.items if flt(r.approved_qty) > 0]
        if not valid_items:
            frappe.throw(_("Không có vật tư nào có số lượng duyệt lớn hơn 0"))

        from supplycore.api.fefo import auto_pick_fefo

        se = frappe.new_doc("SC Stock Entry")
        se.entry_type = "Material Transfer"
        se.posting_date = today()
        se.from_warehouse = self.from_warehouse
        from supplycore.utils.transfer_receipt import se_target
        se.to_warehouse = se_target(self)  # F28: hai bước → kho Đang chuyển
        se.transfer_request = self.name
        se.purpose = _("Chuyển kho theo yêu cầu {0}").format(self.name)

        for row in valid_items:
            qty_left = flt(row.approved_qty)
            has_batch = frappe.db.get_value("SC Item", row.item, "has_batch_no")
            # TH1: row đã chỉ định batch → dùng nguyên 1 dòng SE
            if row.batch or not has_batch:
                se.append("items", {
                    "item": row.item, "qty": qty_left, "uom": row.uom,
                    "batch": row.batch or None, "valuation_rate": 0,
                })
                continue
            # TH2: item quản lý lô nhưng TR không chỉ định batch → FEFO auto-pick
            #  tồn ĐÃ gắn lô; phần còn thiếu lấy từ tồn CHƯA gắn lô (hàng tồn cũ
            #  nhập trước khi item bật quản lý lô — vẫn cho chuyển nguyên trạng).
            pick = auto_pick_fefo(row.item, self.from_warehouse, qty_left)
            for b in (pick.get("picked") or []):
                se.append("items", {
                    "item": row.item, "qty": flt(b["suggested_qty"]), "uom": row.uom,
                    "batch": b["batch_no"], "valuation_rate": 0,
                })
            shortfall = flt(pick.get("shortfall", 0))
            # UX-V31-Q13 (BUG-D7-02, BA 22/12): không chuyển tồn cũ "không lô" nguyên trạng — Trưởng phòng VT gán lô trước
            loose = _batchless_stock(row.item, self.from_warehouse) if shortfall > 0 else 0
            if shortfall > 0 and loose > 0:
                frappe.throw(_("Vật tư {0}: kho nguồn còn {1:g} tồn cũ chưa gắn lô — Trưởng phòng VT gán lô cho phần này "
                               "(phiếu điều chỉnh tồn) rồi lập lại phiếu chuyển.").format(row.item, loose), title=_("Thiếu lô"))
            if shortfall > 0:
                frappe.throw(_(
                    "Item {0} — kho nguồn không đủ tồn để "
                    "chuyển (còn thiếu {1}). (Mã: SC-E-TRANSFER-SHORTAGE)"
                ).format(row.item, shortfall))

        se.flags.ignore_permissions = True
        se.insert()
        self.db_set("stock_entry", se.name)
        # UX-V75-04: phiếu chuyển mới là nháp, hàng chưa rời kho — trạng thái "In Transit" / "Received" đặt khi phiếu ghi sổ
        return se.name

    @frappe.whitelist()
    def get_transfer_slip_data(self):
        """UC-18 step 7: data cho in phiếu chuyển kho qua Frappe Print Format."""
        items = [{
            "item": r.item, "uom": r.uom, "batch": r.batch,
            "requested_qty": flt(r.requested_qty),
            "approved_qty": flt(r.approved_qty),
            "transferred_qty": flt(r.transferred_qty or 0),
            "available_at_source": flt(r.available_at_source or 0),
        } for r in self.items]
        return {
            "name": self.name,
            "request_date": str(self.request_date) if self.request_date else "",
            "transfer_type": self.transfer_type,
            "required_by": str(self.required_by) if self.required_by else "",
            "from_warehouse": self.from_warehouse,
            "to_warehouse": self.to_warehouse,
            "requested_by": self.requested_by,
            "approved_by": self.approved_by,
            "approved_at": str(self.approved_at) if self.approved_at else "",
            "stock_entry": self.stock_entry,
            "status": self.status,
            "items": items,
            "total_qty": flt(self.total_qty),
            "url": f"/app/sc-transfer-request/{self.name}",
        }


def _batchless_stock(item, warehouse):
    """Tồn CHƯA gắn lô của 1 item tại 1 kho — hàng nhập trước khi item bật
    quản lý lô. Cho phép chuyển/xuất nguyên trạng (không ép gán lô ngược)."""
    v = frappe.db.sql("""
        SELECT COALESCE(SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry`
        WHERE item = %s AND warehouse = %s AND is_cancelled = 0
          AND (batch IS NULL OR batch = '')
    """, (item, warehouse))
    return flt(v[0][0]) if v else 0.0


# ---------------------------------------------------------------------------
# Hook gọi từ SC Stock Entry on_submit/cancel để update TR status
# ---------------------------------------------------------------------------
def update_tr_on_se_submit(se_doc):
    if not se_doc.get("transfer_request"):
        return
    if not frappe.db.exists("SC Transfer Request", se_doc.transfer_request):
        return
    # Update transferred_qty cho từng row
    tr = frappe.get_doc("SC Transfer Request", se_doc.transfer_request)
    se_qty_per_item = {}
    for row in se_doc.items:
        se_qty_per_item.setdefault(row.item, 0)
        se_qty_per_item[row.item] += flt(row.qty)
    for tr_row in tr.items:
        if tr_row.item in se_qty_per_item:
            tr_row.db_set("transferred_qty", flt(se_qty_per_item[tr_row.item]),
                           update_modified=False)
    from supplycore.utils.transfer_receipt import on_se_submitted
    from supplycore.utils.ward_cabinet import on_transfer_progress
    if not on_se_submitted(tr.name):  # F28: hai bước → Chờ nhận
        tr.db_set("status", "Received")
    on_transfer_progress(tr.name)  # F29
    from supplycore.utils.urgent_request import sync_flags
    sync_flags("SC Transfer Request", tr.name)  # UX-R7-G1-05


def update_tr_on_se_cancel(se_doc):
    if not se_doc.get("transfer_request"):
        return
    if not frappe.db.exists("SC Transfer Request", se_doc.transfer_request):
        return
    tr = frappe.get_doc("SC Transfer Request", se_doc.transfer_request)
    if tr.get("sc_transfer_receipt"):
        frappe.throw(_("Bên nhận đã xác nhận ({0}) — không hủy phiếu xuất chuyển").format(tr.sc_transfer_receipt))
    for tr_row in tr.items:
        tr_row.db_set("transferred_qty", 0, update_modified=False)
    tr.db_set("sc_receive_status", None)
    if tr.docstatus == 1:
        tr.db_set("status", "Approved")
    frappe.db.set_value("SC Transfer Request", tr.name, "stock_entry", None)
    from supplycore.utils.urgent_request import sync_flags
    sync_flags("SC Transfer Request", tr.name)  # UX-R7-G1-05
