"""F27: khóa kỳ kho."""

import frappe


def execute():
    frappe.reload_doc("supplycore", "doctype", "sc_period_closing")
