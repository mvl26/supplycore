"""F34: đề nghị thanh toán — quy tắc duyệt KTT → GĐ, hạn thanh toán hợp đồng mặc định 90 ngày."""

import frappe


def execute():
    for dt in ("sc_payment_request_invoice", "sc_payment_request_doc", "sc_payment_request", "sc_payment_entry", "sc_purchase_invoice"):
        frappe.reload_doc("m8_accounting", "doctype", dt)
    frappe.reload_doc("m1_contract", "doctype", "framework_contract")
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
    frappe.db.sql("UPDATE `tabFramework Contract` SET sc_payment_terms_days = 90 WHERE IFNULL(sc_payment_terms_days, 0) = 0")
    s = frappe.get_single("SupplyCore Settings")
    if not s.payment_export_columns:
        frappe.db.set_single_value("SupplyCore Settings", "payment_export_columns",
                                   "STT=idx\nĐơn vị thụ hưởng=bank_account_holder\nSố tài khoản=bank_account_no\nNgân hàng=bank_name\n"
                                   "Số tiền=net_total\nNội dung=remarks")
    if not s.invoice_due_alert_days:
        frappe.db.set_single_value("SupplyCore Settings", "invoice_due_alert_days", 7)
    if not frappe.db.exists("SC Approval Rule", "Đề nghị thanh toán"):
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Đề nghị thanh toán", "document_type": "SC Payment Request",
                        "enabled": 1, "priority": 0, "description": "F34: Kế toán trưởng kiểm soát → Giám đốc duyệt",
                        "steps": [{"step_no": 1, "role": "SupplyCore Chief Accountant", "sla_hours": 24},
                                  {"step_no": 2, "role": "SupplyCore Executive", "sla_hours": 48}]}).insert(ignore_permissions=True)
