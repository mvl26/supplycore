import frappe
from frappe import _
from frappe.model.document import Document


_THRESHOLD_FIELDS = ("safety_stock", "reorder_level", "max_stock",
                     "standard_order_qty", "lead_time_days")


class SCItem(Document):

    def _coerce_numbers(self):
        """UX-R7-G2-05: ô số nhận chữ (API / nhập file: "abc", "5") → ép kiểu số hoặc báo lỗi nhập liệu tiếng Việt,
        không để so sánh chuỗi với số gây lỗi 500."""
        num = {"Float", "Int", "Currency", "Percent"}

        def fix(d, meta, where=""):
            for df in meta.fields:
                if df.fieldtype not in num:
                    continue
                v = d.get(df.fieldname)
                if v is None or isinstance(v, (int, float)) and not isinstance(v, bool):
                    continue
                txt = str(v).strip()
                if txt == "":
                    d.set(df.fieldname, None if df.fieldtype != "Int" else 0)
                    continue
                try:
                    f = float(txt.replace(",", ".")) if txt.count(",") <= 1 and "." not in txt else float(txt)
                except (TypeError, ValueError):
                    f = None
                import math
                if f is None or math.isnan(f) or math.isinf(f):
                    frappe.throw(_("{0}Ô \"{1}\" phải là số (đang nhập \"{2}\").").format(
                        where, _(df.label or df.fieldname), frappe.utils.escape_html(txt)[:40]), title=_("Dữ liệu không hợp lệ"))
                d.set(df.fieldname, int(f) if df.fieldtype == "Int" and f == int(f) else f)

        fix(self, self.meta)
        for tf in self.meta.get_table_fields():
            cmeta = frappe.get_meta(tf.options)
            for row in self.get(tf.fieldname) or []:
                fix(row, cmeta, _("Dòng {0} ({1}): ").format(row.idx, _(tf.label or tf.fieldname)))

    def validate(self):
        self._coerce_numbers()  # UX-R7-G2-05
        if self.has_bhyt and not self.bhyt_code:
            frappe.throw(_("Vật tư có BHYT phải nhập mã BHYT"))
        if self.uom_conversion_factor and self.uom_conversion_factor <= 0:
            frappe.throw(_("Hệ số quy đổi ĐVT phải lớn hơn 0"))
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
                frappe.throw(_("{0} không được âm. (Mã: SC-E-NEGATIVE)").format(label))  # UX-R10-G2-08

        safety = self.safety_stock or 0
        reorder = self.reorder_level or 0
        max_s = self.max_stock or 0
        if max_s > 0 and not (safety <= reorder <= max_s):
            frappe.throw(_(
                "Phải thỏa Tồn kho an toàn ({0}) ≤ Mức tái đặt hàng ({1}) ≤ Tồn kho tối đa ({2}). (Mã: SC-E-MIN-MAX)"
            ).format(_q(safety), _q(reorder), _q(max_s)))  # UX-R8-G2-07: số kiểu Việt (5, 2,5)
        if max_s <= 0 and reorder > 0 and safety > reorder:  # UX-D5-10: không có tồn tối đa vẫn kiểm an toàn ≤ tái đặt hàng
            frappe.throw(_("Tồn kho an toàn ({0}) phải ≤ Mức tái đặt hàng ({1}). (Mã: SC-E-MIN-MAX)").format(_q(safety), _q(reorder)))

    def _validate_lead_time(self):
        """UC-05 / UX-V31-Q7 (BUG-D5-10, BA 22/12): lead time phải > 0 — chặn khi tạo mới hoặc khi sửa trường lead time.
        Vật tư cũ đang có lead time 0 (dữ liệu nhập trước) vẫn lưu được khi sửa trường khác, kèm nhắc cập nhật."""
        if self.lead_time_days is None or self.lead_time_days > 0:
            return
        changed = self.is_new() or (self.get_doc_before_save() and
                                    self.get_doc_before_save().get("lead_time_days") != self.lead_time_days)
        if changed:
            frappe.throw(_("Lead time NCC phải lớn hơn 0 ngày (UC-05)."), title=_("Lead time không hợp lệ"))
        frappe.msgprint(_("Lead time NCC đang là 0 — cập nhật số ngày lớn hơn 0 để gợi ý đặt hàng tính đúng thời điểm."),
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
                    "Kho {0} đã có dòng mức tồn riêng — mỗi kho chỉ một dòng. (Mã: SC-E-DUPLICATE-WAREHOUSE)"
                ).format(row.warehouse))
            seen.add(row.warehouse)

            for fld in ("safety_stock", "reorder_level",
                        "max_stock", "standard_order_qty"):
                val = row.get(fld) or 0
                if val < 0:
                    frappe.throw(_(
                        "Kho {0}: {1} không được âm. (Mã: SC-E-NEGATIVE)"
                    ).format(row.warehouse, _(row.meta.get_label(fld) or fld)))  # UX-R10-G2-08

            safety = row.safety_stock or 0
            reorder = row.reorder_level or 0
            max_s = row.max_stock or 0
            if max_s > 0 and not (safety <= reorder <= max_s):
                frappe.throw(_(
                    "{0} — phải thỏa Tồn kho an toàn ({1}) ≤ Mức tái đặt hàng ({2}) ≤ Tồn kho tối đa ({3}). (Mã: SC-E-MIN-MAX)"
                ).format(row.warehouse, _q(safety), _q(reorder), _q(max_s)))  # UX-R8-G2-07


def _q(v):
    """UX-R8-G2-07: số trong câu báo theo kiểu Việt (5 thay vì 5.0, 2,5 thay vì 2.5)."""
    from supplycore.utils.printing import fmt_qty
    return fmt_qty(v)
