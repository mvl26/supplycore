"""SupplyCore — Access matrix cho FE.

Trả về 1 call duy nhất tại boot: module nào hiện, doctype nào đọc/ghi/tạo/submit
được, feature nào (data_io/users/putaway) bật. FE dùng để ẩn menu, gate route,
ẩn nút action — "không có phận sự thì không thấy".

API: supplycore.api.access.menu()
"""

from __future__ import annotations

import frappe


# ---------------------------------------------------------------------------
# Static role matrix — đồng bộ với ROLE_GUIDE trong users.py
# ---------------------------------------------------------------------------

# Mỗi module → role tối thiểu để xem (intersection: user có ≥ 1 role là OK).
# 'admin' là alias cho System Manager / SupplyCore Manager (luôn xem tất cả).
MODULE_ROLES: dict[str, list[str]] = {
    "m0":  ["System Manager", "SupplyCore Manager", "SupplyCore User",
            "SupplyCore Storekeeper", "SupplyCore Accountant", "BHYT Officer",
            "Pharmacy Officer", "Warehouse Officer", "SupplyCore Auditor"],
    "m1":  ["System Manager", "SupplyCore Manager", "SupplyCore Accountant",
            "SupplyCore Executive", "SupplyCore Purchaser", "SupplyCore Auditor"],
    "m2":  ["System Manager", "SupplyCore Manager", "SupplyCore Purchaser",
            "Department Requester", "SupplyCore Auditor"],
    "m3":  ["System Manager", "SupplyCore Manager", "SupplyCore Storekeeper",
            "Warehouse Officer", "QC Officer", "SupplyCore Auditor"],
    "m4":  ["System Manager", "SupplyCore Manager", "SupplyCore Storekeeper",
            "Warehouse Officer", "SupplyCore Auditor"],
    "m5":  ["System Manager", "SupplyCore Manager", "Pharmacy Officer",
            "QC Officer", "SupplyCore Storekeeper", "SupplyCore Auditor"],
    "m6":  ["System Manager", "SupplyCore Manager", "SupplyCore Storekeeper",
            "Warehouse Officer", "Department Requester", "SupplyCore Auditor"],
    "m7":  ["System Manager", "SupplyCore Manager", "Pharmacy Officer",
            "SupplyCore Ward Staff", "BHYT Officer", "SupplyCore Auditor"],
    "m8":  ["System Manager", "SupplyCore Manager", "SupplyCore Accountant",
            "SupplyCore Auditor"],
    "m9":  ["System Manager", "SupplyCore Manager", "SupplyCore Storekeeper",
            "Warehouse Officer", "SupplyCore Auditor"],
    "m10": ["System Manager", "SupplyCore Manager", "SupplyCore Auditor",
            "QC Officer", "Pharmacy Officer"],
    "m11": ["System Manager", "SupplyCore Manager", "SupplyCore Executive",
            "SupplyCore Auditor", "SupplyCore Accountant"],
}

