"""SC Contract Amendment."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCContractAmendment(Document):
    def validate(self):
        from supplycore.utils.contract_amendment import validate
        validate(self)

    def before_approval_start(self):
        from supplycore.utils.contract_amendment import before_approval_start
        before_approval_start(self)

    def before_submit(self):
        from supplycore.utils.contract_amendment import before_submit
        before_submit(self)

    def on_submit(self):
        from supplycore.utils.contract_amendment import on_submit
        on_submit(self)

    def before_cancel(self):
        # FC-OPT-ADD: chỉ phụ lục "Thêm mặt hàng" hủy được, khi các dòng thêm chưa đặt hàng
        from supplycore.utils.contract_amendment import before_cancel
        before_cancel(self)

    def on_cancel(self):
        from supplycore.utils.contract_amendment import on_cancel
        on_cancel(self)

    @frappe.whitelist()
    def load_lines(self):
        from supplycore.utils.contract_amendment import load_lines
        return load_lines(self)
