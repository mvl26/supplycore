"""F06 — Hồ sơ pháp lý vật tư (NĐ 98/2021 sửa bởi NĐ 07/2023, NĐ 04/2025; TT 57/2025/TT-BYT).

- validate_item: bắt buộc theo loại hàng (VTYT tiêu hao, Hóa chất IVD), Cấp khẩn cấp có hạn, đổi tình trạng có căn cứ
- block_lines (BR01/BR02/BR03): chặn dòng vật tư không còn hiệu lực trên MR mua, Release Order, PO, phiếu nhập
- daily_check: cảnh báo GPNK sắp hết hạn (BR02), số lưu hành bị thu hồi còn tồn (E1), PO đang mở (E2)
"""

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate, now, cint

from supplycore.utils import settings

REGULATED = ("VTYT tiêu hao", "Hóa chất IVD")
VALID = "Còn hiệu lực"
DEVICE_GROUP_FROM = "2027-01-01"  # TT 57/2025: 6 nhóm TBYT áp dụng từ 01/01/2027
LEGAL_FIELDS = ("item_type", "registration_no", "registration_type", "registration_status", "registration_expiry",
                "risk_class", "device_group", "import_license_no", "import_license_expiry")


# ---------------------------------------------------------------------------
# SC Item
# ---------------------------------------------------------------------------
def default_item_type(item_group):
    """Loại hàng mặc định: đi ngược cây nhóm hàng tới nhóm có default_item_type."""
    seen = set()
    while item_group and item_group not in seen:
        seen.add(item_group)
        row = frappe.db.get_value("SC Item Group", item_group, ["default_item_type", "parent_group"], as_dict=True)
        if not row:
            break
        if row.default_item_type:
            return row.default_item_type
        item_group = row.parent_group
    return None


def missing_legal(doc, on_date=None) -> list:
    """Danh sách nhãn trường pháp lý còn thiếu (dùng cho validate và báo cáo)."""
    miss = []
    if doc.get("item_type") in REGULATED:
        for fld, label in (("registration_no", "Số lưu hành"), ("registration_type", "Loại số lưu hành"),
                           ("risk_class", "Phân loại rủi ro")):
            if not doc.get(fld):
                miss.append(label)
        if getdate(on_date or nowdate()) >= getdate(DEVICE_GROUP_FROM) and not doc.get("device_group"):
            miss.append("Nhóm TBYT (TT 57/2025)")
    if doc.get("registration_type") == "Cấp khẩn cấp" and not doc.get("registration_expiry"):
        miss.append("Hạn (cấp khẩn cấp)")
    if doc.get("registration_status") and doc.registration_status != VALID and not doc.get("registration_status_ref"):
        miss.append("Văn bản căn cứ đổi tình trạng")
    if doc.get("import_license_no") and not doc.get("import_license_expiry"):
        miss.append("Hạn giấy phép nhập khẩu")
    return miss


def validate_item(doc, method=None):
    derived = not doc.get("item_type")
    if derived:
        doc.item_type = default_item_type(doc.item_group) or "Vật tư khác"
    if not doc.get("registration_status"):
        doc.registration_status = VALID
    if not doc.get("is_central_procurement"):
        doc.is_central_procurement = "Không"
    miss = missing_legal(doc)
    if not miss:
        return
    msg = _("Vật tư {0} ({1}) thiếu thông tin pháp lý: {2}").format(doc.name or doc.item_name, doc.item_type,
                                                                   ", ".join(miss))
    # Bắt buộc khi người dùng chọn loại hàng / sửa thông tin pháp lý. Loại hàng tự suy từ nhóm (nhập hàng loạt,
    # đồng bộ HIS, dữ liệu trước go-live) chỉ cảnh báo — xem báo cáo "Vật tư thiếu thông tin pháp lý".
    if doc.is_new():
        touched = not derived
    else:
        before = doc.get_doc_before_save()
        touched = before is not None and any((before.get(f) or None) != (doc.get(f) or None) for f in LEGAL_FIELDS)
    # UX-R3-G1-03: mã tạo từ phiếu đề nghị (hội đồng duyệt) — phiếu đề nghị không có đủ trường pháp lý; tạo mã rồi
    # nhắc chuyên viên danh mục bổ sung (cảnh báo + bình luận), không kẹt phiếu ở "Chờ hội đồng"
    if (touched or doc.flags.strict_legal) and not doc.flags.from_item_request:
        frappe.throw(msg, title=_("Thiếu thông tin pháp lý"))
    if doc.flags.from_item_request:
        doc.flags.legal_missing = miss
    frappe.msgprint(msg, indicator="orange", alert=True)


