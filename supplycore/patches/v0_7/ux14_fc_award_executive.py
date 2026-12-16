"""UX-V14-03: hợp đồng ký theo kết quả lựa chọn nhà thầu do Giám đốc ký (F15) — bậc GĐ của quy tắc "Hợp đồng khung"
áp cho mọi hợp đồng có award_decision, bất kể giá trị. Chỉ thêm khi bậc GĐ chưa có điều kiện riêng."""
import frappe

RULE = "Hợp đồng khung"
COND = "doc.award_decision"


def execute():
    if not frappe.db.exists("SC Approval Rule", RULE):
        return
    rule = frappe.get_doc("SC Approval Rule", RULE)
    for s in rule.steps:
        if s.role == "SupplyCore Executive" and not (s.get("force_condition") or "").strip():
            s.force_condition = COND
            rule.flags.ignore_permissions = True
            rule.save()
            return
