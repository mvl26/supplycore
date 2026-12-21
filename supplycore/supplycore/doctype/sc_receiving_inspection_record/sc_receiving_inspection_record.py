"""SC Receiving Inspection Record."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCReceivingInspectionRecord(Document):
    def validate(self):
        from supplycore.utils.inspection_record import validate
        validate(self)

    def before_submit(self):
        from supplycore.utils.inspection_record import before_submit
        before_submit(self)

    def on_submit(self):
        from supplycore.utils.inspection_record import on_submit
        on_submit(self)

    def before_cancel(self):
        # UX-V85-01: hóa đơn mua (tính theo kết quả biên bản) còn hiệu lực → hủy hóa đơn trước
        prs = list({r.purchase_receipt for r in self.items if r.get("purchase_receipt")})
        if prs:
            pis = frappe.get_all("SC Purchase Invoice", filters={"purchase_receipt": ["in", prs], "docstatus": 1,
                                 "is_debit_note": 0, "is_credit_note": 0}, pluck="name")
            if pis:
                frappe.throw(_("Hóa đơn mua {0} lập theo kết quả biên bản này đang ghi sổ — nhờ Trưởng phòng VT hủy hóa đơn trước, "
                               "rồi mới hủy biên bản (thứ tự: phiếu trả lô đạt → hóa đơn → phiếu trả lô không đạt → biên bản → phiếu nhập → đơn mua).").format(", ".join(pis)),
                             title=_("Không hủy được"))
        # UX-V47-02: hàng đã chuyển vào kho sử dụng rồi đi tiếp (chuyển, cấp phát…) → không hủy biên bản (sẽ làm tồn âm)
        import json
        from supplycore.utils.stock_guard import assert_reversible
        for se in json.loads(self.stock_entries or "[]"):
            if frappe.db.get_value("SC Stock Entry", se, "docstatus") == 1:
                assert_reversible("SC Stock Entry", se, _("Biên bản kiểm nhập {0} — phiếu kho").format(self.name))

    def on_cancel(self):
        from supplycore.utils.inspection_record import on_cancel
        on_cancel(self)

    @frappe.whitelist()
    def send_for_confirmation(self):
        from supplycore.utils.inspection_record import send_for_confirmation
        return send_for_confirmation(self.name)

    @frappe.whitelist()
    def confirm(self, opinion=None, dissent=0):
        from supplycore.utils.inspection_record import confirm
        return confirm(self.name, opinion, dissent)

    def on_trash(self):
        from supplycore.utils.inspection_record import on_trash
        on_trash(self)

    @frappe.whitelist()
    def withdraw(self):
        from supplycore.utils.inspection_record import withdraw
        return withdraw(self.name)

    @frappe.whitelist()
    def switch_to_current_council(self):
        from supplycore.utils.inspection_record import switch_to_current_council
        return switch_to_current_council(self.name)

    @frappe.whitelist()
    def approve_conditional(self, row=None):
        from supplycore.utils.inspection_record import approve_conditional, COND
        rows = [row] if row else [i.name for i in self.items if i.result == COND and not i.conditional_approved_by]
        for r in rows:
            approve_conditional(self.name, r)
        return len(rows)
