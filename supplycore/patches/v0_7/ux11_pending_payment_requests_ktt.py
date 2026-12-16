"""UX-P02: đề nghị thanh toán trình trước khi đổi quy tắc (ux08) vẫn mang bậc 1 "Kế toán" trong approval_steps
(F03-BR04 giữ các bậc lúc trình). Phiếu còn chờ ở bậc 1 → đổi sang Kế toán trưởng; phiếu đã qua bậc 1 giữ nguyên."""
import json

import frappe


def execute():
    for d in frappe.get_all("SC Payment Request", filters={"approval_status": "Chờ duyệt", "current_step": 1},
                            fields=["name", "approval_steps"]):
        steps = json.loads(d.approval_steps or "[]")
        changed = False
        for s in steps:
            if int(s.get("step_no") or 0) == 1 and s.get("role") == "SupplyCore Accountant":
                s["role"], changed = "SupplyCore Chief Accountant", True
        if changed:
            frappe.db.set_value("SC Payment Request", d.name, "approval_steps", json.dumps(steps, ensure_ascii=False),
                                update_modified=False)
