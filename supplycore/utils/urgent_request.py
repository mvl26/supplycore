"""UX-V31-D22-03 (FR-M6-005; Q18 — BA chưa chốt, tạm theo đề xuất QA):
yêu cầu khẩn từ khoa (Phiếu lĩnh purpose = Urgent, Yêu cầu chuyển kho transfer_type = Urgent).

- Bắt buộc lý do khẩn.
- Báo ngay cho thủ kho kho nguồn (Notification Log) khi phiếu khẩn được lập hoặc chuyển sang khẩn.
- check_urgent_sla(): phiếu khẩn quá SLA (mặc định 30 phút) chưa xử lý → SC Alert cho Quản lý.
  Gọi tay được (Quản lý / quản trị); có trong scheduler_events nhưng chỉ chạy khi site bật scheduler.
- Hàng chờ: list_docs sắp phiếu khẩn lên đầu (sc_is_urgent desc) — UX-R7-G1-05: cờ chỉ bật khi phiếu khẩn còn chờ.
"""

import frappe
from frappe import _
from frappe.utils import add_to_date, now_datetime, get_datetime

SLA_MINUTES = 30
STOREKEEPER_ROLES = ("SupplyCore Storekeeper", "Warehouse Officer")
MANAGER_ROLES = ("SupplyCore Manager",)

# doctype → (trường khẩn, giá trị khẩn, kho nguồn, nhãn, trạng thái "đã xử lý")
SPEC = {
    "SC Dispensing Request": ("purpose", "Urgent", "from_warehouse", "Phiếu lĩnh khẩn", ("Issued", "Dispensed", "Cancelled")),
    "SC Transfer Request": ("transfer_type", "Urgent", "from_warehouse", "Yêu cầu chuyển kho khẩn", ("Received", "Cancelled")),
}


# UX-R8-G1-02: nhãn tiếng Việt của trạng thái "đã xử lý" trong ghi chú tự đóng cảnh báo
DONE_LABEL = {"Issued": "Đã cấp đủ", "Dispensed": "Đã cấp cho người bệnh", "Received": "Đã nhận", "Cancelled": "Đã hủy"}


def is_urgent(doc) -> bool:
    spec = SPEC.get(doc.doctype)
    return bool(spec and doc.get(spec[0]) == spec[1])


def validate(doc, method=None):
    """Gọi từ validate của DR / TR: cờ khẩn + bắt buộc lý do."""
    urgent = is_urgent(doc)
    # UX-R7-G1-05: cờ sắp xếp (ẩn) chỉ bật khi phiếu khẩn CÒN CHỜ xử lý — đã cấp / nhận / hủy thì sắp theo thường
    doc.sc_is_urgent = 1 if urgent and doc.docstatus < 2 and doc.get("status") not in SPEC[doc.doctype][4] else 0
    if urgent and not (doc.get("urgent_reason") or "").strip() and not doc.flags.get("sc_his_import") \
            and not doc.flags.get("from_cabinet") and doc.get("import_source") != "HIS Import":
        frappe.throw(_("Yêu cầu khẩn: nhập \"Lý do khẩn\""), title=_("Thiếu lý do khẩn"))


def sync_flags(doctype=None, name=None):
    """UX-R7-G1-05: tính lại cờ sc_is_urgent (chỉ dùng để list_docs xếp phiếu khẩn còn chờ lên đầu) sau khi trạng thái
    đổi bằng db_set (xuất kho, cấp cho người bệnh, nhận chuyển kho, hủy…). Gọi không tham số = quét cả bảng
    (chạy kèm check_urgent_sla 5 phút / lần)."""
    for dt, (f, v, _whf, _label, done) in SPEC.items():
        if doctype and dt != doctype:
            continue
        cond = "AND name = %(n)s" if name else ""
        frappe.db.sql(f"""UPDATE `tab{dt}` SET sc_is_urgent = IF(`{f}` = %(v)s AND docstatus < 2
                              AND COALESCE(status, '') NOT IN %(done)s, 1, 0)
            WHERE COALESCE(sc_is_urgent, 0) != IF(`{f}` = %(v)s AND docstatus < 2 AND COALESCE(status, '') NOT IN %(done)s, 1, 0)
            {cond}""", {"v": v, "done": tuple(done), "n": name})


def on_update(doc, method=None):
    """Báo thủ kho ngay khi phiếu khẩn mới lập hoặc vừa chuyển sang khẩn (một lần)."""
    if not is_urgent(doc) or doc.docstatus == 2:
        return
    before = doc.get_doc_before_save()
    if before is not None and is_urgent(before):
        return
    notify_storekeepers(doc)


def _users_with_roles(roles):
    return frappe.db.sql_list("""SELECT DISTINCT hr.parent FROM `tabHas Role` hr JOIN `tabUser` u ON u.name = hr.parent
        WHERE hr.parenttype = 'User' AND hr.role IN %(r)s AND u.enabled = 1
          AND u.name NOT IN ('Administrator', 'Guest')""", {"r": tuple(roles)})


def storekeepers_for(warehouse):
    from supplycore.utils.scope import allowed_warehouses
    out = []
    for u in _users_with_roles(STOREKEEPER_ROLES):
        try:
            allowed = allowed_warehouses(u)
        except Exception:
            allowed = None
        if allowed is None or not warehouse or warehouse in allowed:
            out.append(u)
    return out[:30]


