"""UX-B02: phiếu lĩnh/cấp phát theo người bệnh định danh bằng mã lượt khám, ẩn trường bệnh nhân (F31-BR01)."""

import frappe


def execute():
    frappe.reload_doc("m7_dispensing", "doctype", "sc_dispensing_request")
    frappe.reload_doc("m7_dispensing", "doctype", "sc_patient_dispensing")
    frappe.reload_doc("m10_traceability", "doctype", "sc_recall_affected_item")