# Feature flags — top-level page khác module
FEATURE_ROLES: dict[str, list[str]] = {
    # /dashboard, /alerts, /stock-balance — mọi role SC đều thấy
    "dashboard":     ["System Manager"] + list({r for v in MODULE_ROLES.values() for r in v}),
    "alerts":        ["System Manager", "SupplyCore Manager", "SupplyCore Auditor",
                       "Pharmacy Officer", "Warehouse Officer", "QC Officer",
                       "SupplyCore Storekeeper",
                       # UX-V25-02: cảnh báo của các vai trò này (hóa đơn đến hạn, mã BHYT, hợp đồng, hóa chất)
                       "SupplyCore Accountant", "SupplyCore Chief Accountant", "BHYT Officer",
                       "SupplyCore Tender Officer", "SupplyCore Chemical Safety", "SupplyCore Purchaser",
                       "SupplyCore Executive"],  # UX-V69-15: Giám đốc đọc được cảnh báo (alert_scope cho phép)
    "stock_balance": ["System Manager", "SupplyCore Manager", "SupplyCore Storekeeper",
                       "Warehouse Officer", "Pharmacy Officer", "SupplyCore Auditor",
                       "SupplyCore Ward Staff", "SupplyCore Accountant", "SupplyCore Executive"],  # UX-V78-06
    "warehouses":    ["System Manager", "SupplyCore Manager", "SupplyCore Storekeeper",
                       "Warehouse Officer", "SupplyCore Auditor"],
    "putaway":       ["System Manager", "SupplyCore Manager", "SupplyCore Storekeeper",
                       "Warehouse Officer"],
    "data_io":       ["System Manager", "SupplyCore Manager", "SupplyCore Storekeeper",
                       "SupplyCore Accountant", "SupplyCore Auditor",
                       "Warehouse Officer", "BHYT Officer", "Pharmacy Officer",
                       "SupplyCore Purchaser"],
    "users":         ["System Manager", "SupplyCore Manager"],
    "financial_reports": ["System Manager", "SupplyCore Manager", "SupplyCore Executive",
                          "SupplyCore Accountant", "SupplyCore Chief Accountant", "SupplyCore Auditor"],
    # UX-V36-07: cán bộ BHYT chỉ thấy tab Quyết toán BHYT của trang báo cáo tài chính
    "bhyt_settlement": ["System Manager", "SupplyCore Manager", "SupplyCore Executive", "SupplyCore Accountant",
                        "SupplyCore Chief Accountant", "SupplyCore Auditor", "BHYT Officer"],
    "batch_trace":   ["System Manager", "SupplyCore Manager", "SupplyCore Executive",
                       "SupplyCore Storekeeper", "Warehouse Officer", "QC Officer",
                       "SupplyCore Auditor", "Pharmacy Officer"],
    "warehouse_map": ["System Manager", "SupplyCore Manager", "SupplyCore Storekeeper",
                       "Warehouse Officer", "Pharmacy Officer", "SupplyCore Ward Staff",
                       "SupplyCore Auditor"],
    "map_editor":    ["System Manager", "SupplyCore Manager"],
    "settings":      ["System Manager", "SupplyCore Manager"],   # F01: Cấu hình hệ thống
}

# Doctype được FE quan tâm — dùng để batch-load permission
# Tránh fetch perm cho tất cả 200+ doctype Frappe — chỉ những doctype SC dùng.
TRACKED_DOCTYPES: list[str] = [
    "SC Change Request",  # UX-V67-03: người đề nghị chỉ xem — ẩn Lưu / Xóa / ô sửa
    # M0
    "SC Item", "SC Item Group", "SC UOM", "SC Supplier", "SC Warehouse",
    "Bin Location", "SC Department", "SC Patient", "SC BHYT Code Config",
    "SC GL Account",
    # M1
    "Framework Contract",
    # M2
    "SC Material Request", "SC Purchase Order",
    "Procurement Plan",  # UX-R6-G1-06: thiếu trong ma trận → giao diện tưởng có mọi quyền (hiện nút Hủy cho Thủ kho)
    # M3
    "SC Purchase Receipt", "SC Quality Inspection",
    # M4
    "SC Batch", "SC Stock Ledger Entry",
    # M6
    "SC Transfer Request", "SC Stock Entry",
    # M7
    "SC Dispensing Request", "SC Patient Dispensing",
    # M8
    "SC Purchase Invoice", "SC Payment Entry", "SC GL Entry",
    # M9
    "SC Inventory Count Sheet", "SC Stock Reconciliation",
    # M10
    "SC Recall Notice", "SC Investigation Report",
    # M11
    "SC Alert", "SC Alert Rule",
    # F02 / F03
    "SC User Scope", "SC Approval Rule", "SC Approval Delegation",
    "SC Council",
    "SC Code Format Rule",
    "SC Storage Condition",
    "SC Supplier Doc Type",
    "SC Supplier Quotation",
    "SC Quotation Comparison", "SC Batch Status Change", "SC Receipt Doc Type", "SC Receiving Inspection Record", "SC Disposal Request", "SC Period Closing", "SC Transfer Receipt", "SC Item Request", "SC Supplier Onboarding", "SC Tender Plan", "SC Tender Package", "SC Award Decision", "SC Contract Amendment", "SC Department Forecast", "SC Forecast Consolidation", "SC Scan Log", "SC Stock Count Campaign", "SC Cabinet Par Level", "SC Cabinet Replenishment", "SC E-Invoice Inbox", "SC Supplier Item Alias", "SC Payment Request", "SC Supplier Reconciliation", "SC VEN Review", "SC Supplier Scorecard", "SC Supplier Scorecard Template", "SC Medical Service", "SC Consumption Norm", "SC Consumption Record", "SC Integration Source", "SC Journal Export", "SC Account Mapping", "SC Chemical Incident", "SC Chemical Regulation List", "SC GHS Class", "SC ABC Analysis", "SC Monitoring Point", "SC Environment Reading", "SC Environment Incident",
]


def _has_any(user_roles: set[str], required: list[str]) -> bool:
    return bool(user_roles.intersection(required))


