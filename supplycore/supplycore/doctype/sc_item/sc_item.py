import frappe
from frappe import _
from frappe.model.document import Document


_THRESHOLD_FIELDS = ("safety_stock", "reorder_level", "max_stock",
                     "standard_order_qty", "lead_time_days")


class SCItem(Document):

    def validate(self):
        if self.has_bhyt and not self.bhyt_code:
            frappe.throw(_("Vật tư có BHYT phải nhập mã BHYT"))
        if self.uom_conversion_factor and self.uom_conversion_factor <= 0:
            frappe.throw(_("uom_conversion_factor phải > 0"))
        # Auto-fill use_uom = stock UOM nếu chưa nhập
        if not self.use_uom:
            self.use_uom = self.uom
        if not self.buy_uom:
            self.buy_uom = self.uom

        # UX-D5-11: tỷ lệ BHYT thanh toán 0–100%
        if self.get("bhyt_payment_rate") is not None and not 0 <= (self.bhyt_payment_rate or 0) <= 100:
            frappe.throw(_("Tỷ lệ BHYT thanh toán phải từ 0 đến 100%"))
        # UX-D5-11: số lưu hành đã hết hạn không ghi "Còn hiệu lực" — chặn cả khi lưu sửa trường khác (dữ liệu cũ),
        # để người sửa cập nhật hạn mới hoặc đổi tình trạng; cập nhật nội bộ của hệ thống đặt flags.sc_system_update
        if (self.get("registration_expiry") and self.get("registration_status") == "Còn hiệu lực"
                and self.get("registration_type") != "Cấp khẩn cấp"  # F06-BR03: hết hạn tự coi như thu hồi
                and frappe.utils.getdate(self.registration_expiry) < frappe.utils.getdate(frappe.utils.today())
                and not self.flags.get("sc_system_update")):
            frappe.throw(_("Số lưu hành hết hạn ngày {0} — không ghi \"Còn hiệu lực\". Cập nhật hạn mới hoặc đổi tình trạng.").format(
                frappe.utils.formatdate(self.registration_expiry, "dd/MM/yyyy")))
        self._validate_thresholds()
        self._validate_lead_time()
        self._validate_reorder_rows()

    def _validate_thresholds(self):
        """UC-05: 5 trường ngưỡng không âm; max_stock>0 → safety ≤ reorder ≤ max."""
        meta = self.meta
        for fld in _THRESHOLD_FIELDS:
            val = self.get(fld) or 0
            if val < 0:
                label = meta.get_label(fld) or fld
                frappe.throw(_("SC-E-NEGATIVE: {0} không được âm").format(label))

        safety = self.safety_stock or 0
        reorder = self.reorder_level or 0
        max_s = self.max_stock or 0
        if max_s > 0 and not (safety <= reorder <= max_s):
            frappe.throw(_(
                "SC-E-MIN-MAX: Phải thỏa Tồn kho an toàn ({0}) ≤ Mức tái đặt hàng ({1}) ≤ Tồn kho tối đa ({2})"
            ).format(safety, reorder, max_s))
        if max_s <= 0 and reorder > 0 and safety > reorder:  # UX-D5-10: không có tồn tối đa vẫn kiểm an toàn ≤ tái đặt hàng
            frappe.throw(_("SC-E-MIN-MAX: Tồn kho an toàn ({0}) phải ≤ Mức tái đặt hàng ({1})").format(safety, reorder))

    def _validate_lead_time(self):
        """UC-05 / UX-V31-Q7 (BUG-D5-10, BA 22/12): lead time phải > 0 — chặn khi tạo mới hoặc khi sửa trường lead time.
        Vật tư cũ đang có lead time 0 (dữ liệu nhập trước) vẫn lưu được khi sửa trường khác, kèm nhắc cập nhật."""
        if self.lead_time_days is None or self.lead_time_days > 0:
            return
        changed = self.is_new() or (self.get_doc_before_save() and
                                    self.get_doc_before_save().get("lead_time_days") != self.lead_time_days)
        if changed:
            frappe.throw(_("Lead time NCC phải lớn hơn 0 ngày (UC-05)."), title=_("Lead time không hợp lệ"))
        frappe.msgprint(_("Lead time NCC đang là 0 — cập nhật số ngày > 0 để gợi ý đặt hàng tính đúng thời điểm."),
                        indicator="orange", alert=True)

    def _validate_reorder_rows(self):
        """UC-05: per-warehouse override rows. Warehouse unique trong table;
        mỗi row có max_stock>0 phải thỏa safety ≤ reorder ≤ max."""
        seen = set()
        for row in (self.get("reorder_levels") or []):
            if not row.warehouse:
                continue
            if row.warehouse in seen:
                frappe.throw(_(
                    "SC-E-DUPLICATE-WAREHOUSE: Kho {0} đã có override — không trùng"
                ).format(row.warehouse))
            seen.add(row.warehouse)

            for fld in ("safety_stock", "reorder_level",
                        "max_stock", "standard_order_qty"):
                val = row.get(fld) or 0
                if val < 0:
                    frappe.throw(_(
                        "SC-E-NEGATIVE: row {0}.{1} không được âm"
                    ).format(row.warehouse, fld))

            safety = row.safety_stock or 0
            reorder = row.reorder_level or 0
            max_s = row.max_stock or 0
            if max_s > 0 and not (safety <= reorder <= max_s):
                frappe.throw(_(
                    "SC-E-MIN-MAX: Row kho {0} — Safety ({1}) ≤ Reorder ({2}) ≤ Max ({3})"
                ).format(row.warehouse, safety, reorder, max_s))
