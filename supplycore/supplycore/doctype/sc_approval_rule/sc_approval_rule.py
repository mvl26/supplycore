"""SC Approval Rule — quy tắc duyệt nhiều bậc (F03)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt


class SCApprovalRule(Document):
    def validate(self):
        from supplycore.utils.approval import REGISTRY

        if self.document_type not in REGISTRY:
            frappe.throw(_("Chứng từ {0} chưa dùng bộ máy duyệt. Chọn một trong: {1}").format(
                self.document_type, ", ".join(REGISTRY)))
        if not self.steps:
            frappe.throw(_("Quy tắc cần ít nhất một bậc duyệt"))
        seen = set()
        for s in self.steps:
            if cint(s.step_no) <= 0:
                frappe.throw(_("Dòng {0}: số bậc phải ≥ 1").format(s.idx))
            key = (cint(s.step_no), flt(s.amount_from), flt(s.amount_to))
            if key in seen:
                frappe.throw(_("Dòng {0}: trùng bậc {1}").format(s.idx, s.step_no))
            seen.add(key)
            if flt(s.amount_to) and flt(s.amount_to) <= flt(s.amount_from):
                frappe.throw(_("Dòng {0}: 'Đến dưới' phải lớn hơn 'Từ số tiền'").format(s.idx))
            if cint(s.sla_hours) < 0:
                frappe.throw(_("Dòng {0}: SLA không âm").format(s.idx))
        if self.condition_amount_field:
            df = frappe.get_meta(self.document_type).get_field(self.condition_amount_field)
            if not df or df.fieldtype not in ("Currency", "Float", "Int", "Percent"):
                frappe.throw(_("Trường số tiền {0} không có hoặc không phải kiểu số trong {1}").format(
                    self.condition_amount_field, self.document_type))
        if (self.condition_python or "").strip():
            try:
                compile(self.condition_python.strip(), "<condition>", "eval")
            except SyntaxError as e:
                frappe.throw(_("Điều kiện thêm sai cú pháp: {0}").format(e))

    def on_update(self):
        frappe.clear_document_cache(self.doctype, self.name)
