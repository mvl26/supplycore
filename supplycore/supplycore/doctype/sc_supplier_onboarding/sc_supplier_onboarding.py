"""SC Supplier Onboarding."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCSupplierOnboarding(Document):
    def validate(self):
        from supplycore.utils.supplier_onboarding import validate
        validate(self)

    def before_approval_start(self):
        """UX-V11-06: không trình duyệt hồ sơ chưa kiểm — cùng điều kiện khi duyệt xong (before_submit)."""
        from supplycore.utils.supplier_onboarding import before_submit
        before_submit(self)

    def approval_warnings(self):
        # UX-V63-10: tính lại theo giấy tờ hiện tại của NCC (không dùng giá trị lưu lúc trước)
        st, missing = self.doc_status, self.doc_missing
        if self.docstatus == 0 and self.supplier:
            from supplycore.utils.supplier_docs import compute_status
            st, _blocked, miss = compute_status(frappe.get_doc("SC Supplier", self.supplier))
            missing = ", ".join(miss) or None
        if st and st != "Đủ":
            return [_("Hồ sơ giấy tờ NCC: {0}{1}").format(st, f" — thiếu {missing}" if missing else "")]
        return []

    def before_submit(self):
        from supplycore.utils.supplier_onboarding import before_submit
        before_submit(self)

    def on_submit(self):
        from supplycore.utils.supplier_onboarding import on_submit
        on_submit(self)

    def on_cancel(self):
        from supplycore.utils.supplier_onboarding import on_cancel
        on_cancel(self)

    def on_approval_rejected(self, comment=None):
        from supplycore.utils.supplier_onboarding import on_approval_rejected
        on_approval_rejected(self, comment)

    def after_approval_set(self):
        from supplycore.utils.supplier_onboarding import after_approval_set
        after_approval_set(self)

    def on_trash(self):
        from supplycore.utils.supplier_onboarding import on_trash
        on_trash(self)
