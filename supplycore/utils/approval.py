"""F03 — Bộ máy phê duyệt dùng chung.

Một chứng từ đăng ký trong REGISTRY có các trường:
    approval_status (Nháp / Chờ duyệt / Đã duyệt / Từ chối), current_step, approval_rule,
    step_started_at, approval_steps (JSON: các bậc tại thời điểm trình — BR04), approval_log (bảng con).

Luồng:  Nháp/Từ chối → start() → Chờ duyệt bậc n → approve() … → Đã duyệt (→ tự submit nếu cấu hình)
        Chờ duyệt → reject() → Từ chối → sửa → start() lại.
Chứng từ "post_submit" (SC Material Request) được duyệt SAU khi submit: on_submit gọi start().

Ghi DB bằng db_set + db_insert dòng log (không gọi doc.save()) để không chạy lại validate nghiệp vụ
của chứng từ khi chỉ đổi trạng thái duyệt — giống cách các hàm approve_* cũ làm.
"""

import json

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, flt, get_datetime, getdate, now, now_datetime, today

DRAFT, PENDING, APPROVED, REJECTED = "Nháp", "Chờ duyệt", "Đã duyệt", "Từ chối"
LOG_SUBMIT, LOG_APPROVE, LOG_REJECT, LOG_RESET = "Trình duyệt", "Duyệt", "Từ chối", "Trả lại"
ALERT_TYPE = "approval_overdue"

MANAGER, EXECUTIVE = "SupplyCore Manager", "SupplyCore Executive"
ROLE_LABELS = {MANAGER: "Trưởng phòng VT / Trưởng khoa Dược (QL)", EXECUTIVE: "Giám đốc (GĐ)", "SupplyCore Accountant": "Kế toán",
               "SupplyCore Purchaser": "Mua sắm", "SupplyCore Council Member": "Hội đồng", "SupplyCore Storekeeper": "Thủ kho",
               "SupplyCore Ward Staff": "Điều dưỡng khoa", "QC Officer": "Kiểm nhập (QC)",
               "Chemical Safety Officer": "An toàn hóa chất", "SupplyCore Chemical Safety": "An toàn hóa chất",
               "SupplyCore Chief Accountant": "Kế toán trưởng", "SupplyCore Tender Officer": "Tổ đấu thầu",
               "SupplyCore Council Member": "Thành viên hội đồng"}


def role_label(role):
    return ROLE_LABELS.get(role) or _(role)

# Cấu hình từng loại chứng từ.
#   amount      : trường số tiền mặc định (rule có thể đổi bằng condition_amount_field)
#   items       : (bảng con, trường mã hàng) để lấy nhóm hàng
#   warehouse   : trường kho để khớp condition_warehouses
#   auto_submit : Đã duyệt bậc cuối thì tự submit (chỉ chứng từ duyệt trước khi submit)
#   post_submit : duyệt sau khi submit (trạng thái nghiệp vụ do controller cập nhật)
#   party       : trường hiển thị trên danh sách "Chờ tôi duyệt"
#   legacy      : đồng bộ ngược các trường cũ (approval_stage, manager_approved_by…) — giữ một phiên bản
_LEGACY_STAGE = {
    "stage_field": "approval_stage",
    "roles": {
        MANAGER: ("manager_approved_by", "manager_approved_at", "manager_comment"),
        EXECUTIVE: ("executive_approved_by", "executive_approved_at", "executive_comment"),
    },
}
REGISTRY = {
    "SC Purchase Order": {"label": "Đơn mua hàng", "amount": "grand_total", "items": ("items", "item"),
                          "warehouse": "to_warehouse", "auto_submit": True, "party": "supplier",
                          "legacy": _LEGACY_STAGE},
    "Framework Contract": {"label": "Hợp đồng khung", "amount": "total_value", "items": ("items", "item_code"),
                           "auto_submit": True, "party": "supplier", "legacy": _LEGACY_STAGE},
    "SC Purchase Invoice": {"label": "Hóa đơn mua", "amount": "grand_total", "items": ("items", "item"),
                            "auto_submit": True, "party": "supplier"},
    "SC Payment Entry": {"label": "Phiếu chi", "amount": "amount", "auto_submit": True, "party": "supplier"},
    "SC Council": {"label": "Hội đồng", "auto_submit": True, "party": "council_type"},
    "SC Supplier Quotation": {"label": "Báo giá", "amount": "grand_total", "items": ("items", "item"),
                              "auto_submit": True, "party": "supplier"},  # F17
    "SC Disposal Request": {"label": "Đề nghị hủy", "amount": "total_amount", "items": ("items", "item"),
                            "warehouse": "warehouse", "party": "reason_type",  # F24: duyệt xong còn bước hội đồng hủy
                            # UX-V34-01: sau khi duyệt vẫn nhập được hồ sơ thực hiện hủy (không làm mất lượt duyệt)
                            "post_approval_fields": ("council", "disposal_date", "disposal_location", "waste_manifest_no",
                                                     "council_minutes", "onsite_permit", "disposal_vendor")},
    "SC Consumption Norm": {"label": "Định mức tiêu hao", "auto_submit": True, "party": "service_name"},  # F30
    "SC Supplier Scorecard": {"label": "Phiếu đánh giá NCC", "amount": "total_score", "auto_submit": True,
                              "party": "supplier"},  # F13: Trưởng phòng VT duyệt
    "SC VEN Review": {"label": "Đợt rà soát VEN", "auto_submit": True},  # F10: Hội đồng duyệt
    "SC Supplier Reconciliation": {"label": "Biên bản đối chiếu công nợ", "amount": "closing", "auto_submit": True,
                                   "party": "supplier"},  # F35: KTT ký
    "SC Payment Request": {"label": "Đề nghị thanh toán", "amount": "total", "auto_submit": True, "party": "supplier"},  # F34
    "SC Cabinet Par Level": {"label": "Cơ số tủ trực", "auto_submit": True, "party": "cabinet"},  # F29
    "SC Stock Count Campaign": {"label": "Xử lý chênh lệch kiểm kê", "amount": "total_abs_diff_value", "auto_submit": True,
                                "party": "campaign_type"},  # F26
    "SC Forecast Consolidation": {"label": "Tổng hợp dự trù", "amount": "total_amount", "auto_submit": True,
                                  "party": "period_type"},  # F18
    "SC Contract Amendment": {"label": "Phụ lục hợp đồng", "auto_submit": True, "party": "supplier"},  # F16
    "SC Tender Plan": {"label": "Kế hoạch lựa chọn nhà thầu", "amount": "total_value", "auto_submit": True,
                       "party": "funding_source"},  # F14
    "SC Supplier Onboarding": {"label": "Thẩm định NCC", "auto_submit": True, "party": "supplier"},  # F12
    "SC Transfer Request": {"label": "Yêu cầu chuyển kho", "items": ("items", "item"), "warehouse": "from_warehouse",
                            "auto_submit": True, "party": "to_warehouse"},  # UX-R02: trước đây tự duyệt khi submit
    "SC Batch Status Change": {"label": "Phiếu đổi trạng thái lô", "items": None, "warehouse": "warehouse",
                               "auto_submit": True, "party": "batch"},  # UX-W03 (F23 bảng "Ai duyệt")
    "SC Dispensing Request": {"label": "Yêu cầu cấp phát", "amount": "total_estimated_value", "items": ("items", "item"),
                              "warehouse": "from_warehouse", "auto_submit": True, "party": "department"},  # UX-V20-02
    "Procurement Plan": {"label": "Kế hoạch mua sắm", "amount": "total_estimated_cost", "items": ("items", "item_code"),
                         "warehouse": "warehouse", "auto_submit": True, "party": "period_type"},  # UX-D5-04
    "SC Material Request": {"label": "Yêu cầu vật tư", "amount": "total_estimated_cost", "items": ("items", "item"),
                            "warehouse": "warehouse", "post_submit": True, "party": "department"},
}


def is_registered(doctype) -> bool:
    return doctype in REGISTRY


def cfg(doctype) -> dict:
    return REGISTRY.get(doctype) or {}


def doc_label(doctype) -> str:
    return cfg(doctype).get("label") or _(doctype)


# ---------------------------------------------------------------------------
# Đọc dữ liệu chứng từ
# ---------------------------------------------------------------------------
def doc_amount(doc, rule=None) -> float:
    field = (rule.condition_amount_field if rule and rule.get("condition_amount_field") else None) \
        or cfg(doc.doctype).get("amount")
    return flt(doc.get(field)) if field else 0.0


