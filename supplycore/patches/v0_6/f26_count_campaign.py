"""F26: đợt kiểm kê theo hội đồng; tài khoản thừa / thiếu; quy tắc duyệt xử lý chênh lệch."""

import frappe


def execute():
    for dt in ("sc_count_campaign_sheet", "sc_count_book_line", "sc_stock_count_campaign", "sc_ics_item",
               "sc_inventory_count_sheet", "sc_sr_item"):
        frappe.reload_doc("m9_stocktake", "doctype", dt)
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
    for code, name, root, typ in (("711", "Thu nhập khác", "Income", "Income"),
                                  ("1381", "Tài sản thiếu chờ xử lý", "Asset", None)):
        if not frappe.db.exists("SC GL Account", code):
            try:
                frappe.get_doc({"doctype": "SC GL Account", "account_code": code, "account_name": name, "root_type": root,
                                "account_type": typ}).insert(ignore_permissions=True)
            except Exception:
                frappe.log_error(title="F26 tạo TK", message=frappe.get_traceback())
    s = frappe.get_single("SupplyCore Settings")
    if not s.count_surplus_account and frappe.db.exists("SC GL Account", "711"):
        frappe.db.set_single_value("SupplyCore Settings", "count_surplus_account", "711")
    if not s.count_shortage_account and frappe.db.exists("SC GL Account", "1381"):
        frappe.db.set_single_value("SupplyCore Settings", "count_shortage_account", "1381")
    if not frappe.db.exists("SC Approval Rule", "Xử lý chênh lệch kiểm kê"):
        lim = frappe.db.get_single_value("SupplyCore Settings", "large_variance_threshold") or 10_000_000
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": "Xử lý chênh lệch kiểm kê",
                        "document_type": "SC Stock Count Campaign", "enabled": 1, "priority": 0,
                        "description": "F26: Trưởng phòng VT duyệt; chênh lệch lớn Giám đốc duyệt",
                        "steps": [{"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 48},
                                  {"step_no": 2, "role": "SupplyCore Executive", "sla_hours": 72, "amount_from": lim}]}
                       ).insert(ignore_permissions=True)
