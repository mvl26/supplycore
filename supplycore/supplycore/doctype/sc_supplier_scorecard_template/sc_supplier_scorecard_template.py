"""SC Supplier Scorecard Template."""

import frappe
from frappe import _
from frappe.model.document import Document


class SCSupplierScorecardTemplate(Document):
    def validate(self):
        total = sum(frappe.utils.flt(r.weight) for r in self.criteria)
        if abs(total - 100) > 0.01:
            frappe.throw(frappe._("Tổng trọng số phải bằng 100% (hiện {0}%)").format(total))
        for r in self.criteria:
            if r.source == "Tự động" and not r.metric_key:
                frappe.throw(frappe._("Tiêu chí tự động {0} phải chọn chỉ số").format(r.criterion))
        if self.is_default:
            frappe.db.sql("UPDATE `tabSC Supplier Scorecard Template` SET is_default = 0 WHERE name != %s", self.name)
