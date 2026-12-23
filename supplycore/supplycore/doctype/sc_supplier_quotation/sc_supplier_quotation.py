"""SC Supplier Quotation."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCSupplierQuotation(Document):
    def validate(self):
        from frappe.utils import flt, getdate
        if self.valid_till and self.quotation_date and getdate(self.valid_till) < getdate(self.quotation_date):
            frappe.throw(_("Hiệu lực đến phải sau ngày báo giá"))
        total = 0
        for r in self.items:
            if flt(r.qty) <= 0 or flt(r.rate) <= 0:
                frappe.throw(_("Dòng {0}: số lượng và đơn giá phải lớn hơn 0").format(r.idx))
            r.amount = flt(r.qty) * flt(r.rate)
            total += r.amount * (1 + flt(r.vat_pct) / 100)
        self.grand_total = total
        from supplycore.utils.po_source import quotation_status
        self.status = quotation_status(self)

    def on_submit(self):
        from supplycore.utils.po_source import quotation_status
        self.db_set("status", quotation_status(self))

    def on_cancel(self):
        self.db_set("status", "Hủy")

    def before_approval_start(self):
        # UX-V46-05: báo giá đã quá hạn hiệu lực thì không trình duyệt
        from frappe.utils import getdate, nowdate
        if self.get("valid_till") and getdate(self.valid_till) < getdate(nowdate()):
            frappe.throw(_("Báo giá đã hết hiệu lực ngày {0} — không trình duyệt; đề nghị NCC gửi báo giá mới.").format(
                frappe.utils.formatdate(self.valid_till, "dd/MM/yyyy")), title=_("Báo giá hết hạn"))

    def on_trash(self):
        """UX-V45-02: báo giá nháp chỉ còn bị phiếu so sánh ĐÃ HỦY tham chiếu → gỡ tham chiếu (ghi chú lại) để xóa được."""
        live = frappe.db.sql("""SELECT DISTINCT c.name FROM `tabSC Quotation Comparison` c
            LEFT JOIN `tabSC Quotation Comparison Row` r ON r.parent = c.name
            WHERE c.docstatus < 2 AND (r.supplier_quotation = %(q)s OR c.selected_quotation = %(q)s)""", {"q": self.name})
        if live:
            return  # còn phiếu so sánh hiệu lực / nháp → để kiểm tra liên kết chuẩn chặn
        for (c,) in frappe.db.sql("""SELECT DISTINCT c.name FROM `tabSC Quotation Comparison` c
                LEFT JOIN `tabSC Quotation Comparison Row` r ON r.parent = c.name
                WHERE c.docstatus = 2 AND (r.supplier_quotation = %(q)s OR c.selected_quotation = %(q)s)""", {"q": self.name}):
            frappe.db.sql("UPDATE `tabSC Quotation Comparison Row` SET supplier_quotation = NULL, note = CONCAT(IFNULL(note, ''), %s) "
                          "WHERE parent = %s AND supplier_quotation = %s", (f" [báo giá nháp {self.name} đã xóa]", c, self.name))
            frappe.db.sql("UPDATE `tabSC Quotation Comparison` SET selected_quotation = NULL WHERE name = %s AND selected_quotation = %s",
                          (c, self.name))