def routing_amount(doc, rule=None) -> float:
    """UX-V31-Q10 (D9-04): số tiền dùng để chọn bậc duyệt. Chứng từ có approval_routing_amount() (phiếu chi: tổng đã chi +
    đang chờ duyệt của cùng hóa đơn) thì dùng số đó; không ảnh hưởng dấu vân tay duyệt lại (_fingerprint)."""
    if not (rule and rule.get("condition_amount_field")) and hasattr(doc, "approval_routing_amount"):
        try:
            return flt(doc.approval_routing_amount())
        except Exception:
            frappe.log_error(title="SupplyCore: approval_routing_amount")
    return doc_amount(doc, rule)


def doc_item_groups(doc) -> set:
    spec = cfg(doc.doctype).get("items")
    if not spec:
        return set()
    table, field = spec
    codes = {r.get(field) for r in (doc.get(table) or []) if r.get(field)}
    if not codes:
        return set()
    return set(frappe.get_all("SC Item", filters={"name": ["in", list(codes)]}, pluck="item_group")) - {None, ""}


def doc_warehouses(doc) -> set:
    f = cfg(doc.doctype).get("warehouse")
    return {doc.get(f)} if f and doc.get(f) else set()


def _steps(doc) -> list:
    raw = doc.get("approval_steps")
    if not raw:
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return []
    # UX-R9-G3 (approval.info "'str' object has no attribute 'get'"): trường bị ghi sai dữ liệu (vd danh sách đường dẫn tệp
    # qua API) → bỏ phần tử không phải bậc duyệt thay vì lỗi 500 khi mở chứng từ
    if not isinstance(raw, list):
        return []
    return [s for s in raw if isinstance(s, dict)]


def current_step(doc):
    for s in _steps(doc):
        if cint(s.get("step_no")) == cint(doc.get("current_step")):
            return frappe._dict(s)
    return None


def _cycle_logs(doc) -> list:
    """Dòng log từ lần Trình duyệt / Trả lại gần nhất (một vòng duyệt)."""
    logs = list(doc.get("approval_log") or [])
    start = 0
    for i, r in enumerate(logs):
        if r.action in (LOG_SUBMIT, LOG_RESET):
            start = i
    return logs[start:]


def _fingerprint(doc) -> str:
    """Số tiền + dòng hàng — đổi thì phải duyệt lại (E4)."""
    parts = [str(flt(doc_amount(doc), 2))]
    spec = cfg(doc.doctype).get("items")
    if spec:
        table, field = spec
        for r in doc.get(table) or []:
            parts.append(f"{r.get(field)}|{flt(r.get('qty'), 3)}|{flt(r.get('rate') or r.get('unit_price'), 2)}")
    return "#".join(parts)


# ---------------------------------------------------------------------------
# Chọn quy tắc + bậc
# ---------------------------------------------------------------------------
def _rule_matches(rule, doc) -> bool:
    groups = {r.item_group for r in rule.condition_item_groups or []}
    if groups and not (groups & doc_item_groups(doc)):
        return False
    whs = {r.warehouse for r in rule.condition_warehouses or []}
    if whs and not (whs & doc_warehouses(doc)):
        return False
    expr = (rule.condition_python or "").strip()
    if expr:
        try:
            if not frappe.safe_eval(expr, None, {"doc": doc, "flt": flt, "cint": cint}):
                return False
        except Exception as e:
            frappe.log_error(f"{rule.name}: {e}", "F03 condition_python")
            frappe.throw(_("Quy tắc duyệt {0} có điều kiện lỗi: {1}").format(rule.name, e))
    return True


def find_rule(doc):
    names = frappe.get_all("SC Approval Rule", filters={"document_type": doc.doctype, "enabled": 1},
                           order_by="priority asc, name asc", pluck="name")
    for n in names:
        rule = frappe.get_cached_doc("SC Approval Rule", n)
        if _rule_matches(rule, doc):
            return rule
    return None


def _forced(step, doc) -> bool:
    """F17: bậc có force_condition đúng thì áp dụng bất kể khoảng tiền (vd PO dùng tùy chọn / khẩn cấp → GĐ)."""
    expr = (step.get("force_condition") or "").strip()
    if not expr or doc is None:
        return False
    try:
        return bool(frappe.safe_eval(expr, None, {"doc": doc, "flt": flt, "cint": cint}))
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"Approval force_condition {step.parent}")
        return False


def applicable_steps(rule, amount, doc=None) -> list:
    out = []
    for s in sorted(rule.steps or [], key=lambda x: cint(x.step_no)):
        lo, hi = flt(s.amount_from), flt(s.amount_to)
        in_range = not (amount < lo or (hi and amount >= hi))
        if not in_range and not _forced(s, doc):
            continue
        out.append({"step_no": cint(s.step_no), "role": s.role, "amount_from": lo, "amount_to": hi,
                    # UX-V38-07: bậc bật vì điều kiện bắt buộc (vd đơn khẩn cấp), không vì số tiền
                    "forced": 0 if in_range else 1,
                    "use_item_group_scope": cint(s.use_item_group_scope),
                    "require_comment_on_reject": cint(s.require_comment_on_reject),
                    "sla_hours": cint(s.sla_hours) or 24})
    return out


def _plan(doc, rule=None):
    """(rule, steps) cho chứng từ. Giữ rule đã lưu (BR04) nếu có."""
    if rule is None and doc.get("approval_rule") and frappe.db.exists("SC Approval Rule", doc.approval_rule):
        rule = frappe.get_cached_doc("SC Approval Rule", doc.approval_rule)
    if rule is None:
        rule = find_rule(doc)
    # UX-V27-06: chứng từ tự khai báo không cần duyệt (vd phiếu chi theo đề nghị đã duyệt)
    ex = getattr(doc, "approval_exempt", None)
    if callable(ex) and ex():
        return None, []  # UX-V102-04: miễn duyệt → không gắn quy tắc
    if not rule:
        return None, []
    return rule, applicable_steps(rule, routing_amount(doc, rule), doc)


# ---------------------------------------------------------------------------
# Ai được duyệt
# ---------------------------------------------------------------------------
def active_delegations(delegate, on=None):
    on = getdate(on or today())
    return frappe.get_all("SC Approval Delegation",
                          filters={"delegate": delegate, "enabled": 1, "from_date": ["<=", on], "to_date": [">=", on]},
                          fields=["name", "delegator", "role"])


def _acting_for(user, role):
    """(được_duyệt, thay_mặt) — user có vai trò, hoặc được ủy quyền bởi người có vai trò."""
    if role in frappe.get_roles(user):
        return True, None
    for d in active_delegations(user):
        if d.role and d.role != role:
            continue
        if role in frappe.get_roles(d.delegator):
            return True, d.delegator
    return False, None


def check_can_approve(doc, user=None):
    """Trả (ok, on_behalf_of, lý_do)."""
    from supplycore.utils.scope import allowed_item_groups, self_approval_allowed

    user = user or frappe.session.user
    if doc.get("approval_status") != PENDING:
        return False, None, _("Chứng từ không ở trạng thái Chờ duyệt")
    step = current_step(doc)
    if not step:
        return False, None, _("Không xác định được bậc duyệt hiện tại")
    # Administrator duyệt được mọi bậc (xử lý sự cố), nhưng KHÔNG được miễn BR01/BR02 (UX-B01)
    if user == "Administrator":
        ok, behalf = True, None
    else:
        ok, behalf = _acting_for(user, step.role)
    if not ok and FALLBACK_ROLE in frappe.get_roles(user) and not _other_approvers(doc, step):
        ok = True  # UX-V35-07: không còn ai khác giữ vai trò của bậc → Trưởng phòng VT duyệt thay
    if not ok:
        return False, None, _("Bậc {0} cần vai trò {1}").format(step.step_no, role_label(step.role))
    # F02-BR01 / F03-BR02: không tự duyệt chứng từ mình lập
    if user == doc.owner and not self_approval_allowed(doc.doctype):
        return False, None, _("Người lập không được tự duyệt chứng từ của mình")
    # UX-V28-01: người bấm Trình duyệt (khác người lập) cũng không tự duyệt vòng đó
    cycle = _cycle_logs(doc)
    submitter = next((r.user for r in cycle if r.action == LOG_SUBMIT), None)
    if submitter and submitter == user and user != doc.owner and not self_approval_allowed(doc.doctype) \
            and getattr(frappe.local, "request", None):
        return False, None, _("Anh/chị đã trình duyệt chứng từ này — bậc duyệt cần người khác")
    # F03-BR02: không duyệt hai bậc liên tiếp
    approvals = [r for r in cycle if r.action == LOG_APPROVE]
    if approvals and approvals[-1].user == user:
        return False, None, _("Anh/chị vừa duyệt bậc trước — bậc này cần người khác")
    if user == "Administrator":
        return True, None, None
    # Phạm vi dữ liệu (F02)
    if not frappe.has_permission(doc.doctype, "read", doc=doc, user=user):
        return False, None, _("Chứng từ nằm ngoài phạm vi kho/khoa của anh/chị")
    if step.use_item_group_scope:
        allowed = allowed_item_groups(behalf or user)
        if allowed is not None:
            missing = doc_item_groups(doc) - set(allowed)
            if missing:
                return False, None, _("Ngoài nhóm hàng được duyệt: {0}").format(", ".join(sorted(missing)))
    return True, behalf, None