def _if_owner_perm(meta, ptype, user):
    from frappe.permissions import get_role_permissions
    try:
        return bool((get_role_permissions(meta, user=user, is_owner=True).get("if_owner") or {}).get(ptype))
    except Exception:
        return False


def _safe_feature(fn):
    try:
        return bool(fn())
    except Exception:
        return False


def _dept_cost_ok():
    """UX-R13-G4-04: cùng điều kiện supplycore.utils.dept_cost._require_access."""
    from supplycore.utils.dept_cost import _require_access
    return _require_access(soft=True) is not False


def _his_consumption_ok():
    """UX-R13-G4-04: cùng điều kiện supplycore.utils.his_consumption.queue (_his_guard + quyền đọc bản ghi tiêu hao)."""
    from supplycore.utils import his_consumption as hc
    if frappe.session.user == "Administrator":
        return True
    roles = set(frappe.get_roles())
    if not roles & hc.HIS_OPERATORS:
        return False
    return bool(roles & hc.HIS_ADMIN) or frappe.has_permission(hc.VOUCHER, "read")


@frappe.whitelist()
def menu() -> dict:
    """Ma trận quyền cho user hiện tại. Gọi 1 lần tại boot, cache ở FE."""
    user = frappe.session.user
    user_roles = set(frappe.get_roles(user))
    if "SupplyCore Chief Accountant" in user_roles:  # V-03: KTT thấy mọi màn hình của kế toán
        user_roles.add("SupplyCore Accountant")

    is_admin = "System Manager" in user_roles or "SupplyCore Manager" in user_roles

    modules = {m: _has_any(user_roles, roles) for m, roles in MODULE_ROLES.items()}
    features = {k: _has_any(user_roles, roles) for k, roles in FEATURE_ROLES.items()}

    # F01-BR05: công tắc cấu hình theo loại bệnh viện → cờ cho SPA (ẩn BHYT, phân hệ đấu thầu)
    from supplycore.utils.settings import apply_procurement_law, has_bhyt

    features["bhyt"] = has_bhyt()
    from supplycore.utils import settings as _sc_settings
    features["enforce_receipt_docs"] = bool(int(_sc_settings.get("enforce_receipt_docs") or 0))  # UX-B08
    features["procurement_law"] = apply_procurement_law()
    # UX-R13-G4-04: trang /dept-cost, /his-consumption — cùng điều kiện máy chủ kiểm khi gọi API (sang /403 thay vì mở trang rồi báo lỗi)
    features["dept_cost"] = _safe_feature(_dept_cost_ok)
    features["his_consumption"] = _safe_feature(_his_consumption_ok)

    # F02: phạm vi kho/khoa của user (None = mọi) + cờ E1 "chưa được phân kho"
    from supplycore.utils.scope import user_scope_summary

    scope = user_scope_summary(user)

    # Doctype perms — batch
    doctypes: dict[str, dict] = {}
    for dt in TRACKED_DOCTYPES:
        try:
            if not frappe.db.exists("DocType", dt):
                continue
            meta = frappe.get_meta(dt)
            doctypes[dt] = {
                "read":   1 if frappe.has_permission(dt, "read", user=user) else 0,
                "write":  1 if frappe.has_permission(dt, "write", user=user) else 0,
                "create": 1 if frappe.has_permission(dt, "create", user=user) else 0,
                "submit": 1 if (meta.is_submittable and
                                  frappe.has_permission(dt, "submit", user=user)) else 0,
                "cancel": 1 if (meta.is_submittable and
                                  frappe.has_permission(dt, "cancel", user=user)) else 0,
                "delete": 1 if frappe.has_permission(dt, "delete", user=user) else 0,
                # UX-V33-09: quyền xóa chỉ áp cho chứng từ do mình lập (DocPerm if_owner)
                "delete_own": 1 if _if_owner_perm(meta, "delete", user) else 0,
                "import": 1 if frappe.has_permission(dt, "import", user=user) else 0,  # UX-V40-08
                "is_submittable": int(meta.is_submittable or 0),
            }
        except Exception:
            # Nếu lỗi (doctype mới chưa migrate, v.v.) → coi như no access
            doctypes[dt] = {"read": 0, "write": 0, "create": 0, "submit": 0,
                             "cancel": 0, "delete": 0, "is_submittable": 0}

    return {
        "scope": scope,
        "user": user,
        "roles": sorted(user_roles),
        "is_admin": int(is_admin),
        "modules": modules,
        "features": features,
        "doctypes": doctypes,
    }
