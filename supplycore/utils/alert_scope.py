"""UX-V46-01: cảnh báo theo vai — mỗi người thấy cảnh báo gửi cho mình và cảnh báo chưa giao của nghiệp vụ mình phụ trách.
Trưởng phòng VT, Giám đốc, Kiểm toán, Quản trị thấy toàn viện."""

import frappe

ALL = {"System Manager", "SupplyCore Manager", "SupplyCore Executive", "SupplyCore Auditor"}
ROLE_DOCTYPES = {
    "SupplyCore Storekeeper": ("SC Batch", "SC Item", "SC Warehouse", "SC Stock Entry", "SC Purchase Receipt", "SC Transfer Request",
                               "SC Transfer Receipt", "SC Monitoring Point", "SC Environment Incident", "SC Chemical Incident",
                               "SC Inventory Count Sheet", "SC Receiving Inspection Record", "SC Cabinet Replenishment"),
    "Warehouse Officer": ("SC Batch", "SC Item", "SC Warehouse", "SC Stock Entry", "SC Purchase Receipt", "SC Transfer Request",
                          "SC Transfer Receipt", "SC Monitoring Point", "SC Environment Incident", "SC Inventory Count Sheet"),
    "SupplyCore Accountant": ("SC Purchase Invoice", "SC Payment Request", "SC Payment Entry", "SC Supplier Reconciliation"),
    "SupplyCore Chief Accountant": ("SC Purchase Invoice", "SC Payment Request", "SC Payment Entry", "SC Supplier Reconciliation"),
    "SupplyCore Purchaser": ("SC Purchase Order", "Framework Contract", "SC Supplier", "SC Supplier Quotation", "SC Material Request"),
    "Pharmacy Officer": ("SC Item", "SC Batch", "SC Dispensing Request", "SC Recall Notice"),
    "QC Officer": ("SC Batch", "SC Purchase Receipt", "SC Receiving Inspection Record", "SC Recall Notice", "SC Quality Inspection"),
    "SupplyCore Chemical Safety": ("SC Chemical Incident", "SC Item", "SC Batch"),
    "BHYT Officer": ("SC Item", "SC BHYT Code Config", "SC Integration Source"),
    "SupplyCore Tender Officer": ("SC Tender Plan", "SC Tender Package", "SC Award Decision", "Framework Contract"),
}


def _doctypes(user):
    roles = set(frappe.get_roles(user))
    if roles & ALL or user == "Administrator":
        return None
    dts = set()
    for r in roles:
        dts |= set(ROLE_DOCTYPES.get(r, ()))
    return dts


def query(user=None):
    user = user or frappe.session.user
    dts = _doctypes(user)
    if dts is None:
        return ""
    u = frappe.db.escape(user)
    like = frappe.db.escape(f"%{user}%")
    cond = f"(`tabSC Alert`.assigned_to = {u} OR `tabSC Alert`.sc_recipients LIKE {like}"
    if dts:
        lst = ", ".join(frappe.db.escape(d) for d in sorted(dts))
        cond += (f" OR (IFNULL(`tabSC Alert`.assigned_to, '') = '' AND IFNULL(`tabSC Alert`.sc_recipients, '') = ''"
                 f" AND `tabSC Alert`.reference_doctype IN ({lst}))")
    return cond + ")"


def has_permission(doc, ptype=None, user=None):
    user = user or frappe.session.user
    dts = _doctypes(user)
    # UX-V48-02: cảnh báo không sửa tay — xử lý / tạm ẩn / phân công qua nút (chỉ cần quyền đọc);
    # cảnh báo đã xử lý thì khóa với mọi người trừ quản trị
    if ptype in ("write", "delete", "submit", "cancel", "amend"):
        if user == "Administrator" or "System Manager" in frappe.get_roles(user):
            return True
        if doc.get("resolved") or dts is not None:
            return False
    if dts is None:
        return True
    if doc.get("assigned_to") == user or user in (doc.get("sc_recipients") or ""):
        return True
    if not doc.get("assigned_to") and not doc.get("sc_recipients") and doc.get("reference_doctype") in dts:
        return True
    return False