def effective_status(item) -> tuple:
    """(hợp lệ?, lý do) — BR03: cấp khẩn cấp quá hạn = bị thu hồi."""
    r = item if isinstance(item, dict) else frappe.db.get_value(
        "SC Item", item, ["name", "item_name", "registration_status", "registration_status_ref", "registration_type",
                          "registration_expiry", "registration_no"], as_dict=True)
    if not r:
        return True, ""
    st = r.get("registration_status") or VALID
    if st != VALID:
        return False, _("số lưu hành {0} {1} theo {2}").format(r.get("registration_no") or "", st.lower(),
                                                             r.get("registration_status_ref") or _("(chưa nhập căn cứ)"))
    if r.get("registration_type") == "Cấp khẩn cấp" and r.get("registration_expiry") \
            and getdate(r.registration_expiry) < getdate(nowdate()):
        return False, _("số lưu hành cấp khẩn cấp đã hết hạn {0}").format(
            frappe.utils.formatdate(r.registration_expiry, "dd/MM/yyyy"))
    return True, ""


# ---------------------------------------------------------------------------
# BR01–BR03: chặn dòng trên chứng từ
# ---------------------------------------------------------------------------
_ITEM_FIELD = {"Release Order": "item_code"}


def _submitting(doc):
    return doc.docstatus == 1 and getattr(doc, "_action", None) == "submit"


def block_lines(doc, method=None):
    # UX-D14-02: kiểm cả lúc ghi sổ (validate khi submit có docstatus = 1) — vật tư bị thu hồi / hết hiệu lực
    # trong lúc chứng từ chờ duyệt không được lọt qua
    if doc.docstatus != 0 and not _submitting(doc):
        return
    if doc.doctype == "SC Material Request" and doc.get("request_type") not in ("Purchase", "Urgent"):
        return
    fld = _ITEM_FIELD.get(doc.doctype, "item")
    errors = []
    lic_check = doc.doctype in ("SC Purchase Order", "Release Order")
    today = getdate(nowdate())
    for row in doc.get("items") or []:
        code = row.get(fld)
        if not code:
            continue
        ok, why = effective_status(code)
        if not ok:
            errors.append(_("Dòng {0} {1}: {2}").format(row.idx, code, why))
            continue
        if lic_check:
            lic = frappe.db.get_value("SC Item", code, ["import_license_no", "import_license_expiry"], as_dict=True)
            if lic and lic.import_license_no and lic.import_license_expiry and getdate(lic.import_license_expiry) < today:
                errors.append(_("Dòng {0} {1}: giấy phép nhập khẩu {2} hết hạn {3}").format(
                    row.idx, code, lic.import_license_no, frappe.utils.formatdate(lic.import_license_expiry, "dd/MM/yyyy")))
    if errors:
        frappe.throw("<br>".join(errors), title=_("Vật tư không còn hiệu lực pháp lý (F06)"))


def block_lines_on_submit(doc, method=None):
    """Phiếu nhập: chặn submit nếu trong lúc nháp vật tư bị thu hồi."""
    errors = []
    for row in doc.get("items") or []:
        ok, why = effective_status(row.get("item")) if row.get("item") else (True, "")
        if not ok:
            errors.append(_("Dòng {0} {1}: {2}").format(row.idx, row.item, why))
    if errors:
        frappe.throw("<br>".join(errors), title=_("Vật tư không còn hiệu lực pháp lý (F06)"))


