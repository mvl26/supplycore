"""Procurement Plan — Kế hoạch mua sắm định kỳ (M2, UC-06).

Tự suggest số lượng cần mua dựa trên:
- avg_monthly_consumption (Stock Ledger Entry trong N tháng gần nhất)
- lead_time_days của Item
- safety_stock_factor (% bổ sung)
- current_stock hiện tại

Sau khi approve → tạo Material Request draft (1 MR gom tất cả items).
"""

import math

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, today, add_days, add_months, getdate


class ProcurementPlan(Document):

    def validate(self):
        self._validate_dates()
        self._validate_warehouse()
        self._fill_manual_rows()
        self._compute_amounts()
        self._validate_budget()
        if self.docstatus == 0:
            self.status = "Draft"

    # UX-R6-G1-05: kế hoạch không có dòng SL kế hoạch > 0 thì không trình / duyệt / ghi sổ
    def _require_planned_items(self):
        if not any(flt(r.planned_qty) > 0 for r in self.items):
            frappe.throw(_("Kế hoạch chưa có vật tư nào có SL kế hoạch lớn hơn 0 — nạp hoặc nhập vật tư trước khi trình duyệt."),
                         title=_("Kế hoạch trống"))

    def before_approval_start(self):
        self._require_planned_items()

    def before_approval_step(self, step=None):
        self._require_planned_items()

    def before_submit(self):
        self._require_planned_items()

    def on_submit(self):
        # UX-D5-04: chỉ tới đây sau khi đi đủ quy trình duyệt F03 (approval.before_submit chặn ghi sổ thẳng khi còn bậc duyệt)
        self.db_set("status", "Approved")
        if self.auto_create_mr:
            self.make_material_request()

    def on_cancel(self):
        self.db_set("status", "Cancelled")

    # ------------------------------------------------------------------
    def _validate_warehouse(self):
        """UX-R7-G1-04: kho biệt trữ / chờ… / kho khoa / kho nhóm không dùng để lập kế hoạch mua — chặn ngay khi lưu nháp
        (trước chỉ chặn lúc nạp theo ngưỡng). Kế hoạch đã ghi sổ / đã hủy không kiểm lại."""
        if self.docstatus != 0 or not self.warehouse:
            return
        if not (self.is_new() or self.has_value_changed("warehouse") or self.has_value_changed("approval_status")):
            return
        from supplycore.m2_planning.reorder import purchase_warehouse_issue
        issue = purchase_warehouse_issue(self.warehouse)
        if issue:
            frappe.throw(issue, title=_("Kho không lập kế hoạch mua"))

    def _fill_manual_rows(self):
        """UX-R9-G1: dòng thêm tay (chưa có Tồn hiện tại / SL đang đặt) → tính như khi Nạp, để người lập thấy hàng
        đang về và không đặt trùng. Dòng đã nạp giữ số lúc nạp."""
        if self.docstatus != 0 or not self.warehouse or self.flags.get("in_approval") \
                or (self.get("approval_status") or "Nháp") not in ("Nháp", "Từ chối"):
            return
        from supplycore.m2_planning.reorder import on_order_qty
        for r in self.items:
            if r.item_code and not flt(r.current_stock) and not flt(r.pending_po_qty):
                r.current_stock = self._get_current_stock(r.item_code, self.warehouse)
                r.pending_po_qty = round(on_order_qty(r.item_code, self.warehouse), 2)

    def _validate_dates(self):
        if getdate(self.from_date) > getdate(self.to_date):
            frappe.throw(_("Từ ngày phải trước Đến ngày"))
        if self.required_by and getdate(self.required_by) < getdate(self.plan_date):
            frappe.throw(_("Ngày cần hàng phải sau ngày lập kế hoạch"))

    def _compute_amounts(self):
        for row in self.items:
            row.estimated_amount = flt(row.planned_qty) * flt(row.estimated_unit_cost)
        self.total_estimated_cost = sum(flt(r.estimated_amount) for r in self.items)

    def _validate_budget(self):
        """UC-06 5a: total > budget AND budget>0 AND not acknowledged → throw."""
        budget = flt(self.budget)
        if budget <= 0:
            return
        total = flt(self.total_estimated_cost)
        if total > budget and self.budget_acknowledged and not (self.get("budget_override_reason") or "").strip():
            # UX-D5-04: vượt ngân sách không chỉ tích ô — phải ghi lý do để người duyệt (F03) xem
            frappe.throw(_("Kế hoạch vượt ngân sách ({0}, ngân sách {1}) — nhập Lý do vượt ngân sách.").format(
                frappe.format(total, {"fieldtype": "Currency"}), frappe.format(budget, {"fieldtype": "Currency"})),
                title=_("Thiếu lý do vượt ngân sách"))
        if total > budget and not self.budget_acknowledged:
            frappe.throw(_(  # UX-R11-G1-04
                "Tổng chi phí ({0}) vượt ngân sách ({1}) — tích \"Xác nhận vượt ngân sách\" để tiếp tục. (Mã: SC-E-BUDGET-EXCEEDED)"
            ).format(
                frappe.format(total, {"fieldtype": "Currency"}),
                frappe.format(budget, {"fieldtype": "Currency"}),
            ))

    # ------------------------------------------------------------------
    # Action: tự nạp items với suggested qty từ consumption history
    # ------------------------------------------------------------------
    @frappe.whitelist()
    def auto_load_items(self, item_filter: str = None):
        """Tự nạp items có ROP < tồn kho hoặc avg consumption > 0.

        item_filter: optional, lọc theo Item Group name.
        """
        if self.docstatus != 0:
            frappe.throw(_("Chỉ nạp vật tư khi kế hoạch còn ở trạng thái Nháp"))  # UX-R6-G1-05
        if not self.warehouse:
            frappe.throw(_("Chọn kho trước khi nạp vật tư"))

        lookback = int(self.consumption_lookback_months or 3)
        safety_factor = 1 + flt(self.safety_stock_factor or 20) / 100

        # Lấy tất cả items active có giao dịch xuất kho trong window HOẶC có reorder_levels cho warehouse này
        items = frappe.db.sql("""
            SELECT DISTINCT i.name AS item_code, i.item_name, i.uom AS stock_uom,
                   COALESCE(i.lead_time_days, 30) AS lead_time_days,
                   COALESCE(i.safety_stock, 0) AS item_safety_stock
            FROM `tabSC Item` i
            WHERE i.disabled = 0
              AND i.is_stock_item = 1
              AND i.is_purchase_item = 1
              {item_group_filter}
              AND EXISTS (
                  SELECT 1 FROM `tabSC Stock Ledger Entry` sle
                  WHERE sle.item = i.name AND sle.warehouse = %(warehouse)s
                        AND sle.posting_date >= %(from_date)s AND sle.qty_change < 0
              )
            ORDER BY i.item_code
            LIMIT 500
        """.format(
            item_group_filter="AND i.item_group = %(item_group)s" if item_filter else ""
        ), {
            "warehouse": self.warehouse,
            "from_date": add_months(today(), -lookback),
            "item_group": item_filter,
        }, as_dict=True)

        # Clear existing rows
        self.items = []
        added = 0
        neg = []
        for it in items:
            current_stock = self._get_current_stock(it.item_code, self.warehouse)
            avg_monthly = self._get_avg_monthly_consumption(it.item_code, self.warehouse, lookback)
            pending_po = self._get_pending_po_qty(it.item_code, self.warehouse)

            # Suggested = avg × (lead_time/30) × safety_factor + item_safety − current − pending_po
            lead_months = flt(it.lead_time_days) / 30.0
            base_demand = avg_monthly * lead_months
            target_stock = base_demand * safety_factor + flt(it.item_safety_stock)
            # UX-D5-12: tồn âm (sổ kho lỗi) không làm phồng số đề xuất — tính như 0 và cảnh báo
            if current_stock < 0:
                neg.append(f"{it.item_code} ({current_stock:g})")
            suggested = max(0, target_stock - max(current_stock, 0) - pending_po)
            if frappe.db.get_value("SC UOM", it.stock_uom, "must_be_whole_number"):
                suggested = math.ceil(suggested - 1e-9)  # UX-D5-12: số lượng kế hoạch theo đơn vị nguyên

            if suggested <= 0 and not avg_monthly:
                continue  # đủ hàng VÀ không có lịch sử tiêu thụ → bỏ qua

            self.append("items", {
                "item_code": it.item_code,
                "item_name": it.item_name,
                "uom": it.stock_uom,
                "current_stock": current_stock,
                "pending_po_qty": round(pending_po, 2),
                "avg_monthly_consumption": round(avg_monthly, 2),
                "lead_time_days": it.lead_time_days,
                "safety_stock_qty": round(it.item_safety_stock + (base_demand * (safety_factor - 1)), 2),
                "planned_qty": round(suggested, 2) or 0,
                "estimated_unit_cost": self._get_last_purchase_rate(it.item_code),
                "preferred_supplier": self._get_preferred_supplier(it.item_code),
            })
            added += 1

        self._compute_amounts()
        self.save(ignore_permissions=False)
        if neg:
            frappe.msgprint(_("Tồn kho âm (đã tính như 0): {0}. Kiểm kê / điều chỉnh tồn các mặt hàng này.").format(", ".join(neg[:20])),
                            indicator="orange")  # UX-R4-G2-07: toast ghép tiêu đề + nội dung → bỏ tiêu đề lặp

        if added == 0:
            frappe.msgprint(
                _("Không có dữ liệu tiêu thụ trong {0} tháng tại kho {1} — "
                  "vui lòng nhập items thủ công.").format(lookback, self.warehouse),
                indicator="orange", alert=True,
            )

        return {"items_loaded": added, "total_estimated_cost": self.total_estimated_cost}

    # ------------------------------------------------------------------
    # Action: tự nạp items theo reorder level (UC-05/UC-06)
    # ------------------------------------------------------------------
    @frappe.whitelist()
    def auto_load_reorder_items(self):
        """UC-05/UC-06 hybrid: load items whose current_qty <= reorder_level
        (threshold-based, complements consumption-based auto_load_items)."""
        from supplycore.m2_planning.reorder import get_reorder_thresholds, purchase_warehouse_issue

        if self.docstatus != 0:
            frappe.throw(_("Chỉ nạp vật tư khi kế hoạch còn ở trạng thái Nháp"))  # UX-R6-G1-05
        if not self.warehouse:
            frappe.throw(_("Chọn kho trước khi nạp vật tư"))

        from supplycore.m2_planning.reorder import reorder_items_for_warehouse  # UX-R8-G1-03: chung với job đặt hàng
        candidates = reorder_items_for_warehouse(self.warehouse, limit=500)
        issue = purchase_warehouse_issue(self.warehouse)  # UX-R6-G1-03: kho biệt trữ / chờ… / kho khoa không nạp theo ngưỡng mua
        if issue:
            frappe.throw(issue, title=_("Kho không lập kế hoạch mua"))

        self.items = []
        added = 0
        neg = []
        skipped_stock = skipped_on_order = 0  # UX-R6-G1-05: nêu lý do khi không nạp được dòng nào
        for it in candidates:
            th = get_reorder_thresholds(it.item_code, self.warehouse)
            reorder = th["reorder_level"]
            if reorder <= 0:
                continue
            current = self._get_current_stock(it.item_code, self.warehouse)
            # UX-RT-G2-03: như auto_load_items — tồn âm tính như 0 kèm cảnh báo, làm tròn lên theo đơn vị nguyên
            # UX-V31-D22-02 (Q17 tạm theo đề xuất QA): trừ hàng đang về (PO chưa nhận + MR mở chưa lên PO)
            from supplycore.m2_planning.reorder import on_order_qty
            on_order = on_order_qty(it.item_code, self.warehouse)
            if max(current, 0) + on_order > reorder:
                if max(current, 0) > reorder:
                    skipped_stock += 1
                else:
                    skipped_on_order += 1
                continue
            if current < 0:
                neg.append(f"{it.item_code} ({current:g})")
            cur = max(current, 0) + on_order

            if th["standard_order_qty"] > 0:
                qty = th["standard_order_qty"]
            elif th["max_stock"] > 0:
                qty = max(0.0, th["max_stock"] - cur)
            else:
                qty = max(0.0, reorder * 2 - cur)
            if frappe.db.get_value("SC UOM", it.stock_uom, "must_be_whole_number"):
                qty = math.ceil(qty - 1e-9)
            if qty <= 0:
                skipped_on_order += 1
                continue  # UX-V31-D22-02: hàng đang về đã đủ

            self.append("items", {
                "item_code": it.item_code,
                "item_name": it.item_name,
                "uom": it.stock_uom,
                "current_stock": current,
                "pending_po_qty": round(on_order, 2),  # UX-R6-G1-09: hiện số hàng đang về đã trừ (PO chưa nhận + MR mở)
                "avg_monthly_consumption": 0,
                "lead_time_days": it.lead_time_days,
                "safety_stock_qty": th["safety_stock"],
                "planned_qty": round(qty, 2),
                "estimated_unit_cost": self._get_last_purchase_rate(it.item_code),
                "preferred_supplier": self._get_preferred_supplier(it.item_code),
            })
            added += 1

        self._compute_amounts()
        self.save(ignore_permissions=False)
        if neg:
            frappe.msgprint(_("Tồn kho âm (đã tính như 0): {0}. Kiểm kê / điều chỉnh tồn các mặt hàng này.").format(", ".join(neg[:20])),
                            indicator="orange")  # UX-R4-G2-07: toast ghép tiêu đề + nội dung → bỏ tiêu đề lặp
        if added == 0:  # UX-R6-G1-05
            if not candidates:
                why = _("không có vật tư nào đặt mức tái đặt hàng cho kho {0}").format(self.warehouse)
            else:
                why = _("{0} vật tư còn đủ tồn trên mức tái đặt hàng, {1} vật tư đã có hàng đang về (đơn mua chưa nhận / yêu cầu vật tư đang mở) đủ bù").format(
                    skipped_stock, skipped_on_order)
            msg = _("Không nạp được vật tư nào: {0}.").format(why)
        else:
            msg = _("Đã nạp {0} vật tư theo mức tái đặt hàng (đã trừ hàng đang về).").format(added)
        return {"message": msg, "items_loaded": added, "total_estimated_cost": self.total_estimated_cost, "negative_stock": neg}

    # ------------------------------------------------------------------
    # Action: tạo Material Request draft từ items đã approve
    # ------------------------------------------------------------------
    @frappe.whitelist()
    def make_material_request(self):
        if self.docstatus != 1:
            frappe.throw(_("Kế hoạch phải được duyệt xong trước khi tạo yêu cầu vật tư"))  # UX-R6-G1-05
        if self.material_request:
            frappe.throw(_("Kế hoạch đã tạo yêu cầu vật tư {0}").format(self.material_request))

        valid_items = [r for r in self.items if flt(r.planned_qty) > 0]
        if not valid_items:
            frappe.throw(_("Kế hoạch chưa có vật tư nào có SL kế hoạch lớn hơn 0 — không tạo được yêu cầu vật tư"))

        required_date = self.required_by or add_days(today(), 7)

        mr = frappe.new_doc("SC Material Request")
        mr.request_type = "Purchase"
        mr.transaction_date = today()
        mr.schedule_date = required_date
        mr.warehouse = self.warehouse
        mr.procurement_plan = self.name
        mr.auto_generated = 1
        mr.requested_by = (frappe.session.user
                           if frappe.session.user not in (None, "", "Guest")
                           else "Administrator")

        for row in valid_items:
            mr.append("items", {
                "item": row.item_code,
                # UX-D5-12: đơn vị tính nguyên (hộp, cái…) → làm tròn lên
                "qty": math.ceil(flt(row.planned_qty) - 1e-9) if frappe.db.get_value("SC UOM", row.uom, "must_be_whole_number")
                else row.planned_qty,
                "uom": row.uom,
                "warehouse": self.warehouse,
                "schedule_date": required_date,
                "estimated_unit_cost": flt(row.estimated_unit_cost),
            })

        mr.insert(ignore_permissions=False)
        self.db_set("material_request", mr.name)
        self.db_set("status", "Generated")
        return mr.name

    # ------------------------------------------------------------------
    # Helpers — query Stock Ledger / Bin / PO
    # ------------------------------------------------------------------
    @staticmethod
    def _get_current_stock(item_code, warehouse) -> float:
        # Query SC Stock Ledger Entry (không còn tabBin của ERPNext)
        return flt(frappe.db.sql("""
            SELECT COALESCE(SUM(qty_change), 0)
            FROM `tabSC Stock Ledger Entry`
            WHERE item = %s AND warehouse = %s AND is_cancelled = 0
        """, (item_code, warehouse))[0][0])

    @staticmethod
    def _get_avg_monthly_consumption(item_code, warehouse, months: int = 3) -> float:
        result = frappe.db.sql("""
            SELECT COALESCE(SUM(ABS(qty_change)), 0) AS total
            FROM `tabSC Stock Ledger Entry`
            WHERE item = %s
              AND warehouse = %s
              AND posting_date >= %s
              AND qty_change < 0
              AND is_cancelled = 0
        """, (item_code, warehouse, add_months(today(), -months)))
        total = flt(result[0][0]) if result else 0
        return total / months if months > 0 else 0

    @staticmethod
    def _get_pending_po_qty(item_code, warehouse) -> float:
        """UC-06: tổng qty còn chờ nhận trên SC PO docstatus=1 các status pending."""
        result = frappe.db.sql("""
            SELECT COALESCE(SUM(GREATEST(poi.qty - COALESCE(poi.received_qty, 0), 0)), 0)
            FROM `tabSC Purchase Order Item` poi
            JOIN `tabSC Purchase Order` po ON po.name = poi.parent
            WHERE poi.item = %s
              AND poi.warehouse = %s
              AND po.docstatus = 1
              AND po.status IN ('Approved', 'Sent to Supplier', 'Partially Received')
        """, (item_code, warehouse))
        return flt(result[0][0]) if result else 0.0

    @staticmethod
    def _get_last_purchase_rate(item_code) -> float:
        rate = frappe.db.sql("""
            SELECT poi.rate
            FROM `tabSC Purchase Order Item` poi
            JOIN `tabSC Purchase Order` po ON po.name = poi.parent
            WHERE poi.item = %s AND po.docstatus = 1
            ORDER BY po.transaction_date DESC LIMIT 1
        """, item_code)
        return flt(rate[0][0]) if rate else 0

    @staticmethod
    def _get_preferred_supplier(item_code) -> str:
        result = frappe.db.sql("""
            SELECT po.supplier, COUNT(*) AS cnt
            FROM `tabSC Purchase Order Item` poi
            JOIN `tabSC Purchase Order` po ON po.name = poi.parent
            WHERE poi.item = %s
              AND po.docstatus = 1
              AND po.transaction_date >= %s
            GROUP BY po.supplier
            ORDER BY cnt DESC LIMIT 1
        """, (item_code, add_months(today(), -12)))
        return result[0][0] if result else None
