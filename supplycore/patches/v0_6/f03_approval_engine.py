"""F03: quy tắc duyệt mặc định + chuyển trạng thái duyệt cũ sang approval_status / approval_log.

Quy tắc mặc định giữ nguyên hành vi đang chạy (ngưỡng lấy từ Cấu hình hệ thống lúc chạy patch):
- Đơn mua hàng: QL; thêm GĐ từ po_approval_threshold                       (UC-08)
- Hợp đồng khung: QL; thêm GĐ từ fc_executive_threshold                    (UC-03)
- Hóa đơn mua: lệch 3 chiều → GĐ; không qua PO → QL (GĐ nếu ≥ ngưỡng);
  khớp 3 chiều → GĐ nếu ≥ ngưỡng, dưới ngưỡng không cần duyệt               (UC-24)
- Phiếu chi: QL dưới ngưỡng, GĐ từ ngưỡng                                  (UC-25)
- Yêu cầu vật tư: QL                                                        (UC-07)
Trường cũ (approval_stage, manager_approved_by…) vẫn giữ, chỉ đọc, được đồng bộ ngược một phiên bản.
"""

import json

import frappe
from frappe.utils import flt, now

M, E = "SupplyCore Manager", "SupplyCore Executive"


def _step(no, role, lo=0, hi=0):
    return {"step_no": no, "role": role, "amount_from": lo, "amount_to": hi, "require_comment_on_reject": 1,
            "sla_hours": 24}


def default_rules():
    s = frappe.get_single("SupplyCore Settings")
    po_thr = flt(s.get("po_approval_threshold")) or 50_000_000
    fc_thr = flt(s.get("fc_executive_threshold")) or 500_000_000
    return [
        ("Đơn mua hàng", "SC Purchase Order", 10, None, [_step(1, M), _step(2, E, po_thr)]),
        ("Hợp đồng khung", "Framework Contract", 10, None, [_step(1, M), _step(2, E, fc_thr)]),
        ("Hóa đơn mua lệch 3 chiều", "SC Purchase Invoice", 10, 'doc.three_way_match_status == "Mismatch"',
         [_step(1, E)]),
        ("Hóa đơn mua không qua PO", "SC Purchase Invoice", 20, 'doc.three_way_match_status == "Not Applicable"',
         [_step(1, M, 0, po_thr), _step(2, E, po_thr)]),
        ("Hóa đơn mua vượt ngưỡng", "SC Purchase Invoice", 30, None, [_step(1, E, po_thr)]),
        ("Phiếu chi", "SC Payment Entry", 10, None, [_step(1, M, 0, po_thr), _step(2, E, po_thr)]),
        ("Yêu cầu vật tư", "SC Material Request", 10, None, [_step(1, M)]),
    ]


def ensure_default_rules():
    for name, dt, prio, cond, steps in default_rules():
        if frappe.db.exists("SC Approval Rule", name):
            continue
        frappe.get_doc({"doctype": "SC Approval Rule", "rule_name": name, "document_type": dt, "priority": prio,
                        "enabled": 1, "condition_python": cond, "steps": steps,
                        "description": "Quy tắc mặc định (F03-BR03) — tạo khi nâng cấp"}).insert(ignore_permissions=True)


def _snapshot(rule_name, amount):
    from supplycore.utils.approval import applicable_steps

    rule = frappe.get_doc("SC Approval Rule", rule_name)
    return applicable_steps(rule, flt(amount))


def _log(dt, name, idx, action, user, at, step_no=None, role=None, comment=None):
    frappe.get_doc({"doctype": "SC Approval Log", "parenttype": dt, "parentfield": "approval_log", "parent": name,
                    "idx": idx, "action": action, "user": user, "at": at, "step_no": step_no, "role": role,
                    "comment": comment}).db_insert()


def _set(dt, name, **vals):
    if "approval_steps" in vals:
        vals["approval_steps"] = json.dumps(vals["approval_steps"], ensure_ascii=False)
    frappe.db.set_value(dt, name, vals, update_modified=False)