# ---------------------------------------------------------------------------
# Cảnh báo hằng ngày
# ---------------------------------------------------------------------------
def _alert(alert_type, severity, title, message, item, due=None, assigned_to=None, amount=None):
    if frappe.db.exists("SC Alert", {"alert_type": alert_type, "resolved": 0, "reference_doctype": "SC Item",
                                     "reference_name": item, "title": title}):
        return 0
    frappe.get_doc({"doctype": "SC Alert", "alert_type": alert_type, "severity": severity, "alert_date": now(),
                    "title": title, "message": message[:1000], "reference_doctype": "SC Item", "reference_name": item,
                    "due_date": due, "assigned_to": assigned_to, "value_amount": amount}).insert(ignore_permissions=True)
    return 1


def stock_by_warehouse(item):
    return frappe.db.sql("""SELECT warehouse, SUM(qty_change) qty, SUM(qty_change * valuation_rate) val
        FROM `tabSC Stock Ledger Entry` WHERE item=%s AND is_cancelled=0
        GROUP BY warehouse HAVING qty > 0 ORDER BY qty DESC""", item, as_dict=True)


def open_po_lines(item):
    return frappe.db.sql("""SELECT po.name, po.supplier, po.owner, poi.qty - IFNULL(poi.received_qty, 0) open_qty
        FROM `tabSC Purchase Order Item` poi JOIN `tabSC Purchase Order` po ON po.name = poi.parent
        WHERE poi.item=%s AND po.docstatus = 1 AND po.status NOT IN ('Completed', 'Closed', 'Cancelled')
          AND poi.qty > IFNULL(poi.received_qty, 0)""", item, as_dict=True)


def daily_check():
    created = 0
    days = cint(settings.get("import_license_warning_days")) or 90
    today = getdate(nowdate())
    # BR02: GPNK sắp hết hạn / đã hết hạn
    for r in frappe.get_all("SC Item", filters={"disabled": 0, "import_license_no": ["is", "set"],
                                                "import_license_expiry": ["<=", add_days(today, days)]},
                            fields=["name", "item_name", "import_license_no", "import_license_expiry"]):
        left = (getdate(r.import_license_expiry) - today).days
        title = _("GPNK {0} của {1} {2}").format(
            r.import_license_no, r.item_name, _("đã hết hạn") if left < 0 else _("còn {0} ngày").format(left))
        created += _alert("import_license_expiring", "Critical" if left < 0 else "Warning", title,
                          _("Hạn giấy phép nhập khẩu {0}. Quá hạn thì không lập được đơn mua mới.").format(
                              frappe.utils.formatdate(r.import_license_expiry, "dd/MM/yyyy")),
                          r.name, due=r.import_license_expiry)
    # E1/E2 + BR03: số lưu hành không còn hiệu lực
    rows = frappe.get_all("SC Item", filters={"disabled": 0}, or_filters=[
        ["registration_status", "!=", VALID],
        ["registration_type", "=", "Cấp khẩn cấp"]],
        fields=["name", "item_name", "registration_status", "registration_status_ref", "registration_type",
                "registration_expiry", "registration_no"])
    for r in rows:
        ok, why = effective_status(r)
        if ok:
            continue
        stock = stock_by_warehouse(r.name)
        if stock:
            lines = "; ".join(f"{s.warehouse}: {frappe.utils.flt(s.qty, 2):g}" for s in stock[:20])
            created += _alert("registration_revoked", "Critical", _("{0} — {1}, còn tồn").format(r.item_name, why),
                              _("Tồn: {0}. Lập lệnh thu hồi từ vật tư này.").format(lines), r.name,
                              amount=sum(s.val or 0 for s in stock))
        for po in open_po_lines(r.name):
            created += _alert("registration_revoked_po", "Warning",
                              _("{0} trên {1} chưa nhận — {2}").format(r.item_name, po.name, why),
                              _("Liên hệ nhà cung cấp {0} hủy dòng ({1:g} chưa nhận).").format(po.supplier, po.open_qty),
                              r.name, assigned_to=po.owner)
    return created


