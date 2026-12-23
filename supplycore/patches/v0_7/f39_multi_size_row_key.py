"""F39 (NT-15): dòng hợp đồng / dòng kết quả trúng thầu hiện có nhận khóa ổn định row_key. Không thêm dòng cỡ —
dòng không khai cỡ giữ hành vi cũ (mã của dòng là mã duy nhất), số đã đặt / đã nhận / còn lại không đổi."""

import frappe


def execute():
    frappe.reload_doc("m1_contract", "doctype", "fc_item_size")
    for dt in ("fc_item", "framework_contract", "sc_award_decision_item", "sc_award_decision",
               "sc_contract_amendment_line", "sc_contract_amendment"):
        frappe.reload_doc("m1_contract", "doctype", dt)
    for dt in ("sc_purchase_order_item", "sc_material_request_item"):
        frappe.reload_doc("supplycore", "doctype", dt)
    for table in ("tabFC Item", "tabSC Award Decision Item"):
        names = frappe.db.sql_list(f"SELECT name FROM `{table}` WHERE IFNULL(row_key, '') = ''")
        for n in names:
            frappe.db.sql(f"UPDATE `{table}` SET row_key = %s WHERE name = %s", (frappe.generate_hash(length=10), n))