FALLBACK_ROLE = "SupplyCore Manager"


def _other_approvers(doc, step) -> list:
    """UX-V35-07: người giữ vai trò của bậc, trừ người lập và người bấm Trình duyệt của vòng này."""
    submitter = next((r.user for r in _cycle_logs(doc) if r.action == LOG_SUBMIT), None)
    return [u for u in _role_users(doc, step) if u not in (doc.owner, submitter)]


def _role_users(doc, step) -> list:
    users = set(frappe.get_all("Has Role", filters={"role": step["role"], "parenttype": "User"}, pluck="parent"))
    delegs = frappe.get_all("SC Approval Delegation",
                            filters={"enabled": 1, "from_date": ["<=", today()], "to_date": [">=", today()],
                                     "delegator": ["in", list(users) or [""]]},
                            fields=["delegate", "role"])
    users |= {d.delegate for d in delegs if not d.role or d.role == step["role"]}
    enabled = set(frappe.get_all("User", filters={"name": ["in", list(users) or [""]], "enabled": 1,
                                                  "user_type": "System User"}, pluck="name"))
    return sorted(enabled - {"Administrator", "Guest"})


def eligible_users(doc, step) -> list:
    """Người nhận thông báo/cảnh báo của một bậc."""
    users = set(frappe.get_all("Has Role", filters={"role": step["role"], "parenttype": "User"}, pluck="parent"))
    delegs = frappe.get_all("SC Approval Delegation",
                            filters={"enabled": 1, "from_date": ["<=", today()], "to_date": [">=", today()],
                                     "delegator": ["in", list(users) or [""]]},
                            fields=["delegate", "role"])
    users |= {d.delegate for d in delegs if not d.role or d.role == step["role"]}
    enabled = set(frappe.get_all("User", filters={"name": ["in", list(users) or [""]], "enabled": 1,
                                                  "user_type": "System User"}, pluck="name"))
    enabled -= {"Administrator", "Guest"}
    out = []
    for u in sorted(enabled):
        if u == doc.owner and not _self_ok(doc):
            continue
        try:
            if frappe.has_permission(doc.doctype, "read", doc=doc, user=u):
                out.append(u)
        except Exception:
            continue
    return out


def _self_ok(doc):
    from supplycore.utils.scope import self_approval_allowed

    return self_approval_allowed(doc.doctype)


# ---------------------------------------------------------------------------
# Ghi trạng thái
# ---------------------------------------------------------------------------
def _log(doc, action, comment=None, step=None, user=None, on_behalf_of=None, persist=True):
    step = step or current_step(doc) or {}
    comment = (comment or "").strip()
    from supplycore.api.test_mode import impersonator
    by = impersonator()
    if by and not user:  # môi trường thử: Administrator thao tác thay — ghi rõ trong lịch sử duyệt
        note = _("{0} thao tác thay cho {1}").format(by, _full_name(frappe.session.user))
        comment = f"{comment} ({note})" if comment else note
    row = doc.append("approval_log", {
        "step_no": cint(step.get("step_no")) or None, "role": step.get("role"), "action": action,
        "user": user or frappe.session.user, "on_behalf_of": on_behalf_of, "at": now(),
        "comment": comment or None,
    })
    if persist:
        row.db_insert()
    return row


def _set(doc, values, persist=True):
    if "approval_steps" in values and not isinstance(values["approval_steps"], str):
        values["approval_steps"] = json.dumps(values["approval_steps"], ensure_ascii=False)
    if persist:
        doc.db_set(values, notify=True)
        _call_hook(doc, "after_approval_set")  # chứng từ có trạng thái nghiệp vụ riêng theo bậc duyệt (F24)
    else:
        doc.update(values)


def _sync_legacy(doc, persist=True, approved_role=None, comment=None, reject_reason=None):
    """Đồng bộ trường cũ (approval_stage, manager_approved_by…) cho code/báo cáo đang dùng."""
    leg = cfg(doc.doctype).get("legacy")
    if not leg:
        return
    meta = frappe.get_meta(doc.doctype)
    st = doc.get("approval_status")
    if st == PENDING:
        step = current_step(doc) or {}
        stage = "Executive Review" if step.get("role") == EXECUTIVE else "Manager Review"
    else:
        stage = {DRAFT: "Draft", APPROVED: "Approved", REJECTED: "Rejected"}.get(st, "Draft")
    vals = {leg["stage_field"]: stage}
    if approved_role in leg["roles"]:
        by, at, cm = leg["roles"][approved_role]
        vals[by], vals[at] = frappe.session.user, now()
        if comment and meta.has_field(cm):
            vals[cm] = comment
    if reject_reason is not None and meta.has_field("rejection_reason"):
        vals["rejection_reason"] = reject_reason
    if st == PENDING and meta.has_field("rejection_reason"):
        vals.setdefault("rejection_reason", None)
    vals = {k: v for k, v in vals.items() if meta.has_field(k)}
    _set(doc, vals, persist)


def _no_rule_note(doc):
    fn = getattr(doc, "approval_exempt_note", None)
    ex = getattr(doc, "approval_exempt", None)
    if callable(fn) and callable(ex) and ex():
        return fn()
    return _("Không có quy tắc duyệt áp dụng — tự duyệt")


def _call_hook(doc, method, *args):
    fn = getattr(doc, method, None)
    if callable(fn):
        fn(*args)


# ---------------------------------------------------------------------------
# Thao tác
# ---------------------------------------------------------------------------
def start(doc, persist=True):
    """Trình duyệt. Trả trạng thái mới."""
    c = cfg(doc.doctype)
    if not c:
        frappe.throw(_("{0} không dùng quy trình duyệt").format(doc.doctype))
    if doc.get("approval_status") not in (None, "", DRAFT, REJECTED):
        frappe.throw(_("Chứng từ đang ở trạng thái {0}, không trình lại được").format(doc.approval_status))
    if not c.get("post_submit") and doc.docstatus != 0:
        frappe.throw(_("Chỉ trình duyệt chứng từ nháp"))
    _guard_owner_only(doc, _("trình duyệt"))  # UX-V28-01
    _call_hook(doc, "before_approval_start")  # điều kiện nghiệp vụ riêng trước khi trình (F26)
    rule, steps = _plan(doc, rule=find_rule(doc))
    if not steps:
        # E1: không quy tắc nào khớp → duyệt ngay
        _set(doc, {"approval_status": APPROVED, "current_step": 0, "approval_rule": rule.name if rule else None,
                   "approval_steps": [], "step_started_at": None}, persist)
        _log(doc, LOG_SUBMIT, _no_rule_note(doc), step={}, persist=persist)
        _sync_legacy(doc, persist)
        if persist and not _finish(doc):
            return DRAFT
        return APPROVED
    _set(doc, {"approval_status": PENDING, "current_step": steps[0]["step_no"], "approval_rule": rule.name,
               "approval_steps": steps, "step_started_at": now()}, persist)
    _log(doc, LOG_SUBMIT, step=steps[0], persist=persist)
    _sync_legacy(doc, persist)
    if persist:
        notify_step(doc)
    return PENDING


BUSY_MSG = "Chứng từ đang được người khác thao tác — tải lại trang rồi thử lại."


def lock_for_approval(doc, expected_step=None):
    """UX-D6-11: khóa bản ghi trước khi duyệt / từ chối; nếu trong lúc chờ khóa người khác đã duyệt hoặc chuyển bậc
    thì báo rõ thay vì ghi thêm một dòng "Duyệt"."""
    if not doc.name or not is_registered(doc.doctype):
        return
    row = frappe.db.sql(f"SELECT approval_status, current_step, docstatus FROM `tab{doc.doctype}` WHERE name = %s FOR UPDATE",
                        doc.name, as_dict=True)
    if not row:
        return
    r = row[0]
    moved = r.approval_status != doc.get("approval_status") or cint(r.current_step) != cint(doc.get("current_step")) \
        or cint(r.docstatus) != cint(doc.docstatus)
    if expected_step not in (None, "") and cint(expected_step) != cint(r.current_step) and r.approval_status == PENDING:
        moved = True
    if moved:
        if r.approval_status == APPROVED or cint(r.docstatus) == 1:
            msg = _("Chứng từ đã được người khác duyệt xong — tải lại trang để xem.")
        elif r.approval_status == REJECTED:
            msg = _("Chứng từ đã bị từ chối — tải lại trang để xem.")
        elif r.approval_status == PENDING:
            msg = _("Chứng từ đã chuyển sang bậc {0} — tải lại trang để xem.").format(cint(r.current_step))
        else:
            msg = _("Chứng từ đã đổi trạng thái ({0}) — tải lại trang để xem.").format(r.approval_status or DRAFT)
        frappe.throw(msg, title=_("Đã có người thao tác trước"))


