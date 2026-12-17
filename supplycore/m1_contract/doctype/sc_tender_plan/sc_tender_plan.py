"""SC Tender Plan."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCTenderPlan(Document):
    def validate(self):
        from supplycore.utils.tender import validate_plan
        validate_plan(self)

    def before_submit(self):
        from supplycore.utils.tender import before_submit_plan
        before_submit_plan(self)

    def on_submit(self):
        from supplycore.utils.tender import on_submit_plan
        on_submit_plan(self)

    def before_approval_start(self):
        # UX-Q02 (F14-AC03): kiểm căn cứ giá ngay lúc Trình duyệt (bộ máy duyệt ghi trạng thái không qua validate)
        from supplycore.utils.tender import _check_ready
        _check_ready(self)

    def after_approval_set(self):
        # UX-V21-05: "Trạng thái" theo bước duyệt (trước đây vẫn ghi Nháp khi đang chờ duyệt)
        if self.docstatus == 0:
            st = "Chờ duyệt" if self.get("approval_status") in ("Chờ duyệt", "Đã duyệt") else "Nháp"
            if self.status != st:
                self.db_set("status", st, update_modified=False)

    def on_trash(self):
        from supplycore.utils.tender import plan_on_trash
        plan_on_trash(self)

    def before_cancel(self):
        from supplycore.utils.tender import before_cancel_plan
        before_cancel_plan(self)

    def on_cancel(self):
        from supplycore.utils.tender import on_cancel_plan
        on_cancel_plan(self)

    @frappe.whitelist()
    def add_package(self, package_name, selection_method="Đấu thầu rộng rãi"):
        from supplycore.utils.tender import add_package
        return add_package(self, package_name, selection_method)

    @frappe.whitelist()
    def set_decision(self, decision_no, decision_date=None):
        self.check_permission("write")
        self.db_set({"decision_no": decision_no, "decision_date": decision_date})
        return decision_no
