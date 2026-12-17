"""SC Journal Export."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCJournalExport(Document):
    def validate(self):
        from supplycore.utils.journal_export import validate_export
        validate_export(self)

    def before_submit(self):
        from supplycore.utils.journal_export import before_submit
        before_submit(self)

    def on_submit(self):
        from supplycore.utils.journal_export import on_submit
        on_submit(self)

    def on_cancel(self):
        from supplycore.utils.journal_export import on_cancel
        on_cancel(self)

    @frappe.whitelist()
    def precheck(self):
        from supplycore.utils.journal_export import precheck
        res = precheck(self)
        if self.docstatus == 0 and not self.is_new():
            self.db_set({"check_result": self.check_result, "entry_count": res["entries"], "total_debit": res["debit"],
                         "total_credit": res["credit"]})
        # UX-V31-02: báo kết quả bằng thông báo đúng mức (trước đây luôn hiện "Đã thực hiện" màu xanh)
        if res["messages"]:
            # UX-V32-12: thông điệp do hệ thống sinh — không mã hóa dấu nháy (trước đây hiện &quot;)
            frappe.msgprint("\n".join(m.replace("<", "‹").replace(">", "›") for m in res["messages"]),
                            title=_("Chưa xuất được") if not res["ok"] else _("Lưu ý khi xuất"),
                            indicator="red" if not res["ok"] else "orange")
        return res