@frappe.whitelist(methods=["POST"])
def make_recall(item, batch_no=None):
    """E1: nút "Lập lệnh thu hồi" — tạo SC Recall Notice nháp cho lô còn tồn nhiều nhất của vật tư."""
    if not frappe.has_permission("SC Recall Notice", "create"):
        frappe.throw(_("Không có quyền lập lệnh thu hồi"), frappe.PermissionError)
    it = frappe.db.get_value("SC Item", item, ["registration_status_ref", "registration_no", "registration_status"],
                             as_dict=True)
    if not batch_no:
        b = frappe.db.sql("""SELECT batch, SUM(qty_change) q FROM `tabSC Stock Ledger Entry`
            WHERE item=%s AND is_cancelled=0 AND IFNULL(batch,'')!='' GROUP BY batch HAVING q > 0
            ORDER BY q DESC LIMIT 1""", item)
        batch_no = b[0][0] if b else None
    if not batch_no:
        frappe.throw(_("Vật tư không còn lô tồn kho nào để thu hồi"))
    doc = frappe.get_doc({"doctype": "SC Recall Notice", "recall_type": "Mandatory", "item": item, "batch_no": batch_no,
                          "regulatory_reference": it.registration_status_ref,
                          "recall_reason": _("Số lưu hành {0} {1}").format(it.registration_no or "",
                                                                            (it.registration_status or "").lower())})
    doc.insert()
    return doc.name


@frappe.whitelist()
def missing_report():
    """Báo cáo "Vật tư thiếu thông tin pháp lý" (VTYT/IVD thiếu số lưu hành, rủi ro, …)."""
    out = []
    for r in frappe.get_all("SC Item", filters={"disabled": 0, "item_type": ["in", REGULATED]},
                            fields=["name", "item_name", "item_group", "item_type", *LEGAL_FIELDS[1:],
                                    "registration_status_ref"], limit_page_length=0):
        miss = missing_legal(frappe._dict(r))
        if miss:
            out.append({"item": r.name, "item_name": r.item_name, "item_group": r.item_group,
                        "item_type": r.item_type, "missing": ", ".join(miss)})
    return out


# ---------------------------------------------------------------------------
# F06-BR04: vật tư thuộc mua sắm tập trung (Quốc gia / Địa phương)
# ---------------------------------------------------------------------------
def _central_items(codes):
    codes = [c for c in codes if c]
    if not codes:
        return {}
    return dict(frappe.get_all("SC Item", filters={"name": ["in", codes], "is_central_procurement": ["in", ["Quốc gia", "Địa phương"]]},
                               fields=["name", "is_central_procurement"], as_list=True))


def check_central_po(doc, method=None):
    """PO: dòng vật tư mua sắm tập trung phải gắn hợp đồng mua sắm tập trung (kết quả F15)."""
    central = _central_items([r.get("item") for r in doc.get("items") or []])
    if not central:
        return
    bad = []
    for r in doc.get("items"):
        if r.item not in central:
            continue
        fc = r.get("sc_framework_contract") or doc.get("framework_contract")
        if not fc or not frappe.db.get_value("Framework Contract", fc, "is_central_procurement"):
            bad.append(f"{r.item} ({central[r.item]})")
    if bad:
        frappe.throw(_("Vật tư thuộc mua sắm tập trung chỉ đặt theo hợp đồng mua sắm tập trung: {0}").format(", ".join(bad[:10])),
                     title=_("F06-BR04"))


def block_central_quotation(doc, method=None):
    """Cấm báo giá cho vật tư mua sắm tập trung."""
    central = _central_items([r.get("item") for r in doc.get("items") or []])
    if central:
        frappe.throw(_("Không lấy báo giá cho vật tư thuộc mua sắm tập trung: {0}").format(", ".join(list(central)[:10])),
                     title=_("F06-BR04"))
