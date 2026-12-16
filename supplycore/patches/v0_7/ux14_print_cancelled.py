"""UX-V14-05 (F04-BR02): chứng từ đã hủy vẫn in được, mẫu in tự có chữ chìm "ĐÃ HỦY"."""
import frappe


def execute():
    frappe.db.set_single_value("Print Settings", "allow_print_for_cancelled", 1)