def migrate_stage_doctype(dt, amount_field, rule_name):
    rows = frappe.db.sql(f"""select name, docstatus, approval_stage, manager_approved_by, manager_approved_at,
               executive_approved_by, executive_approved_at, rejection_reason, modified, {amount_field} as amount
        from `tab{dt}` where coalesce(approval_status,'') in ('', 'Nháp')""", as_dict=True)
    for r in rows:
        if frappe.db.exists("SC Approval Log", {"parenttype": dt, "parent": r.name}):
            continue
        idx = 0
        steps = _snapshot(rule_name, r.amount)
        if r.manager_approved_by:
            idx += 1
            _log(dt, r.name, idx, "Duyệt", r.manager_approved_by, r.manager_approved_at or r.modified, 1, M,
                 "Chuyển từ dữ liệu cũ")
        if r.executive_approved_by:
            idx += 1
            _log(dt, r.name, idx, "Duyệt", r.executive_approved_by, r.executive_approved_at or r.modified, 2, E,
                 "Chuyển từ dữ liệu cũ")
        stage = r.approval_stage or "Draft"
        if r.docstatus >= 1 or stage == "Approved":
            _set(dt, r.name, approval_status="Đã duyệt", approval_rule=rule_name, approval_steps=steps,
                 current_step=steps[-1]["step_no"] if steps else 0)
        elif stage == "Rejected":
            idx += 1
            _log(dt, r.name, idx, "Từ chối", "Administrator", r.modified, comment=r.rejection_reason)
            _set(dt, r.name, approval_status="Từ chối", approval_rule=rule_name, approval_steps=steps)
        elif stage in ("Manager Review", "Executive Review"):
            want = M if stage == "Manager Review" else E
            cur = next((s for s in steps if s["role"] == want), steps[0] if steps else None)
            _set(dt, r.name, approval_status="Chờ duyệt", approval_rule=rule_name, approval_steps=steps,
                 current_step=cur["step_no"] if cur else 0, step_started_at=r.modified)
        else:
            _set(dt, r.name, approval_status="Nháp")


def execute():
    for dt in ("sc_approval_step", "sc_approval_log", "sc_approval_rule", "sc_approval_delegation"):
        frappe.reload_doc("supplycore", "doctype", dt)
    frappe.reload_doc("supplycore", "doctype", "sc_purchase_order")
    frappe.reload_doc("supplycore", "doctype", "sc_material_request")
    frappe.reload_doc("m1_contract", "doctype", "framework_contract")
    frappe.reload_doc("m8_accounting", "doctype", "sc_purchase_invoice")
    frappe.reload_doc("m8_accounting", "doctype", "sc_payment_entry")

    ensure_default_rules()
    migrate_stage_doctype("SC Purchase Order", "grand_total", "Đơn mua hàng")
    migrate_stage_doctype("Framework Contract", "total_value", "Hợp đồng khung")

    # PI / PE: trước đây "submit = duyệt" → đã submit coi là Đã duyệt
    for dt in ("SC Purchase Invoice", "SC Payment Entry"):
        frappe.db.sql(f"""update `tab{dt}` set approval_status = if(docstatus >= 1, 'Đã duyệt', 'Nháp')
                          where coalesce(approval_status,'') in ('', 'Nháp')""")

    # MR: duyệt sau submit — Pending = Chờ duyệt bậc 1, Rejected = Từ chối, còn lại đã submit = Đã duyệt
    steps = _snapshot("Yêu cầu vật tư", 0)
    for r in frappe.db.sql("""select name, docstatus, status, modified, rejection_reason from `tabSC Material Request`
                              where coalesce(approval_status,'') in ('', 'Nháp')""", as_dict=True):
        if r.docstatus == 0:
            continue
        if r.status == "Pending" and r.docstatus == 1:
            _set("SC Material Request", r.name, approval_status="Chờ duyệt", approval_rule="Yêu cầu vật tư",
                 approval_steps=steps, current_step=1, step_started_at=r.modified)
        elif r.status == "Rejected":
            _log("SC Material Request", r.name, 1, "Từ chối", "Administrator", r.modified, comment=r.rejection_reason)
            _set("SC Material Request", r.name, approval_status="Từ chối", approval_rule="Yêu cầu vật tư",
                 approval_steps=steps)
        elif r.status != "Cancelled":
            _set("SC Material Request", r.name, approval_status="Đã duyệt", approval_rule="Yêu cầu vật tư",
                 approval_steps=steps, current_step=1)