def approve(doc, comment=None, expected_step=None):
    lock_for_approval(doc, expected_step)  # UX-D6-11
    ok, behalf, reason = check_can_approve(doc)
    if not ok:
        frappe.throw(reason, frappe.PermissionError, title=_("Không duyệt được"))
    step = current_step(doc)
    _call_hook(doc, "before_approval_step", step)  # UX-R2-G1-08: điều kiện nghiệp vụ kiểm lại ở mỗi lượt duyệt (tùy chọn)
    if behalf:
        comment = _("Thay {0} (ủy quyền)").format(_full_name(behalf)) + (f" — {comment}" if comment else "")
    _log(doc, LOG_APPROVE, comment, step=step, on_behalf_of=behalf)
    _resolve_overdue(doc)
    steps = _steps(doc)
    nxt = next((s for s in steps if cint(s["step_no"]) > cint(step.step_no)), None)
    if nxt:
        _set(doc, {"current_step": nxt["step_no"], "step_started_at": now()})
        _sync_legacy(doc, approved_role=step.role, comment=comment)
        notify_step(doc)
        return PENDING
    _set(doc, {"approval_status": APPROVED, "step_started_at": None})
    _sync_legacy(doc, approved_role=step.role, comment=comment)
    return APPROVED if _finish(doc) else PENDING


def reject(doc, comment=None, expected_step=None):
    lock_for_approval(doc, expected_step)  # UX-D6-11
    ok, behalf, reason = check_can_approve(doc)
    if not ok:
        frappe.throw(reason, frappe.PermissionError, title=_("Không từ chối được"))
    step = current_step(doc)
    if step.require_comment_on_reject and not (comment or "").strip():
        frappe.throw(_("Bắt buộc nhập lý do từ chối"), title=_("Thiếu lý do"))
    _log(doc, LOG_REJECT, comment, step=step, on_behalf_of=behalf)
    _resolve_overdue(doc)
    _set(doc, {"approval_status": REJECTED, "step_started_at": None})
    _sync_legacy(doc, reject_reason=(comment or "").strip() or None)
    _call_hook(doc, "on_approval_rejected", comment)
    _notify_owner(doc, REJECTED, comment)
    return REJECTED


AUTOSUBMIT_FAIL = "Đã duyệt nhưng chưa ghi sổ được: "


def approval_warnings(doc):
    """UX-V10-01: cảnh báo nghiệp vụ cho người lập / người duyệt thấy TRƯỚC khi duyệt (controller.approval_warnings)."""
    # UX-R4-G1-03: chứng từ duyệt sau khi ghi sổ (vd Yêu cầu vật tư: docstatus 1, Chờ duyệt) vẫn cần cảnh báo cho người duyệt
    if doc.docstatus != 0 and not (doc.docstatus == 1 and doc.get("approval_status") == PENDING):
        return []
    out = []
    # UX-V27-04: đã duyệt mà chưa ghi sổ được — hiện lý do lần thử gần nhất
    if doc.get("approval_status") == PENDING and doc.name:  # UX-D15-03: lần ghi sổ gần nhất không được
        c = frappe.get_all("Comment", filters={"reference_doctype": doc.doctype, "reference_name": doc.name,
                                               "comment_type": "Comment", "content": ["like", POST_FAIL + "%"]},
                           fields=["content", "creation"], order_by="creation desc", limit=1)
        # UX-R6-R6-G3-05: chỉ lấy lần ghi sổ hỏng của vòng duyệt hiện tại (sau lần Trình duyệt / Trả lại gần nhất)
        _cyc = [frappe.utils.get_datetime(r.at) for r in (doc.get("approval_log") or [])
                if r.action in (LOG_SUBMIT, LOG_RESET) and r.get("at")]
        _cyc_start = max(_cyc) if _cyc else None
        if c and doc.get("step_started_at") and frappe.utils.get_datetime(c[0].creation) >= \
                frappe.utils.add_to_date(frappe.utils.get_datetime(doc.step_started_at), seconds=-5) \
                and (not _cyc_start or frappe.utils.get_datetime(c[0].creation) >= _cyc_start):
            out.append(frappe.utils.strip_html(c[0].content))
    if doc.get("approval_status") == APPROVED and doc.name:
        c = frappe.get_all("Comment", filters={"reference_doctype": doc.doctype, "reference_name": doc.name,
                                               "comment_type": "Comment", "content": ["like", AUTOSUBMIT_FAIL + "%"]},
                           fields=["content"], order_by="creation desc", limit=1)
        if c:
            out.append(frappe.utils.strip_html(c[0].content) + (_(" — sửa rồi bấm Phát hành đơn.") if doc.doctype == "SC Purchase Order" else _(" — sửa rồi bấm Ghi sổ.")))
    # UX-V35-07: bậc hiện tại không còn ai khác giữ vai trò → nói rõ ai duyệt thay
    if doc.get("approval_status") == PENDING:
        st = current_step(doc)
        if st and not _other_approvers(doc, st):
            out.append(_("Không có người nào khác giữ vai trò {0} — {1} duyệt thay bậc {2}.").format(
                role_label(st.role), role_label(FALLBACK_ROLE), st.step_no))
    fn = getattr(doc, "approval_warnings", None)
    if callable(fn):
        try:
            out += [w for w in (fn() or []) if w]
        except Exception:
            frappe.log_error(frappe.get_traceback(), "approval_warnings")
    return out


def _approved_by(doc, user):
    return any(r.user == user and r.action == LOG_APPROVE for r in doc.get("approval_log") or [])


def return_to_owner(doc, comment):
    """UX-V10-01: chứng từ Đã duyệt nhưng chưa ghi sổ được (vd NCC thiếu giấy tờ) → trả về người lập (Từ chối kèm lý do),
    người lập sửa rồi trình lại, hoặc xóa nháp."""
    s = summary(doc)
    if not s["can_return"]:
        frappe.throw(_("Chỉ người lập hoặc người đã duyệt được trả về chứng từ đã duyệt chưa ghi sổ"), frappe.PermissionError)
    if not (comment or "").strip():
        frappe.throw(_("Nhập lý do trả về"), title=_("Thiếu lý do"))
    _log(doc, LOG_RESET, _("Trả về sau duyệt: {0}").format(comment.strip()), step=current_step(doc) or {})
    _set(doc, {"approval_status": REJECTED, "step_started_at": None})
    _sync_legacy(doc, reject_reason=comment.strip())
    _close_backdate_request(doc)  # UX-R9-G3-03
    _call_hook(doc, "on_approval_rejected", comment)
    if frappe.session.user != doc.owner:
        _notify_owner(doc, REJECTED, comment)
    return REJECTED


POST_FAIL = "Ghi sổ không được: "


