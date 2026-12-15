"""F07: quy tắc định dạng mã dùng chung mẫu (TẮT — bật sau khi đối chiếu quyết định hiện hành của BYT)."""

import frappe


def execute():
    frappe.reload_doc("supplycore", "doctype", "sc_code_format_rule")
    frappe.reload_doc("supplycore", "doctype", "sc_item")
    if not frappe.db.exists("SC Code Format Rule", "Mã dùng chung VTYT (mẫu)"):
        frappe.get_doc({
            "doctype": "SC Code Format Rule", "rule_name": "Mã dùng chung VTYT (mẫu)", "code_field": "common_code",
            "regex": r"N\d{2}\.\d{2}\.\d{3}\.\d{4}\.\d{3}\.\d{4}", "enabled": 0,
            "description": "Mẫu dạng Nxx.xx.xxx.xxxx.xxx.xxxx. Đối chiếu QĐ 7603/QĐ-BYT và văn bản sửa đổi đang "
                           "hiệu lực rồi sửa biểu thức và bật. Khi chưa bật quy tắc nào, hệ thống không kiểm tra định dạng.",
        }).insert(ignore_permissions=True)
