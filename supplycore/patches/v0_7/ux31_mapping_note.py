"""UX-V31-09: ghi chú ánh xạ mẫu không lộ mã nội bộ "F36"."""
import frappe


def execute():
    frappe.db.sql("""UPDATE `tabSC Account Mapping`
        SET note = REPLACE(note, 'Mẫu F36 — KTT', 'Ánh xạ mẫu — Kế toán trưởng')
        WHERE note LIKE 'Mẫu F36 — KTT%%'""")