def _finish(doc):
    """Đã duyệt: hook controller + tự submit nếu cấu hình. Trả False khi ghi sổ không được.

    UX-D15-03 / D9-06 (quyết định của Dev): bậc cuối duyệt xong mà ghi sổ lỗi thì KHÔNG để "Đã duyệt" với chứng từ nháp —
    lượt duyệt bậc cuối không có hiệu lực (xóa dòng log đó), chứng từ quay về Chờ duyệt ở bậc cuối (không có bậc nào thì
    về Nháp), lý do lưu thành bình luận "Ghi sổ không được: …" và báo đỏ cho người duyệt. Sửa lỗi rồi duyệt lại."""
    c = cfg(doc.doctype)
    _call_hook(doc, "on_approval_complete")
    if not (c.get("auto_submit") and not c.get("post_submit") and doc.docstatus == 0):
        _notify_owner(doc, APPROVED)
        return True
    fresh = frappe.get_doc(doc.doctype, doc.name)
    fresh.flags.ignore_permissions = True
    if frappe.local.flags.get("sc_backdate_reason"):  # UX-R6-R6-G3-01: KTT duyệt bậc cuối kèm lý do ghi lùi ngày
        fresh.flags.sc_backdate_reason = frappe.local.flags.sc_backdate_reason
    frappe.db.savepoint("f03_autosubmit")
    try:
        fresh.submit()
        doc.docstatus = 1
    except Exception as e:
        # HDND-B-04: duyệt đồng thời — deadlock / hết chờ khóa làm MariaDB hoàn tác CẢ giao dịch (mất savepoint) →
        # không rollback về savepoint (lỗi thô "SAVEPOINT f03_autosubmit does not exist", 500); hoàn tác hết và báo tiếng Việt
        busy = (frappe.QueryDeadlockError, frappe.QueryTimeoutError, frappe.TimestampMismatchError)
        if isinstance(e, busy):
            _concurrent_abort()
        try:
            frappe.db.rollback(save_point="f03_autosubmit")
        except Exception:
            _concurrent_abort()
        frappe.clear_last_message()
        from supplycore.utils.period_lock import BackdateLimitError
        if isinstance(e, BackdateLimitError):
            # UX-R6-R6-G3-01 (Q12): các bậc duyệt vẫn có hiệu lực; chỉ việc ghi sổ lùi ngày cần Kế toán trưởng + lý do →
            # giữ "Đã duyệt", giao việc cho KTT thay vì quay về Chờ duyệt / Nháp (kẹt)
            from supplycore.utils.backdate_post import assign_ktt
            assign_ktt(doc)
            try:
                doc.add_comment("Comment", _("Đã duyệt — ngày chứng từ lùi quá giới hạn, đã chuyển Kế toán trưởng ghi sổ (nhập lý do ghi lùi ngày)."))
            except Exception:
                pass
            frappe.msgprint(_("Đã duyệt. Ngày chứng từ lùi quá giới hạn ghi sổ — đã chuyển Kế toán trưởng ghi sổ kèm lý do "
                              "(màn Chờ tôi duyệt → \"Chờ Kế toán trưởng ghi sổ lùi ngày\")."),
                            title=_("Chờ Kế toán trưởng ghi sổ"), indicator="orange")
            frappe.local.flags.sc_backdate_handoff = True
            _notify_owner(doc, APPROVED)
            return True
        msg = frappe.utils.strip_html(str(e))[:300].rstrip(". ")
        _revert_failed_post(doc, msg)
        return False
    _notify_owner(doc, APPROVED)
    return True


CONCURRENT_MSG = "Chứng từ vừa được người khác duyệt / thay đổi cùng lúc — tải lại trang rồi xem lại (duyệt lại nếu cần)."


def _concurrent_abort():
    """HDND-B-04: giao dịch đã bị CSDL hoàn tác (khóa chéo / đồng thời) — hoàn tác toàn bộ và báo tiếng Việt, không 500."""
    try:
        frappe.db.rollback()
    except Exception:
        pass
    frappe.clear_last_message()
    frappe.throw(_(CONCURRENT_MSG), title=_("Đang có người thao tác"))


def _vi_post_error(msg):
    """UX-RT-G2-04a: câu lỗi lõi Frappe (tiếng Anh) khi ghi sổ hỏng sau duyệt → tiếng Việt dễ hiểu cho bình luận / thông báo."""
    import re
    m = (msg or "").strip()
    rules = [
        (r'^(?:Row|Dòng)\s*#?(\d+):\s*(.+?) cannot be "(.+?)"\.?\s*It should be one of.*$',
         lambda g: _("Dòng {0}: {1} không nhận giá trị \"{2}\" — chọn lại trong danh sách").format(*g)),
        (r'^(?:\w[\w ]* )?Row #?(\d+):\s*Value cannot be negative for (.+)$', lambda g: _("Dòng {0}: {1} không được âm").format(*g)),
        (r'^\[(.+?), (.+?)\]:\s*(.+)$', lambda g: _("Thiếu trường bắt buộc: {0}").format(g[2])),
        (r'^(?:Error: )?Value missing for (.+?):\s*(.+)$', lambda g: _("Thiếu trường bắt buộc: {0}").format(g[1])),
        (r'^Could not find (.+?):\s*(.+)$', lambda g: _("Không tìm thấy {0}: {1} (đã bị xóa hoặc sai mã)").format(*g)),
        (r'^Cannot (?:delete or cancel|link cancelled document).*?(?:linked with|:)\s*(.+)$',
         lambda g: _("Chứng từ đang liên kết với {0} — xử lý chứng từ liên kết trước").format(g[0])),
        (r'^Not allowed via controller permission check.*$', lambda g: _("Không đủ quyền / ngoài phạm vi kho để ghi sổ chứng từ này")),
        (r'^(?:Insufficient Permission|No permission) for (.+)$', lambda g: _("Không đủ quyền với {0}").format(g[0])),
        (r'^Document has been modified after you have opened it.*$',
         lambda g: _("Chứng từ vừa được người khác thay đổi — tải lại rồi duyệt lại")),
    ]
    for pat, fn in rules:
        r = re.match(pat, m, re.S | re.I)
        if r:
            try:
                return fn(r.groups())
            except Exception:
                break
    return m


def _revert_failed_post(doc, msg):
    msg = _vi_post_error(msg)  # UX-RT-G2-04a
    steps = _steps(doc)
    who = _full_name(frappe.session.user)
    if steps and cint(doc.get("current_step")):
        last = next((r for r in reversed(doc.get("approval_log") or []) if r.action == LOG_APPROVE), None)
        if last and cint(last.step_no) == cint(doc.current_step) and last.name:
            frappe.db.delete("SC Approval Log", last.name)
            doc.approval_log.remove(last)
        _set(doc, {"approval_status": PENDING, "step_started_at": now()})
        back = _("Chứng từ quay về Chờ duyệt bậc {0}").format(cint(doc.current_step))
    else:
        _set(doc, {"approval_status": DRAFT, "current_step": 0, "step_started_at": None})
        back = _("Chứng từ quay về Nháp")
    _sync_legacy(doc)
    try:
        doc.add_comment("Comment", POST_FAIL + msg + " — " + _("{0} duyệt nhưng chưa ghi sổ được; {1}.").format(who, back.lower()))
    except Exception:
        pass
    frappe.local.flags.sc_post_error = msg
    # UX-R4-G4-07: một câu duy nhất (giao diện dùng lại post_error_text); kỳ đã khóa → gợi ý KTT mở lại kỳ
    # UX-R5-G4-05: câu khóa kỳ đã có lời khuyên "đề nghị kế toán trưởng mở lại kỳ" → chỉ còn "rồi duyệt lại"
    if "đã khóa" in msg and "Kỳ" in msg:
        hint = _("duyệt lại sau khi kỳ được mở lại hoặc đổi ngày chứng từ") if "mở lại kỳ" in msg else \
            _("đề nghị Kế toán trưởng mở lại kỳ (hoặc đổi ngày chứng từ sang kỳ đang mở) rồi duyệt lại")
    else:
        hint = _("sửa lỗi rồi duyệt lại")
    if msg.rstrip().endswith("."):
        text = _("Chưa ghi sổ được: {0} {1} — {2}.").format(msg.rstrip(), back, hint)
    else:
        text = _("Chưa ghi sổ được: {0}. {1} — {2}.").format(msg, back, hint)
    frappe.local.flags.sc_post_error_text = text
    frappe.msgprint(text, title=_("Ghi sổ không được"), indicator="red")


# ---------------------------------------------------------------------------
# Hook dùng chung (doc_events)
# ---------------------------------------------------------------------------
def _direct_api_save():
    """UX-M1-2 / D4-07: lưu thẳng qua REST (/api/resource, frappe.client.*) cũng bị khóa như form."""
    req = getattr(frappe.local, "request", None)
    if not req:
        return False
    path = getattr(req, "path", "") or ""
    cmd = (frappe.local.form_dict or {}).get("cmd") or ""
    # UX-RT-G1-01: mọi đường lưu chung của Frappe (/api/resource, /api/v2/document, frappe.client.*, savedocs,
    # run_doc_method) — chỉ hàm nghiệp vụ của SupplyCore tự đặt cờ sc_allow_pending_edit khi cần sửa chứng từ chờ duyệt
    generic = ("frappe.client.", "frappe.desk.form.save.", "run_doc_method")
    return (path.startswith("/api/resource") or path.startswith("/api/v2/document") or path.startswith("/api/v2/doc")
            or any(cmd.startswith(g) or g in path for g in generic) or path.startswith("/api/method/frappe.client."))


_ENGINE_FIELDS = ("approval_status", "current_step", "approval_rule", "approval_steps", "step_started_at")


def _keep_engine_fields(doc):
    """UX-R9-G3: các trường của bộ máy duyệt chỉ do bộ máy ghi — lưu thẳng qua API chung (frappe.client / REST) không đổi
    được (trước đây ghi được approval_steps thành danh sách đường dẫn tệp → approval.info lỗi 500)."""
    if doc.is_new() or not _direct_api_save():
        return
    before = doc.get_doc_before_save()
    if not before:
        return
    for f in _ENGINE_FIELDS:
        if doc.meta.has_field(f) and doc.get(f) != before.get(f):
            doc.set(f, before.get(f))


