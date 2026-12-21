"""SC Transfer Receipt."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCTransferReceipt(Document):
    def validate(self):
        from supplycore.utils.transfer_receipt import validate
        validate(self)

    def on_submit(self):
        from supplycore.utils.transfer_receipt import on_submit
        on_submit(self)

    def on_cancel(self):
        frappe.throw(_("Không hủy phiếu xác nhận nhận hàng. Chênh lệch xử lý bằng phiếu điều chỉnh (có duyệt) hoặc phiếu chuyển trả."))

    @frappe.whitelist()
    def resolve_shortage(self, action=None):
        from supplycore.utils.transfer_receipt import resolve_shortage
        return resolve_shortage(self, action)

    @frappe.whitelist()
    def resolve_damaged(self, action=None):
        from supplycore.utils.transfer_receipt import resolve_damaged
        return resolve_damaged(self, action)
