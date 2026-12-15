"""F32: chi phí vật tư theo khoa — trường ngân sách / trung tâm chi phí trên SC Department."""

import frappe


def execute():
    frappe.reload_doc("supplycore", "doctype", "sc_department")
    frappe.db.sql("""UPDATE `tabSC Department` SET sc_budget_basis = 'Cố định' WHERE IFNULL(sc_budget_basis, '') = ''""")
