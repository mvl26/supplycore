"""SC Supplier Reconciliation."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCSupplierReconciliation(Document):
    def validate(self):
        from supplycore.utils.supplier_recon import validate_recon
        validate_recon(self)

    def before_submit(self):
        from supplycore.utils.supplier_recon import before_submit
        before_submit(self)

    def before_approval_start(self):
        # Không trình KTT ký khi NCC chưa xác nhận / chênh lệch chưa giải thích / BR01; UX-R4-G3-04: chỉ KTT chốt
        from supplycore.utils.supplier_recon import before_submit
        before_submit(self)

    def before_cancel(self):
        from supplycore.utils.supplier_recon import before_cancel
        before_cancel(self)

    @frappe.whitelist()
    def request_sign(self):
        # UX-R4-G3-04: Kế toán chuyển Kế toán trưởng ký chốt
        from supplycore.utils.supplier_recon import request_sign
        return request_sign(self)

    def on_submit(self):
        from supplycore.utils.supplier_recon import on_submit
        on_submit(self)

    def on_cancel(self):
        from supplycore.utils.supplier_recon import on_cancel
        on_cancel(self)

    @frappe.whitelist()
    def recompute(self):
        self.flags.recompute = True
        self.save()

    @frappe.whitelist()
    def send_to_supplier(self):
        from supplycore.utils.supplier_recon import send_to_supplier
        return send_to_supplier(self)

    @frappe.whitelist()
    def record_supplier_balance(self, supplier_closing, source=None, note=None):
        from supplycore.utils.supplier_recon import apply_supplier_balance
        return apply_supplier_balance(self, supplier_closing, source or "Bản ký scan", note)