def on_validate(doc, method=None):
    """Chứng từ mới/được nhân bản: về Nháp. E4: sửa số tiền/dòng hàng sau khi có bậc duyệt → về bậc 1."""
    if not is_registered(doc.doctype) or doc.flags.in_approval:
        return
    _keep_engine_fields(doc)
    if doc.is_new():
        if doc.docstatus == 0 and doc.get("approval_status") not in (None, "", DRAFT):
            doc.approval_status = DRAFT
            doc.current_step = 0
            doc.approval_rule = doc.approval_steps = doc.step_started_at = None
            doc.set("approval_log", [])
        doc.approval_status = doc.approval_status or DRAFT
        return
    if doc.docstatus == 0 and doc.get("approval_status") == REJECTED:
        before = doc.get_doc_before_save()
        if before and _content_changed(before, doc):
            _guard_owner_only(doc, _("sửa"))  # UX-V28-01: bị từ chối — chỉ người lập sửa
        return
    if doc.docstatus != 0 or doc.get("approval_status") not in (PENDING, APPROVED):
        return
    if doc.get("approval_status") == APPROVED and _only_post_approval_fields(doc):
        return  # UX-V34-01
    _guard_reviewer_edit(doc)
    before = doc.get_doc_before_save()
    # UX-V15-02: đã trình duyệt thì khóa nội dung khi sửa qua form — kể cả người lập. Muốn sửa: "Rút lại để sửa"
    # (về Nháp, trình lại từ bậc 1). Bậc đã duyệt không còn giá trị cho nội dung mới.
    if (doc.flags.get("sc_ui_edit") or _direct_api_save()) and not doc.flags.get("sc_allow_pending_edit") and before and _content_changed(before, doc):
        state = _("đã được duyệt") if doc.approval_status == APPROVED else _("đang chờ duyệt")  # UX-V35-10
        frappe.throw(_("{0} {1} {2} — nội dung đã khóa. Bấm \"Rút lại để sửa\" rồi trình duyệt lại từ bậc 1.")
                     .format(doc_label(doc.doctype), doc.name, state),
                     title=_("Đã trình duyệt"))
    if not before or _fingerprint(before) == _fingerprint(doc):
        return
    rule, steps = _plan(doc)
    had_approval = doc.approval_status == APPROVED or any(r.action == LOG_APPROVE for r in _cycle_logs(doc))
    if not steps:
        doc.update({"approval_status": APPROVED, "current_step": 0, "approval_steps": "[]", "step_started_at": None})
        return
    doc.update({"approval_status": PENDING, "current_step": steps[0]["step_no"],
                "approval_steps": json.dumps(steps, ensure_ascii=False), "step_started_at": now()})
    if had_approval:
        _log(doc, LOG_RESET, _("Chứng từ bị sửa (số tiền / dòng hàng) sau khi đã duyệt — trình lại từ bậc 1"),
             step=steps[0], persist=False)
        doc.flags.f03_renotify = True
    _sync_legacy(doc, persist=False)


_APPROVAL_FIELDS = {"approval_status", "current_step", "approval_rule", "approval_steps", "step_started_at", "approval_log",
                    "approval_stage", "manager_approved_by", "manager_approved_at", "manager_comment", "executive_approved_by",
                    "executive_approved_at", "executive_comment", "rejection_reason", "modified", "modified_by"}


def _only_post_approval_fields(doc) -> bool:
    """UX-V34-01: chứng từ đã duyệt chỉ đổi các trường bước thực hiện (cfg post_approval_fields) → không khóa, không trình lại."""
    allowed = set(cfg(doc.doctype).get("post_approval_fields") or ())
    before = doc.get_doc_before_save()
    if not allowed or not before:
        return False
    from frappe.core.doctype.version.version import get_diff
    diff = get_diff(before, doc, for_child=False) or {}
    if diff.get("added") or diff.get("removed") or diff.get("row_changed"):
        return False
    return all(f in allowed or f in _APPROVAL_FIELDS for f, _o, _n in diff.get("changed") or [])


def _content_changed(before, doc) -> bool:
    from frappe.core.doctype.version.version import get_diff
    diff = get_diff(before, doc, for_child=False) if before else None
    if not diff:
        return False
    if any(f not in _APPROVAL_FIELDS for f, _o, _n in diff.get("changed") or []):
        return True
    ignored = lambda rows: [r for r in rows or [] if r[0] not in _APPROVAL_FIELDS]
    return bool(ignored(diff.get("added")) or ignored(diff.get("removed"))
                or [r for r in diff.get("row_changed") or [] if r[0] not in _APPROVAL_FIELDS])


def withdraw(doc):
    """UX-V15-02: người lập rút chứng từ đang chờ duyệt / đã duyệt chưa ghi sổ về Nháp để sửa; các lượt duyệt cũ hết hiệu lực."""
    user = frappe.session.user
    if cfg(doc.doctype).get("post_submit") and doc.docstatus == 1:
        return _withdraw_submitted(doc, user)
    if doc.docstatus != 0 or (doc.get("approval_status") or DRAFT) not in (PENDING, APPROVED):
        frappe.throw(_("Chỉ rút lại chứng từ đang chờ duyệt hoặc đã duyệt chưa ghi sổ"))
    if user != doc.owner and "System Manager" not in frappe.get_roles(user):
        frappe.throw(_("Chỉ người lập được rút lại chứng từ"), frappe.PermissionError)
    _log(doc, LOG_RESET, _("Người lập rút lại để sửa — các lượt duyệt trước không còn hiệu lực, trình lại từ bậc 1"),
         step=current_step(doc) or {})
    _set(doc, {"approval_status": DRAFT, "current_step": 0, "step_started_at": None})
    _sync_legacy(doc)
    _close_backdate_request(doc)  # UX-R9-G3-03
    return DRAFT


def _close_backdate_request(doc, name=None):
    """UX-R9-G3-03: chứng từ đang chờ Kế toán trưởng ghi sổ lùi ngày bị rút lại / trả về → đóng việc "[Ghi sổ lùi ngày]"
    của KTT (hết khóa nội dung, rời hàng chờ)."""
    try:
        from supplycore.utils.backdate_post import _close_todos
        _close_todos(doc.doctype, name or doc.name)
    except Exception:
        frappe.log_error(title="SupplyCore: đóng việc ghi sổ lùi ngày")


def _withdraw_submitted(doc, user):
    """UX-V23-04: chứng từ duyệt sau khi gửi (Yêu cầu vật tư) đang chờ duyệt — rút lại = hủy bản đã gửi, lập bản sửa đổi
    nháp (amended_from) để người lập sửa rồi trình lại. Trả tên bản nháp mới."""
    if doc.get("approval_status") not in (PENDING, REJECTED):  # UX-V24-01: bị từ chối thì sửa để trình lại
        frappe.throw(_("Chỉ rút lại chứng từ đang chờ duyệt hoặc bị từ chối"))
    if user != doc.owner and "System Manager" not in frappe.get_roles(user):
        frappe.throw(_("Chỉ người lập được rút lại chứng từ"), frappe.PermissionError)
    if doc.approval_status == PENDING:
        _log(doc, LOG_RESET, _("Người lập rút lại để sửa — lập bản sửa đổi, trình lại từ bậc 1"), step=current_step(doc) or {})
    doc.reload()
    doc.flags.in_approval = True
    # UX-R9-G1-01: người lập (thủ kho / NV mua / khoa) không có quyền Cancel loại chứng từ này — đã tự kiểm người lập +
    # trạng thái ở trên, nên hủy bản đã gửi và lập bản sửa đổi bằng cơ chế nội bộ (bỏ qua DocPerm cancel / create)
    doc.flags.ignore_permissions = True
    relink = _RELINK_ON_AMEND.get(doc.doctype) or ()
    # chứng từ nguồn đã ghi sổ trỏ tới bản này (vd Kế hoạch mua sắm → Yêu cầu vật tư) không chặn hủy; trỏ sang bản sửa đổi
    doc.ignore_linked_doctypes = list(doc.get("ignore_linked_doctypes") or []) + [dt for dt, _f in relink]
    doc.cancel()
    _close_backdate_request(doc)  # UX-R9-G3-03
    new = frappe.copy_doc(doc)
    new.amended_from = doc.name
    new.docstatus = 0
    new.flags.in_approval = False
    new.flags.ignore_permissions = True
    new.insert()
    for dt, f in relink:
        for n in frappe.get_all(dt, filters={f: doc.name, "docstatus": 1}, pluck="name"):
            frappe.db.set_value(dt, n, f, new.name, update_modified=False)
    return new.name