def managers_for(warehouse):
    """UX-R6-G1 (ghi chú 3): mọi Quản lý phụ trách kho nguồn (phạm vi kho), không còn ai thì mọi Quản lý."""
    from supplycore.utils.scope import allowed_warehouses
    users = _users_with_roles(MANAGER_ROLES)
    out = []
    for u in users:
        try:
            allowed = allowed_warehouses(u)
        except Exception:
            allowed = None
        if allowed is None or not warehouse or warehouse in allowed:
            out.append(u)
    return (out or users)[:30] or ["Administrator"]


def resolve_done_alerts(doctype=None, name=None):
    """UX-R6-G1 (ghi chú 3): phiếu khẩn đã xử lý (xuất / nhận / hủy) → tự đóng cảnh báo quá hạn còn mở."""
    filters = {"alert_type": "urgent_request_sla", "resolved": 0}
    if doctype:
        filters["reference_doctype"] = doctype
    if name:
        filters["reference_name"] = name
    n = 0
    for a in frappe.get_all("SC Alert", filters=filters, fields=["name", "reference_doctype", "reference_name"], limit=500):
        spec = SPEC.get(a.reference_doctype)
        if not spec:
            continue
        st, ds = frappe.db.get_value(a.reference_doctype, a.reference_name, ["status", "docstatus"]) or (None, 2)
        if ds == 2 or st in spec[4]:
            frappe.db.set_value("SC Alert", a.name, {
                "resolved": 1, "resolved_at": now_datetime(), "resolved_by": "Administrator", "action_taken": 1 if ds != 2 else 0,
                "remarks": _("Tự đóng: {0} {1} đã xử lý ({2})").format(spec[3], a.reference_name, _("Đã hủy") if ds == 2 else _(DONE_LABEL.get(st, st)))},  # UX-R8-G1-02
                update_modified=False)
            n += 1
    return n


def _notify(users, doc, subject):
    for u in users:
        if u == frappe.session.user:
            continue
        frappe.get_doc({"doctype": "Notification Log", "for_user": u, "type": "Alert", "subject": subject,
                        "document_type": doc.doctype, "document_name": doc.name,
                        "email_content": subject}).insert(ignore_permissions=True)


def notify_storekeepers(doc):
    spec = SPEC[doc.doctype]
    wh = doc.get(spec[2])
    wh_label = frappe.db.get_value("SC Warehouse", wh, "warehouse_name") if wh else ""
    # UX-R6-G2-08: tên kho đã có chữ "Kho" → không thêm "kho" (tránh "kho Kho …")
    subject = _("{0} {1} — {2}: {3}").format(spec[3], doc.name, wh_label or wh or "",
                                                 (doc.get("urgent_reason") or "").strip()[:120])
    _notify(storekeepers_for(wh), doc, subject)


@frappe.whitelist()
def check_urgent_sla(minutes: int = SLA_MINUTES):
    """Phiếu khẩn quá `minutes` phút chưa xử lý → cảnh báo Quản lý (không tạo trùng cho cùng phiếu)."""
    if frappe.session.user not in ("Administrator",) and not (set(frappe.get_roles()) & set(MANAGER_ROLES + ("System Manager",))):
        frappe.throw(_("Chỉ Quản lý kiểm tra SLA yêu cầu khẩn"), frappe.PermissionError)
    minutes = int(minutes or SLA_MINUTES)
    cutoff = add_to_date(now_datetime(), minutes=-minutes)
    created = []
    resolve_done_alerts()  # UX-R6-G1: đóng cảnh báo của phiếu đã xử lý
    sync_flags()  # UX-R7-G1-05
    for dt, (f, v, whf, label, done) in SPEC.items():
        rows = frappe.get_all(dt, filters={f: v, "docstatus": ["<", 2], "status": ["not in", list(done)],
                                            "creation": ["<=", cutoff]},
                              fields=["name", whf, "creation", "urgent_reason"], limit=200)
        for r in rows:
            if frappe.db.exists("SC Alert", {"alert_type": "urgent_request_sla", "reference_doctype": dt,
                                             "reference_name": r.name, "resolved": 0}):
                continue
            mins = int((now_datetime() - get_datetime(r.creation)).total_seconds() // 60)
            title = _("{0} {1} quá {2} phút chưa xử lý").format(label, r.name, minutes)
            msg = _("Lập lúc {0} ({1} phút trước), kho nguồn {2}. Lý do khẩn: {3}").format(
                frappe.format(r.creation, {"fieldtype": "Datetime"}), mins, r.get(whf) or "", r.urgent_reason or "")
            for u in managers_for(r.get(whf)):  # UX-R6-G1: mọi Quản lý của kho nguồn
                frappe.get_doc({"doctype": "SC Alert", "alert_type": "urgent_request_sla", "severity": "Critical",
                                "alert_date": now_datetime(), "reference_doctype": dt, "reference_name": r.name,
                                "assigned_to": u, "title": title[:140], "message": msg}).insert(ignore_permissions=True)
            created.append(r.name)
    return {"alerts_for": created}


def scheduled_check():
    """Chạy khi site bật scheduler (không tự bật)."""
    frappe.set_user("Administrator")
    check_urgent_sla()
