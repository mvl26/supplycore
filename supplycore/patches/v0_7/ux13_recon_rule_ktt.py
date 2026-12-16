"""UX-V13-03: biên bản đối chiếu công nợ do Kế toán trưởng ký (F35, F03-BR03) — quy tắc mẫu đang để bậc "Kế toán".
Chỉ đổi khi quy tắc vẫn là bản mặc định (bậc 1 = Kế toán); biên bản đang chờ ở bậc 1 chuyển sang Kế toán trưởng."""
import json

import frappe

RULE = "Đối chiếu công nợ NCC"
OLD, NEW = "SupplyCore Accountant", "SupplyCore Chief Accountant"


def execute():
    if frappe.db.exists("SC Approval Rule", RULE):
        rule = frappe.get_doc("SC Approval Rule", RULE)
        if len(rule.steps) == 1 and rule.steps[0].role == OLD:
            rule.steps[0].role = NEW
            rule.description = "F35: Kế toán lập, Kế toán trưởng ký biên bản"
            rule.flags.ignore_permissions = True
            rule.save()
    for d in frappe.get_all("SC Supplier Reconciliation", filters={"approval_status": "Chờ duyệt", "current_step": 1},
                            fields=["name", "approval_steps"]):
        steps = json.loads(d.approval_steps or "[]")
        changed = False
        for s in steps:
            if int(s.get("step_no") or 0) == 1 and s.get("role") == OLD:
                s["role"], changed = NEW, True
        if changed:
            frappe.db.set_value("SC Supplier Reconciliation", d.name, "approval_steps", json.dumps(steps, ensure_ascii=False),
                                update_modified=False)