# UX-R9-G1-01: rút lại / sửa để trình lại chứng từ duyệt sau khi gửi — chứng từ nguồn trỏ sang bản sửa đổi
_RELINK_ON_AMEND = {"SC Material Request": (("Procurement Plan", "material_request"),)}


def _owner_cannot_write(doc) -> bool:
    """UX-V36-05: chứng từ hệ thống tự sinh dưới tên người không có quyền sửa loại này (vd giấy báo nợ sinh khi thủ kho
    ghi sổ phiếu trả NCC) — người có quyền sửa (kế toán) được trình / sửa thay."""
    # UX-R8-G3-06: hóa đơn mua sinh khi KTT "Ghi nhận có duyệt KTT" HĐĐT mà vẫn đứng tên KTT (không có Kế toán tải HĐĐT)
    # → Kế toán trình thay, KTT không tự lập tự duyệt
    if (doc.doctype == "SC Purchase Invoice" and doc.get("sc_einvoice") and doc.get("sc_match_status") == "Ghi nhận có duyệt KTT"
            and doc.owner and "SupplyCore Chief Accountant" in frappe.get_roles(doc.owner)
            and frappe.session.user != doc.owner):
        return True
    try:
        return bool(doc.owner) and doc.owner != "Administrator" and not frappe.has_permission(doc.doctype, "write", user=doc.owner)
    except Exception:
        return False


def _guard_owner_only(doc, what):
    """UX-V28-01: qua giao diện, chỉ người lập (hoặc Quản trị hệ thống) sửa / trình lại chứng từ nháp hoặc bị từ chối."""
    if doc.flags.in_approval or not getattr(frappe.local, "request", None) or doc.is_new():
        return
    user = frappe.session.user
    if user in (doc.owner, "Administrator") or "System Manager" in frappe.get_roles(user) or _owner_cannot_write(doc):
        return
    frappe.throw(_("Chỉ người lập ({0}) được {1} {2} {3}. Người duyệt dùng Duyệt hoặc Từ chối kèm ý kiến.").format(
        _full_name(doc.owner), what, doc_label(doc.doctype), doc.name), frappe.PermissionError, title=_("Không phải người lập"))


def _guard_reviewer_edit(doc):
    """UX-P03: chứng từ đã trình — chỉ người lập sửa (sửa thì trình lại từ bậc 1). Người duyệt không sửa / xóa hộ.
    Chỉ áp cho thao tác qua giao diện (có request); script, seed, test và hành động duyệt (in_approval) không bị chặn."""
    if doc.flags.in_approval or not getattr(frappe.local, "request", None) or frappe.session.user == doc.owner:
        return
    frappe.throw(_("{0} {1} đã trình duyệt — chỉ người lập được sửa. Người duyệt dùng Duyệt hoặc Từ chối (kèm ý kiến).")
                 .format(doc_label(doc.doctype), doc.name), frappe.PermissionError, title=_("Đang chờ duyệt"))


def on_trash(doc, method=None):
    if doc.docstatus == 0 and doc.get("approval_status") == REJECTED:
        _guard_owner_only(doc, _("xóa"))  # UX-V28-01
    if doc.docstatus == 0 and doc.get("approval_status") in (PENDING, APPROVED):
        _guard_reviewer_edit(doc)
        # UX-V15-02: qua giao diện, người lập cũng phải rút lại trước khi xóa (giữ lịch sử duyệt đang chạy)
        if getattr(frappe.local, "request", None) and not doc.flags.in_approval:
            frappe.throw(_("{0} {1} đang trong quy trình duyệt — bấm \"Rút lại để sửa\" trước khi xóa.")
                         .format(doc_label(doc.doctype), doc.name), title=_("Đã trình duyệt"))


def on_update(doc, method=None):
    if doc.flags.get("f03_renotify"):
        doc.flags.f03_renotify = False
        notify_step(doc)


def before_submit(doc, method=None):
    """F03-BR01: không submit khi chưa Đã duyệt.

    Người duyệt hợp lệ của bậc cuối bấm Submit thì coi như Duyệt bậc đó (giữ thao tác một bước cũ).
    Administrator (tài khoản hệ thống: dữ liệu mẫu, nhập liệu ban đầu) được submit thẳng, có ghi log.
    """
    c = cfg(doc.doctype)
    if not c or c.get("post_submit") or doc.flags.ignore_approval:
        return
    status = doc.get("approval_status") or DRAFT
    if status == APPROVED:
        return
    user = frappe.session.user
    # Administrator submit thẳng chỉ khi nhập liệu hệ thống (script, seed, test — không có request HTTP).
    # Qua giao diện, Administrator theo quy trình như mọi người (UX-R02: tự lập rồi tự duyệt chuyển kho).
    admin_bypass = user == "Administrator" and not getattr(frappe.local, "request", None)
    if status in (DRAFT, REJECTED):
        rule, steps = _plan(doc, rule=find_rule(doc))
        if not steps:
            doc.update({"approval_status": APPROVED, "current_step": 0, "approval_rule": rule.name if rule else None,
                        "approval_steps": "[]"})
            _log(doc, LOG_SUBMIT, _no_rule_note(doc), step={}, persist=False)
            _sync_legacy(doc, persist=False)
            return
        if admin_bypass:
            doc.update({"approval_rule": rule.name, "approval_steps": json.dumps(steps, ensure_ascii=False)})
        elif len(steps) == 1:
            doc.update({"approval_status": PENDING, "current_step": steps[0]["step_no"], "approval_rule": rule.name,
                        "approval_steps": json.dumps(steps, ensure_ascii=False)})
            ok, _b, _r = check_can_approve(doc)
            if ok:
                _log(doc, LOG_SUBMIT, step=steps[0], persist=False)
            else:
                doc.approval_status = status
        else:
            ok = False
        status = doc.approval_status
    if admin_bypass:
        # UX-V12-02: chỉ xảy ra khi nhập liệu bằng script / dữ liệu mẫu (không qua giao diện)
        _log(doc, LOG_APPROVE, _("Nhập liệu hệ thống (script, dữ liệu mẫu — không qua giao diện): ghi sổ không qua quy trình duyệt"),
             step=current_step(doc) or {},
             persist=False)
        doc.update({"approval_status": APPROVED, "step_started_at": None})
        _sync_legacy(doc, persist=False)
        return
    if status == PENDING:
        step = current_step(doc)
        is_last = step and not any(cint(s["step_no"]) > cint(step.step_no) for s in _steps(doc))
        ok, behalf, reason = check_can_approve(doc)
        if is_last and ok:
            _log(doc, LOG_APPROVE, _("Duyệt khi submit"), step=step, on_behalf_of=behalf, persist=False)
            doc.update({"approval_status": APPROVED, "step_started_at": None})
            _sync_legacy(doc, persist=False, approved_role=step.role)
            _resolve_overdue(doc)
            return
        frappe.throw(_("{0} {1} chưa được duyệt (đang chờ bậc {2} – {3}). Chưa ghi sổ được.").format(
            doc_label(doc.doctype), doc.name, step.step_no if step else "?", role_label(step.role) if step else ""),
            title=_("Chưa duyệt"))
    frappe.throw(_("{0} {1} cần duyệt trước khi ghi sổ. Bấm \"Trình duyệt\".").format(  # UX-R6-G2-08
        doc_label(doc.doctype), doc.name), title=_("Chưa duyệt"))


# ---------------------------------------------------------------------------
# Thông báo + SLA
# ---------------------------------------------------------------------------
def _full_name(user):
    return frappe.db.get_value("User", user, "full_name") or user


def _fmt_money(v):
    return f"{flt(v):,.0f} ₫".replace(",", ".")  # UX-R7-G2-06: tiền "1.600.000 ₫"


def notify_step(doc):
    step = current_step(doc)
    if not step:
        return
    users = eligible_users(doc, step)
    if not _other_approvers(doc, step):  # UX-V35-07: báo Trưởng phòng VT duyệt thay
        users = sorted(set(users) | set(eligible_users(doc, {"role": FALLBACK_ROLE})))
    if not users:
        return
    # UX-R7-G2-06: chứng từ không có giá trị (vd yêu cầu chuyển kho) → không ghi "– 0 đ" (dễ hiểu nhầm)
    amt = flt(doc_amount(doc))
    subject = _("[SupplyCore] {0} {1} chờ anh/chị duyệt – {2}").format(
        doc_label(doc.doctype), doc.name, _full_name(doc.owner)) + (f" – {_fmt_money(amt)}" if abs(amt) >= 0.5 else "")
    _send(doc, users, subject, _("Bậc {0} ({1}). Mở SupplyCore → Chờ tôi duyệt.").format(step.step_no, role_label(step.role)))


