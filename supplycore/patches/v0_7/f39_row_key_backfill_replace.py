"""HDND-B: dòng hợp đồng thêm bằng phụ lục "Thay hàng" trước bản sửa chưa có row_key — bổ sung khóa (idempotent)."""

import frappe


def execute():
    for table in ("tabFC Item", "tabSC Award Decision Item"):
        for n in frappe.db.sql_list(f"SELECT name FROM `{table}` WHERE IFNULL(row_key, '') = ''"):
            frappe.db.sql(f"UPDATE `{table}` SET row_key = %s WHERE name = %s", (frappe.generate_hash(length=10), n))
