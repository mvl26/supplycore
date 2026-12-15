"""SC Batch Status Change."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCBatchStatusChange(Document):
    def validate(self):
        from supplycore.utils.batch_status import validate_change
        validate_change(self)

    def before_submit(self):
        from supplycore.utils.batch_status import check_change_approver
        check_change_approver(self)

    def on_submit(self):
        from supplycore.utils.batch_status import apply_change
        apply_change(self)

    def on_cancel(self):
        frappe.throw(_("Không hủy phiếu đổi trạng thái; lập phiếu mới để đổi ngược"))
