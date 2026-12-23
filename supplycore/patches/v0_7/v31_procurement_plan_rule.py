"""UX-V31-Q6 (BUG-D5-04): quy tắc duyệt Kế hoạch mua sắm theo quyết định BA 22/12/2026.

TP VT duyệt mọi kế hoạch; vượt ngân sách hoặc vượt ngưỡng tiền thì thêm Giám đốc.
Ngưỡng mặc định 500.000.000 ₫ (bậc 2 "amount_from") — chờ BA nêu số chính thức, sửa ngay trên quy tắc duyệt."""
import frappe

RULE = "Kế hoạch mua sắm"
THRESHOLD = 500_000_000


def execute():
    if frappe.db.exists("SC Approval Rule", RULE) or frappe.db.exists("SC Approval Rule", {"document_type": "Procurement Plan"}):
        return
    frappe.get_doc({
        "doctype": "SC Approval Rule", "rule_name": RULE, "document_type": "Procurement Plan", "enabled": 1, "priority": 0,
        "description": "BA 22/12 (Q6): TP VT duyệt; vượt ngân sách hoặc từ 500.000.000 ₫ thêm GĐ (ngưỡng chờ BA nêu số)",
        "steps": [
            {"step_no": 1, "role": "SupplyCore Manager", "sla_hours": 48},
            {"step_no": 2, "role": "SupplyCore Executive", "amount_from": THRESHOLD, "sla_hours": 48,
             "force_condition": "flt(doc.budget) > 0 and flt(doc.total_estimated_cost) > flt(doc.budget)"},
        ],
    }).insert(ignore_permissions=True)
