"""F15: kết quả lựa chọn nhà thầu, liên kết dòng hợp đồng với kết quả; HĐ cũ không liên kết gói (dữ liệu chuyển đổi)."""

import frappe


def execute():
    for dt in ("sc_award_decision_item", "sc_award_decision", "fc_item", "framework_contract"):
        frappe.reload_doc("m1_contract", "doctype", dt)
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
