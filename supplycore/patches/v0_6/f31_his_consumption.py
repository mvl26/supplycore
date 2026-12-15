"""F31: tiêu hao theo lượt khám từ HIS — index idempotent, nguồn HIS mặc định (tắt, chờ TH cấu hình token).

Không xóa dữ liệu cá nhân ở đây. Bước xóa / ẩn danh dữ liệu người bệnh hiện có nằm trong
supplycore/patches/manual/f31_remove_patient_pii.py và chỉ chạy tay khi có văn bản xác nhận của bệnh viện.
"""

import frappe


def execute():
    for dt in ("sc_integration_source", "sc_consumption_record", "sc_integration_log", "sc_patient_dispensing"):
        frappe.reload_doc("m7_dispensing", "doctype", dt)
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
    frappe.db.add_unique("SC Consumption Record", ["his_source", "his_record_id"], constraint_name="uniq_his_record")
    frappe.db.add_index("SC Consumption Record", ["encounter_id"])
    if not frappe.db.get_single_value("SupplyCore Settings", "his_log_retention_days"):
        frappe.db.set_single_value("SupplyCore Settings", "his_log_retention_days", 90)
    if not frappe.db.exists("SC Integration Source", "HIS"):
        frappe.get_doc({"doctype": "SC Integration Source", "source_code": "HIS", "source_name": "Phần mềm HIS bệnh viện", "enabled": 0,
                        "description": "Bật và đặt token khi HIS sẵn sàng gửi dữ liệu tiêu hao theo lượt khám (F31)"}).insert(ignore_permissions=True)
