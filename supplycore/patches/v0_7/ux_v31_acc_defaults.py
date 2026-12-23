"""UX-V31 (BA chốt 22/12/2026) — nhóm kế toán / thanh toán:
- Q9 (BUG-D4-14): bật "Bắt buộc có phiếu nhận trước khi ghi sổ hóa đơn mua"; hóa đơn dịch vụ không qua kho → quy tắc duyệt
  riêng, chỉ Kế toán trưởng duyệt.
- Q2 (D5-02 / D4-02): tạo TK 811 "Chi phí khác" (mặc định hạch toán hàng hủy / hủy theo thu hồi; xử lý hàng thiếu 1381).
Không đổi dữ liệu nghiệp vụ đã có, không sửa quy tắc duyệt cũ.
"""

import frappe


def execute():
    frappe.reload_doc("supplycore", "doctype", "supplycore_settings")
    frappe.reload_doc("m8_accounting", "doctype", "sc_purchase_invoice")
    frappe.reload_doc("m8_accounting", "doctype", "sc_e_invoice_line")
    frappe.reload_doc("m9_stocktake", "doctype", "sc_stock_reconciliation")
    frappe.db.set_single_value("SupplyCore Settings", "require_receipt_for_invoice", 1)
    if not frappe.db.exists("SC GL Account", "811") and not frappe.db.exists("SC GL Account", {"account_code": "811"}):
        try:
            frappe.get_doc({"doctype": "SC GL Account", "account_code": "811", "account_name": "Chi phí khác",
                            "root_type": "Expense", "account_type": "Expense"}).insert(ignore_permissions=True)
        except Exception:
            frappe.log_error(title="UX-V31 tạo TK 811", message=frappe.get_traceback())
    ensure_service_invoice_rule()


def ensure_service_invoice_rule():
    name = "Hóa đơn dịch vụ không qua kho"
    if frappe.db.exists("SC Approval Rule", name):
        return
    frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": name, "document_type": "SC Purchase Invoice", "priority": 5,
                    "enabled": 1, "condition_python": "cint(doc.service_invoice) and not doc.purchase_receipt",
                    "description": "UX-V31-Q9 (BA chốt D4-14): hóa đơn không có phiếu nhập — chỉ Kế toán trưởng duyệt",
                    "steps": [{"step_no": 1, "role": "SupplyCore Chief Accountant", "amount_from": 0, "amount_to": 0,
                               "require_comment_on_reject": 1, "sla_hours": 24},
                              # UX-R6-R6-G3-04 (tạm, chờ BA xác nhận): ≥ 50 triệu thêm Giám đốc như hóa đơn thường
                              {"step_no": 2, "role": "SupplyCore Executive", "amount_from": 50000000, "amount_to": 0,
                               "require_comment_on_reject": 1, "sla_hours": 24}]}).insert(ignore_permissions=True)