def _notify_owner(doc, status, comment=None):
    if not doc.owner or doc.owner in ("Administrator", frappe.session.user):
        return
    subject = _("[SupplyCore] {0} {1} {2}").format(doc_label(doc.doctype), doc.name,
                                                   _("đã được duyệt") if status == APPROVED else _("bị từ chối"))
    _send(doc, [doc.owner], subject, comment or "")


def _send(doc, users, subject, body):
    try:
        for u in users:
            frappe.get_doc({"doctype": "Notification Log", "for_user": u, "type": "Alert", "subject": subject,
                            "email_content": body, "document_type": doc.doctype, "document_name": doc.name,
                            "from_user": frappe.session.user}).insert(ignore_permissions=True)
        # UX-V67-12: chưa cấu hình hộp thư gửi đi thì chỉ báo trong ứng dụng (tránh câu báo tiếng Anh của Frappe)
        if not frappe.db.exists("Email Account", {"default_outgoing": 1, "enable_outgoing": 1}):
            return
        frappe.sendmail(recipients=users, subject=subject,
                        message=f"<p>{frappe.utils.escape_html(subject)}</p><p>{frappe.utils.escape_html(body)}</p>",
                        reference_doctype=doc.doctype, reference_name=doc.name)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "F03 notify")


def _resolve_overdue(doc):
    for a in frappe.get_all("SC Alert", filters={"alert_type": ALERT_TYPE, "resolved": 0,
                                                 "reference_doctype": doc.doctype, "reference_name": doc.name},
                            pluck="name"):
        frappe.db.set_value("SC Alert", a, {"resolved": 1, "resolution_action": "Acted Upon",
                                            "resolved_by": frappe.session.user, "resolved_at": now()})


def check_overdue_approvals():
    """E2 (hourly): quá sla_hours chưa xử lý → SC Alert approval_overdue cho người duyệt; leo thang theo
    escalate_overdue_alerts có sẵn."""
    created = 0
    for dt in REGISTRY:
        rows = frappe.get_all(dt, filters={"approval_status": PENDING, "docstatus": ["<", 2]},
                              fields=["name", "current_step", "approval_steps", "step_started_at"])
        for r in rows:
            step = next((s for s in (json.loads(r.approval_steps or "[]")) if cint(s["step_no"]) == cint(r.current_step)), None)
            if not step or not r.step_started_at:
                continue
            due = add_to_date(get_datetime(r.step_started_at), hours=cint(step.get("sla_hours")) or 24)
            if due > now_datetime():
                continue
            title = _("{0} {1} quá hạn duyệt bậc {2}").format(doc_label(dt), r.name, step["step_no"])
            if frappe.db.exists("SC Alert", {"alert_type": ALERT_TYPE, "resolved": 0, "reference_doctype": dt,
                                             "reference_name": r.name, "title": title}):
                continue
            doc = frappe.get_doc(dt, r.name)
            users = eligible_users(doc, step)[:20] or [None]
            for u in users:
                frappe.get_doc({
                    "doctype": "SC Alert", "alert_type": ALERT_TYPE, "severity": "Warning", "alert_date": now(),
                    "title": title, "reference_doctype": dt, "reference_name": r.name, "assigned_to": u,
                    "due_date": getdate(due), "value_amount": doc_amount(doc),
                    "message": _("Chờ {0} từ {1} (SLA {2} giờ).").format(role_label(step["role"]), r.step_started_at,
                                                                        step.get("sla_hours")),
                }).insert(ignore_permissions=True)
                created += 1
    return created


# ---------------------------------------------------------------------------
# Thông tin cho giao diện
# ---------------------------------------------------------------------------
def summary(doc, user=None) -> dict:
    user = user or frappe.session.user
    c = cfg(doc.doctype)
    status = doc.get("approval_status") or DRAFT
    can_approve, behalf, reason = check_can_approve(doc, user) if status == PENDING else (False, None, None)
    # UX-V20-01: chứng từ duyệt sau khi submit (Yêu cầu vật tư) — "Trình duyệt" = submit bản nháp
    can_submit = (status in (DRAFT, REJECTED) and doc.docstatus == 0
                  and frappe.has_permission(doc.doctype, "submit" if c.get("post_submit") else "write", doc=doc, user=user)
                  and (user in (doc.owner, "Administrator") or "System Manager" in frappe.get_roles(user)
                       or _owner_cannot_write(doc)))  # UX-V28-01; UX-V36-05
    if can_submit and doc.doctype == "SC Stock Count Campaign" and doc.get("status") != "Chờ duyệt xử lý":
        can_submit = False  # UX-V48-06 / V56-10: chỉ trình khi đã ký biên bản (Chờ duyệt xử lý)
    if doc.doctype == "SC Supplier Quotation" and doc.get("status") == "Hết hạn" and doc.docstatus == 0:
        can_submit = False  # UX-V47-09: báo giá hết hạn không trình duyệt
        status = "Hết hạn"  # UX-V48-04
    steps = _steps(doc)
    if status in (DRAFT, REJECTED) and doc.docstatus == 0:
        try:
            _r, steps = _plan(doc, rule=find_rule(doc))
        except Exception:
            steps = []
    # UX-R10-G3-11: chứng từ tự báo luồng duyệt chưa xác định (vd hóa đơn chưa chọn thuế suất → tạm "Lệch") — không hiện bậc tạm
    preview_pending = None
    _pp = getattr(doc, "approval_preview_pending", None)
    if status in (DRAFT, REJECTED) and doc.docstatus == 0 and callable(_pp):
        try:
            preview_pending = _pp()
        except Exception:
            preview_pending = None
        if preview_pending:
            steps = []
    step = current_step(doc)
    # UX-V10-01: chứng từ đã duyệt mà chưa ghi sổ được → người lập / người duyệt trả về để sửa hoặc hủy
    can_return = (status == APPROVED and doc.docstatus == 0 and not c.get("post_submit")
                  # UX-V35-10: người lập dùng "Rút lại để sửa"; "Trả về người lập" dành cho người duyệt
                  and (user == "Administrator" or (user != doc.owner and _approved_by(doc, user))
                       or "System Manager" in frappe.get_roles(user)))
    can_withdraw = (((status in (PENDING, APPROVED) and doc.docstatus == 0 and not c.get("post_submit"))
                     or (status in (PENDING, REJECTED) and doc.docstatus == 1 and c.get("post_submit")))  # UX-V23-04, V24-01
                    and (user == doc.owner or "System Manager" in frappe.get_roles(user)))
    return {
        "warnings": approval_warnings(doc), "can_return": bool(can_return), "can_withdraw": bool(can_withdraw),
        "enabled": True, "label": c.get("label"), "status": status, "current_step": cint(doc.get("current_step")),
        "docstatus": doc.docstatus,  # UX-V64-08
        "preview_pending": preview_pending,  # UX-R10-G3-11
        # UX-R10-G3-12: "Từ chối" do người duyệt / KTT trả lại người lập (dòng nhật ký cuối "Trả lại") → nhãn "Đã trả lại"
        "returned": bool(status == REJECTED and (doc.get("approval_log") or [])
                         and doc.get("approval_log")[-1].action == LOG_RESET),
        "rule": doc.get("approval_rule") if steps else None, "steps": steps,  # UX-V27-07: không ghi quy tắc khi không bậc nào áp dụng "post_submit": bool(c.get("post_submit")),
        "auto_submit": bool(c.get("auto_submit")), "step_started_at": doc.get("step_started_at"),
        "can_submit_for_approval": bool(can_submit), "can_approve": bool(can_approve),
        "on_behalf_of": behalf, "reason": reason,
        "require_comment_on_reject": bool(step and step.require_comment_on_reject),
        "log": [{"step_no": r.step_no, "role": r.role, "action": r.action, "user": r.user,
                 "user_name": _full_name(r.user) if r.user else None, "on_behalf_of": r.on_behalf_of,
                 "at": r.at, "comment": r.comment} for r in doc.get("approval_log") or []],
    }


def block_trash_when_locked(doc, locked, label=None, state=None):
    """UX-R9-G2-06: chứng từ đang ở trạng thái gửi duyệt / khóa (ngoài bộ máy duyệt F03) không xóa được — kể cả người lập
    hay người duyệt; người lập "Rút lại để sửa" về nháp rồi mới xóa. Quản trị hệ thống (dọn dữ liệu) và Administrator được xóa."""
    if not locked or frappe.session.user == "Administrator" or "System Manager" in frappe.get_roles():
        return
    frappe.throw(_("{0} {1} {2} — không xóa được. Người lập bấm \"Rút lại để sửa\" về nháp rồi mới xóa.").format(
        label or doc_label(doc.doctype), doc.name, state or _("đang chờ duyệt")), title=_("Không xóa được"))
