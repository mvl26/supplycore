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
                frappe.throw(_("Dòng {0}: số lượng và đơn giá phải > 0").format(r.idx))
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
