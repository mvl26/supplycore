"""UX-R6 (lượt test 6, nhóm G3 kế toán):
- R6-G3-06: tạo TK 1388 "Phải thu khác" (lựa chọn xử lý hàng thiếu 1381 → bắt bồi thường), giống cách tạo TK 811.
- R6-G3-04 (tạm, chờ BA xác nhận): quy tắc "Hóa đơn dịch vụ không qua kho" thêm bậc Giám đốc từ 50.000.000 ₫
  (ngưỡng GĐ như hóa đơn mua thường). Idempotent; không đổi dữ liệu nghiệp vụ, không đổi DocPerm.
"""

import frappe


def execute():
    if not frappe.db.exists("SC GL Account", "1388") and not frappe.db.exists("SC GL Account", {"account_code": "1388"}):
        try:
            frappe.get_doc({"doctype": "SC GL Account", "account_code": "1388", "account_name": "Phải thu khác",
                            "root_type": "Asset"}).insert(ignore_permissions=True)
        except Exception:
            frappe.log_error(title="UX-R6-G3-06 tạo TK 1388", message=frappe.get_traceback())
    name = "Hóa đơn dịch vụ không qua kho"
    if not frappe.db.exists("SC Approval Rule", name):
        from supplycore.patches.v0_7.ux_v31_acc_defaults import ensure_service_invoice_rule
        ensure_service_invoice_rule()
        return
    rule = frappe.get_doc("SC Approval Rule", name)
    if any(s.role == "SupplyCore Executive" for s in rule.steps):
        return
    nxt = max([int(s.step_no or 0) for s in rule.steps] or [0]) + 1
    rule.append("steps", {"step_no": nxt, "role": "SupplyCore Executive", "amount_from": 50000000, "amount_to": 0,
                          "require_comment_on_reject": 1, "sla_hours": 24})
    rule.flags.ignore_permissions = True
    rule.save()
