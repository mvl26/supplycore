"""UX-B07: System Settings.time_zone trống → Frappe mặc định Asia/Kolkata (+5:30), giờ chứng từ lệch 1,5 giờ."""

import frappe

TZ = "Asia/Ho_Chi_Minh"


def execute():
    if not frappe.db.get_single_value("System Settings", "time_zone"):
        frappe.db.set_single_value("System Settings", "time_zone", TZ)
        frappe.clear_cache()
