"""UX-V64-08: NCC còn trỏ hồ sơ thẩm định đã hủy — bỏ liên kết."""

import frappe


def execute():
    frappe.db.sql("""update `tabSC Supplier` s join `tabSC Supplier Onboarding` o on o.name = s.sc_onboarding
                     set s.sc_onboarding = null where o.docstatus = 2""")
