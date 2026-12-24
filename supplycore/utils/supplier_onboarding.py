"""F12 — Duyệt và đưa NCC mới vào danh sách; trạng thái NCC (Đề nghị / Đang thẩm định / Đã duyệt / Tạm ngừng / Ngừng)."""

import frappe
from frappe import _
from frappe.utils import add_months, cint, getdate, now, nowdate

from supplycore.utils import settings

PROPOSED, REVIEW, APPROVED, SUSPENDED, STOPPED = "Đề nghị", "Đang thẩm định", "Đã duyệt", "Tạm ngừng", "Ngừng"
TRANSITIONS = {
    PROPOSED: {REVIEW, STOPPED},
    REVIEW: {APPROVED, PROPOSED, STOPPED},
    APPROVED: {SUSPENDED, STOPPED, REVIEW},
    SUSPENDED: {APPROVED, STOPPED},
    STOPPED: {REVIEW},
}
DEFAULT_CHECKS = [
    "Hồ sơ giấy tờ bắt buộc (F11) đầy đủ, còn hiệu lực",
    "Tra cứu mã số thuế: đang hoạt động",
    "Đăng ký kinh doanh có ngành nghề phù hợp nhóm hàng",
    "Năng lực cung ứng (kho, phương tiện, nhân sự, thời gian giao)",
    "Tham chiếu khách hàng khác (bệnh viện, cơ sở y tế)",
    "Thông tin ngân hàng khớp tên đơn vị (kế toán xác nhận)",
]
SUPPLIER_DOCTYPES = ("SC Purchase Order", "SC Supplier Quotation", "Framework Contract")


# ---------------------------------------------------------------------------
# Trạng thái NCC
# ---------------------------------------------------------------------------
def status_of(supplier):
    return frappe.db.get_value("SC Supplier", supplier, "sc_supplier_status") or APPROVED


def set_status(supplier, to, reason=None, reference=None, force=False):
    """BR03: chuyển trạng thái có log và lý do."""
    sup = frappe.get_doc("SC Supplier", supplier)
    frm = sup.sc_supplier_status or PROPOSED
    if frm == to:
        return to
    if not force and to not in TRANSITIONS.get(frm, set()):
        frappe.throw(_("Không chuyển NCC từ {0} sang {1}").format(frm, to))
    if to in (SUSPENDED, STOPPED) and not (reason or "").strip():
        frappe.throw(_("Nhập lý do tạm ngừng / ngừng NCC"))
    _log(sup, frm, to, reason, reference)
    vals = {"sc_supplier_status": to}
    if to in (SUSPENDED, STOPPED):
        vals["sc_suspend_reason"] = reason
    elif to == APPROVED:
        vals["sc_suspend_reason"] = None
    sup.db_set(vals)  # không chạy lại validate hồ sơ (F11) — chỉ đổi trạng thái
    sup.add_comment("Info", _("Trạng thái NCC: {0} → {1}{2}").format(frm, to, f". Lý do: {reason}" if reason else ""))  # UX-V11-03
    return to


@frappe.whitelist()
def change_status(supplier, status, reason=None):
    """Trưởng phòng VT / GĐ tạm ngừng, mở lại, ngừng NCC (E3)."""
    if not ({"SupplyCore Manager", "SupplyCore Executive", "System Manager"} & set(frappe.get_roles())):
        frappe.throw(_("Chỉ Trưởng phòng Vật tư / Giám đốc đổi trạng thái NCC"), frappe.PermissionError)
    if status == APPROVED and status_of(supplier) != SUSPENDED:
        frappe.throw(_("NCC chỉ được duyệt qua hồ sơ thẩm định"))
    return set_status(supplier, status, reason)


def _log(sup, frm, to, reason=None, reference=None):
    row = sup.append("sc_status_log", {"changed_on": now(), "from_status": frm, "to_status": to, "changed_by": frappe.session.user,
                                       "reason": reason})
    if reference:
        row.reference_doctype, row.reference = reference.doctype, reference.name
    if not sup.is_new():
        row.db_insert()
    return row


@frappe.whitelist()
def suspend(supplier, reason=None):
    return change_status(supplier, SUSPENDED, reason)


@frappe.whitelist()
def reopen(supplier, reason=None):
    if not (reason or "").strip():  # UX-V11-03: BR03 — mọi lần chuyển trạng thái phải có lý do
        frappe.throw(_("Nhập lý do mở lại NCC"))
    return change_status(supplier, APPROVED, reason)


@frappe.whitelist()
def stop(supplier, reason=None):
    return change_status(supplier, STOPPED, reason)


@frappe.whitelist()
def start_onboarding(supplier):
    """Mở (hoặc lập) hồ sơ thẩm định cho NCC Đề nghị / Ngừng."""
    name = frappe.db.get_value("SC Supplier Onboarding", {"supplier": supplier, "docstatus": 0})
    if not name:
        doc = frappe.get_doc({"doctype": "SC Supplier Onboarding", "supplier": supplier,
                              "source": "Đánh giá lại" if status_of(supplier) == STOPPED else "Đề nghị mới"}).insert()
        name = doc.name
    return {"name": name, "url": f"/supplycore/doc/SC Supplier Onboarding/{name}"}


def validate_supplier(doc, method=None):
    """NCC mới về Đề nghị (trừ khi tạo nhanh từ trúng thầu); không sửa tay trạng thái."""
    if doc.is_new():
        if doc.flags.sc_status_change:
            return
        if frappe.session.user == "Administrator" and not getattr(frappe.local, "request", None):
            # nhập liệu hệ thống (script, seed, test — không có request HTTP) coi là đã duyệt, có log.
            # UX-V11-01: qua giao diện, Administrator theo quy trình như mọi người (NCC mới = Đề nghị, phải thẩm định)
            doc.sc_supplier_status = APPROVED
            doc.sc_approved_on = doc.sc_approved_on or nowdate()
            doc.sc_review_due = doc.sc_review_due or add_months(nowdate(), 12)
            doc.append("sc_status_log", {"changed_on": now(), "to_status": APPROVED, "changed_by": "Administrator",
                                         "reason": _("Nhập liệu ban đầu bởi Administrator")})
        else:
            doc.sc_supplier_status = PROPOSED
        return
    if not doc.flags.sc_status_change and doc.has_value_changed("sc_supplier_status"):
        doc.sc_supplier_status = doc.get_doc_before_save().sc_supplier_status


# UX-D11-01: chỉ gọi nội bộ khi ghi nhận kết quả trúng thầu (award.py) — không mở API
def quick_approve_from_award(supplier_name, tax_id=None, groups=None, reference_doctype=None, reference_name=None):
    """E1: NCC trúng thầu chưa có → tạo nhanh, Đã duyệt cho đúng nhóm hàng trúng; vẫn phải bổ sung hồ sơ F11."""
    import json
    groups = json.loads(groups) if isinstance(groups, str) else (groups or [])
    # HDND-D-13: chuẩn hóa MST (bỏ khoảng trắng, gạch ngang "0600297151-998") trước khi tra trùng — NCC lưu MST viết liền
    tax_id = (tax_id or "").strip().replace(" ", "").replace("-", "") or None
    name = frappe.db.get_value("SC Supplier", {"tax_id": tax_id}) if tax_id else None
    sup = frappe.get_doc("SC Supplier", name) if name else frappe.get_doc({"doctype": "SC Supplier", "supplier_name": supplier_name,
                                                                              "tax_id": tax_id})
    have = {r.item_group for r in sup.get("supplied_item_groups") or []}
    for g in groups:
        if g and g not in have:
            sup.append("supplied_item_groups", {"item_group": g, "remarks": _("Trúng thầu {0}").format(reference_name or "")})
    frm = sup.get("sc_supplier_status") if name else None
    sup.sc_supplier_status = APPROVED
    sup.sc_approved_on, sup.sc_approved_by = nowdate(), frappe.session.user
    sup.sc_review_due = sup.sc_review_due or add_months(nowdate(), 12)
    row = sup.append("sc_status_log", {"changed_on": now(), "from_status": frm, "to_status": APPROVED,
                                       "changed_by": frappe.session.user, "reason": _("Trúng thầu {0} — bổ sung hồ sơ F11").format(
                                           reference_name or "")})
    if reference_doctype and reference_name:
        row.reference_doctype, row.reference = reference_doctype, reference_name
    sup.flags.sc_status_change = True
    sup.flags.ignore_permissions = True
    sup.flags.ignore_mandatory = True  # liên hệ, địa chỉ, giấy tờ bổ sung sau (E1)
    sup.save() if name else sup.insert()
    return sup.name


# ---------------------------------------------------------------------------
# Hồ sơ thẩm định
# ---------------------------------------------------------------------------
def validate(doc):
    if not doc.checklist:
        for c in DEFAULT_CHECKS:
            doc.append("checklist", {"check_item": c, "result": "Chưa kiểm"})
    for c in doc.checklist:  # UX-V63-04: mục giấy tờ bắt buộc không có "Không áp dụng"
        if c.check_item == DEFAULT_CHECKS[0] and c.result == "Không áp dụng":
            frappe.throw(_("Mục \"{0}\" là bắt buộc với mọi NCC — không chọn \"Không áp dụng\".").format(DEFAULT_CHECKS[0]))
    from supplycore.utils.supplier_docs import compute_status
    sup = frappe.get_doc("SC Supplier", doc.supplier)
    st, blocked, missing = compute_status(sup)
    doc.doc_status, doc.doc_missing = st, ", ".join(missing) or None
    if not doc.approved_groups:
        for r in sup.get("supplied_item_groups") or []:
            doc.append("approved_groups", {"item_group": r.item_group})
    if doc.docstatus == 0:
        other = frappe.db.get_value("SC Supplier Onboarding", {"supplier": doc.supplier, "docstatus": 0, "name": ["!=", doc.name]})
        if other:
            frappe.throw(_("NCC đã có hồ sơ thẩm định đang mở: {0}").format(other))
        doc.status = {"Chờ duyệt": "Chờ duyệt", "Từ chối": "Từ chối"}.get(doc.get("approval_status"), "Nháp")
        if doc.get("approval_status") == "Chờ duyệt" and status_of(doc.supplier) in (PROPOSED, STOPPED):
            set_status(doc.supplier, REVIEW, _("Trình thẩm định"), doc)


def before_submit(doc):
    if doc.recommendation != "Đề nghị duyệt":
        frappe.throw(_("Kiến nghị phải là \"Đề nghị duyệt\" mới duyệt được NCC"))
    bad = [c.check_item for c in doc.checklist if (c.result or "Chưa kiểm") in ("Không đạt", "Chưa kiểm")]
    if bad:
        frappe.throw(_("Checklist còn {0} mục chưa kiểm / không đạt: {1}").format(len(bad), "; ".join(bad)),
                     title=_("Chưa thẩm định xong"))
    if not doc.approved_groups:
        frappe.throw(_("Chọn nhóm hàng NCC được phép cung cấp"))
    # UX-V61-02: mục "Hồ sơ giấy tờ bắt buộc" không được ghi Đạt khi hệ thống tính hồ sơ còn thiếu / hết hạn
    from supplycore.utils.supplier_docs import compute_status
    st, _blocked, missing = compute_status(frappe.get_doc("SC Supplier", doc.supplier))
    # UX-V62-01: mục giấy tờ bắt buộc luôn áp dụng; hồ sơ chưa "Đủ" thì không trình / duyệt được dù mục 1 chọn gì
    if any(c.check_item == DEFAULT_CHECKS[0] and c.result == "Không áp dụng" for c in doc.checklist):
        frappe.throw(_("Mục \"{0}\" là bắt buộc với mọi NCC — không chọn \"Không áp dụng\".").format(DEFAULT_CHECKS[0]),
                     title=_("Hồ sơ giấy tờ chưa đủ"))
    if st != "Đủ":
        frappe.throw(_("Hồ sơ giấy tờ của NCC đang \"{0}\"{1}. Bổ sung giấy tờ ở trang NCC rồi mới trình / duyệt hồ sơ thẩm định.").format(
                         st, f" (thiếu {', '.join(missing)})" if missing else ""),
                     title=_("Hồ sơ giấy tờ chưa đủ"))
    # UX-V61-02: trong lúc chờ duyệt NCC ở trạng thái "Đang thẩm định"
    if doc.docstatus == 0 and status_of(doc.supplier) in (PROPOSED, STOPPED):
        set_status(doc.supplier, REVIEW, _("Trình thẩm định"), doc)


def on_submit(doc):
    """(4) NCC chuyển Đã duyệt với nhóm hàng được phép; đánh giá lại sau 12 tháng."""
    sup = frappe.get_doc("SC Supplier", doc.supplier)
    sup.set("supplied_item_groups", [{"item_group": r.item_group, "remarks": r.remarks} for r in doc.approved_groups])
    sup.sc_approved_on, sup.sc_approved_by, sup.sc_onboarding = nowdate(), frappe.session.user, doc.name
    sup.sc_review_due = add_months(nowdate(), 12)
    frm = sup.sc_supplier_status
    sup.sc_supplier_status = APPROVED
    sup.sc_suspend_reason = None
    sup.append("sc_status_log", {"changed_on": now(), "from_status": frm, "to_status": APPROVED, "changed_by": frappe.session.user,
                                 "reason": _("Duyệt hồ sơ thẩm định"), "reference_doctype": doc.doctype, "reference": doc.name})
    sup.flags.sc_status_change = True
    sup.flags.ignore_permissions = True
    sup.save()
    doc.db_set("status", "Đã duyệt")


def on_cancel(doc):
    doc.db_set("status", "Đã hủy")
    # UX-V63-01: hủy hồ sơ (kể cả đã duyệt) → NCC về "Đề nghị", bỏ liên kết hồ sơ đã hủy, để lập hồ sơ mới được
    st = status_of(doc.supplier)
    if (st == APPROVED and frappe.db.get_value("SC Supplier", doc.supplier, "sc_onboarding") == doc.name) or st == REVIEW:
        set_status(doc.supplier, PROPOSED, _("Hủy hồ sơ thẩm định {0}").format(doc.name), doc, force=True)
    if frappe.db.get_value("SC Supplier", doc.supplier, "sc_onboarding") == doc.name:
        frappe.db.set_value("SC Supplier", doc.supplier, "sc_onboarding", None, update_modified=False)


def after_approval_set(doc):
    """UX-V62-06: cột trạng thái theo bước duyệt (engine ghi approval_status bằng db_set, không qua validate).
    UX-V62-10: rút lại về Nháp → NCC trở lại "Đề nghị"."""
    if doc.docstatus != 0:
        return
    ap = doc.get("approval_status") or "Nháp"
    if ap not in ("Nháp", "Chờ duyệt", "Từ chối"):  # UX-V63-03: "Đã duyệt" — on_submit xử lý, không coi là rút về nháp
        return
    st = ap
    if doc.status != st:
        doc.db_set("status", st, update_modified=False)
    if st == "Nháp" and status_of(doc.supplier) == REVIEW:
        set_status(doc.supplier, PROPOSED, _("Rút hồ sơ thẩm định {0} về nháp").format(doc.name), doc)


def on_trash(doc):
    """UX-V62-03: xóa hồ sơ nháp — gỡ liên kết trong lịch sử trạng thái NCC (giữ dòng lịch sử) để không chặn nhau."""
    if doc.docstatus != 0:
        return
    frappe.db.sql("""update `tabSC Supplier Status Log` set reference=null, reference_doctype=null,
                     reason=concat(coalesce(reason, ''), %s)
                     where reference_doctype='SC Supplier Onboarding' and reference=%s""",
                  (_(" (hồ sơ {0} đã xóa)").format(doc.name), doc.name))
    if status_of(doc.supplier) == REVIEW:
        set_status(doc.supplier, PROPOSED, _("Xóa hồ sơ thẩm định nháp {0}").format(doc.name))


def on_approval_rejected(doc, comment=None):
    if status_of(doc.supplier) == REVIEW:
        set_status(doc.supplier, PROPOSED, _("Từ chối hồ sơ thẩm định {0}: {1}").format(doc.name, comment or _("không đạt")), doc)  # UX-V64-09


# ---------------------------------------------------------------------------
# Kiểm soát trên chứng từ (BR01, BR02, E3)
# ---------------------------------------------------------------------------
def assert_not_blacklisted(doc):
    """UX-D6-02: NCC có cờ danh sách đen → không trình / ghi sổ chứng từ, trừ khi Lãnh đạo đã bật override (HĐ khung)."""
    sup = doc.get("supplier")
    if not sup or not frappe.db.get_value("SC Supplier", sup, "blacklist_flag"):
        return
    if doc.get("executive_override_blacklist"):
        return
    # UX-R2-G3-05: chứng từ theo đúng hợp đồng khung (cùng NCC) đã được Giám đốc cho phép → đi tiếp, có ghi chú.
    # Chứng từ có dòng ngoài hợp đồng được phép vẫn chặn.
    fcs = {doc.get("framework_contract")} if doc.get("framework_contract") else set()
    rows = doc.get("items") or []
    fcs |= {r.get("sc_framework_contract") for r in rows if r.get("sc_framework_contract")}
    if fcs:
        ok = True
        for fc in fcs:
            v = frappe.db.get_value("Framework Contract", fc, ["executive_override_blacklist", "supplier", "docstatus"], as_dict=True)
            if not (v and v.executive_override_blacklist and v.supplier == sup and v.docstatus == 1):
                ok = False
        if ok and rows and doc.doctype == "SC Purchase Order":
            ok = all(r.get("sc_framework_contract") or doc.get("framework_contract") for r in rows)
        if ok:
            msg = _("NCC {0} trong danh sách đen — được phép theo hợp đồng khung {1} (Giám đốc cho phép).").format(
                sup, ", ".join(sorted(fcs)))
            # UX-R3-G3-05: chỉ ghi một lần cho mỗi chứng từ (trước ghi lặp mỗi lần lưu / trình)
            if not doc.is_new() and not doc.flags.get("sc_bl_noted") and not frappe.db.exists(
                    "Comment", {"reference_doctype": doc.doctype, "reference_name": doc.name, "comment_type": "Info", "content": msg}):
                doc.flags.sc_bl_noted = True
                doc.add_comment("Info", msg)
            return
    from supplycore.api.frontend import _dt_vi  # UX-RT-G3-07: tên loại chứng từ tiếng Việt
    # UX-R4-G3-05: nhãn tiếng Việt, tên NCC; chứng từ theo HĐ khung → nêu HĐ cần Giám đốc cho phép
    sup_name = frappe.db.get_value("SC Supplier", sup, "supplier_name") or sup
    label = f"{sup_name} ({sup})" if sup_name != sup else sup
    if doc.meta.has_field("executive_override_blacklist"):
        hint = _("Cần Giám đốc bấm \"Cho phép NCC danh sách đen\" trên hợp đồng này.")
    elif fcs:
        hint = _("Đề nghị Giám đốc cho phép trên hợp đồng khung {0} (nút \"Cho phép NCC danh sách đen\"), "
                 "hoặc gỡ NCC khỏi danh sách đen.").format(", ".join(sorted(fcs)))
    else:
        hint = _("Gỡ NCC khỏi danh sách đen hoặc chọn NCC khác.")
    frappe.throw(_("NCC {0} đang trong danh sách đen — không trình duyệt / ghi sổ {1}. {2}").format(
        label, _dt_vi(doc.doctype).lower() if _dt_vi(doc.doctype) != doc.doctype else _(doc.doctype), hint),
        title=_("NCC danh sách đen"))


@frappe.whitelist(methods=["POST"])
def set_blacklist_override(contract, value=1, reason=None):
    """UX-RT-G3-03 (D6-02): Giám đốc bật / tắt cờ cho phép hợp đồng khung với NCC danh sách đen. Vai Giám đốc chỉ có quyền
    đọc hợp đồng nên không lưu form được → hàm riêng: kiểm vai, bắt lý do, ghi bằng db_set (không đổi nội dung khác) + bình luận."""
    roles = set(frappe.get_roles())
    if frappe.session.user != "Administrator" and not {"SupplyCore Executive", "System Manager"} & roles:
        frappe.throw(_("Chỉ Giám đốc được bật / tắt cho phép NCC danh sách đen trên hợp đồng"), frappe.PermissionError,
                     title=_("Không có quyền"))
    doc = frappe.get_doc("Framework Contract", contract)
    if not frappe.has_permission("Framework Contract", "read", doc=doc):
        frappe.throw(_("Anh/chị không xem được hợp đồng {0}").format(contract), frappe.PermissionError, title=_("Không có quyền"))
    value = 1 if frappe.utils.cint(value) else 0
    reason = (reason or "").strip()
    if value and len(reason) < 5:
        frappe.throw(_("Nhập lý do cho phép giao dịch với NCC danh sách đen (ít nhất 5 ký tự)"), title=_("Thiếu lý do"))
    if doc.docstatus == 2:
        frappe.throw(_("Hợp đồng đã hủy"))
    doc.db_set("executive_override_blacklist", value)
    doc.add_comment("Info", _("{0} {1} cho phép NCC danh sách đen lúc {2}{3}").format(
        frappe.db.get_value("User", frappe.session.user, "full_name") or frappe.session.user,
        _("bật") if value else _("tắt"), frappe.utils.format_datetime(frappe.utils.now(), "dd/MM/yyyy HH:mm"),
        (" — " + reason) if reason else ""))
    return {"executive_override_blacklist": value}


def check_doc(doc, method=None):
    """BR01: PO, báo giá, hợp đồng chỉ cho NCC Đã duyệt. Tạm ngừng chặn chứng từ mới; PO đã gửi giữ nguyên (E3)."""
    sup = doc.get("supplier")
    # UX-D14-03: kiểm cả lúc ghi sổ — NCC bị tạm ngừng / đưa vào danh sách đen khi chứng từ đang chờ duyệt thì không ghi sổ được
    submitting = doc.docstatus == 1 and getattr(doc, "_action", None) == "submit"
    if not sup or (doc.docstatus != 0 and not submitting):
        return
    if submitting:
        assert_not_blacklisted(doc)  # UX-D6-02: NCC danh sách đen chặn khi ghi sổ (trừ có override của Lãnh đạo)
    st = status_of(sup)
    if st == APPROVED:
        if not submitting:
            _check_groups(doc)
        return
    if st == SUSPENDED and not doc.is_new() and doc.doctype != "SC Purchase Order" and not submitting:
        return
    frappe.throw(_("NCC {0} đang ở trạng thái {1} — chỉ giao dịch với NCC Đã duyệt").format(sup, st),
                 title=_("NCC chưa được duyệt (F12)"))


def _check_groups(doc):
    """BR02: vật tư phải thuộc nhóm NCC được phép (cảnh báo / chặn theo cấu hình)."""
    mode = settings.get("supplier_group_check") or "Cảnh báo"
    if mode == "Tắt" or not doc.get("items"):
        return
    allowed = set(frappe.get_all("SC Supplier Item Group", filters={"parent": doc.supplier, "parenttype": "SC Supplier"},
                                 pluck="item_group"))
    if not allowed:
        return
    groups = _with_ancestors(allowed)
    # UX-V29-03: vật tư đã có trong hợp đồng khung / báo giá đã duyệt của chính NCC này thì không cảnh báo nhóm hàng
    from supplycore.utils.contract_rows import items_with_contract  # F39: mã gốc + mã cỡ của dòng
    contracted = items_with_contract(None, supplier=doc.supplier)
    bad = []
    for r in doc.items:
        code = r.get("item") or r.get("item_code")
        if code in contracted or r.get("sc_framework_contract") or (doc.doctype != "Framework Contract" and doc.get("framework_contract")):
            continue
        g = code and frappe.get_cached_value("SC Item", code, "item_group")
        if g and g not in groups:
            bad.append(f"{code} ({g})")
    if not bad:
        return
    sname = frappe.get_cached_value("SC Supplier", doc.supplier, "supplier_name") or doc.supplier  # UX-V7-01: tên thay cho mã
    msg = _("Vật tư ngoài nhóm hàng {0} được phép cung cấp: {1}").format(sname, ", ".join(bad[:10]))
    if mode == "Chặn":
        frappe.throw(msg, title=_("F12-BR02"))
    frappe.msgprint(msg, indicator="orange", alert=True)


def out_of_group_items(supplier, item_codes):
    """UX-V31-Q3 (BUG-M1-4): vật tư ngoài nhóm hàng NCC được duyệt → ["mã (nhóm)", …]. NCC chưa khai nhóm → []."""
    allowed = set(frappe.get_all("SC Supplier Item Group", filters={"parent": supplier, "parenttype": "SC Supplier"},
                                 pluck="item_group"))
    if not supplier or not allowed:
        return []
    groups = _with_ancestors(allowed)
    bad = []
    for code in item_codes:
        g = code and frappe.get_cached_value("SC Item", code, "item_group")
        if g and g not in groups:
            bad.append(f"{code} ({g})")
    return bad


def supplier_block_reason(supplier, item):
    """UX-V7-01: lý do NCC không đặt được vật tư (dùng khi gợi ý NCC) — None nếu đặt được.
    Chỉ tính điều kiện chặn: NCC chưa Đã duyệt; vật tư ngoài nhóm hàng khi cấu hình F12-BR02 = Chặn."""
    if not supplier:
        return None
    st = status_of(supplier)
    if st != APPROVED:
        return _("NCC đang {0}").format(st)
    if (settings.get("supplier_group_check") or "Cảnh báo") != "Chặn":
        return None
    allowed = set(frappe.get_all("SC Supplier Item Group", filters={"parent": supplier, "parenttype": "SC Supplier"},
                                 pluck="item_group"))
    g = frappe.get_cached_value("SC Item", item, "item_group")
    if allowed and g and g not in _with_ancestors(allowed):
        return _("NCC không được phép cung cấp nhóm {0}").format(g)
    return None


def _with_ancestors(groups):
    """Nhóm được phép bao gồm mọi nhóm con của nó."""
    out = set(groups)
    for g in groups:
        lr = frappe.db.get_value("SC Item Group", g, ["lft", "rgt"])
        if lr and lr[0]:
            out |= set(frappe.get_all("SC Item Group", filters={"lft": [">=", lr[0]], "rgt": ["<=", lr[1]]}, pluck="name"))
    return out


def warn_pr(doc, method=None):
    """AC02: NCC Tạm ngừng / Ngừng mà PO đang mở → vẫn nhận, kèm cảnh báo."""
    if doc.docstatus == 0 and doc.get("supplier") and status_of(doc.supplier) in (SUSPENDED, STOPPED):
        frappe.msgprint(_("Lưu ý: NCC {0} đang {1} — chỉ nhận hàng của đơn đã gửi").format(doc.supplier, status_of(doc.supplier)),
                        indicator="orange", alert=True)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def approved_supplier_query(doctype, txt, searchfield, start, page_len, filters):
    """AC01: danh sách chọn NCC chỉ gồm NCC Đã duyệt."""
    return frappe.db.sql("""SELECT name, supplier_name FROM `tabSC Supplier`
        WHERE sc_supplier_status = 'Đã duyệt' AND disabled = 0 AND (name LIKE %(t)s OR supplier_name LIKE %(t)s)
        ORDER BY supplier_name LIMIT %(s)s, %(p)s""", {"t": f"%{txt}%", "s": start, "p": page_len})


def daily_check():
    """AC03: tới ngày đánh giá lại → alert MH."""
    buyers = [u for u in frappe.get_all("Has Role", filters={"role": ["in", ["SupplyCore Purchaser", "Purchase Officer"]],
                                                              "parenttype": "User"}, pluck="parent", distinct=True)
              if u not in ("Administrator", "Guest")][:3] or [None]
    n = 0
    for s in frappe.get_all("SC Supplier", filters={"sc_supplier_status": APPROVED, "sc_review_due": ["<=", nowdate()]},
                            fields=["name", "supplier_name", "sc_review_due"]):
        if frappe.db.exists("SC Alert", {"alert_type": "supplier_review_due", "reference_name": s.name, "resolved": 0}):
            continue
        for u in buyers:
            frappe.get_doc({"doctype": "SC Alert", "alert_type": "supplier_review_due", "severity": "Warning", "alert_date": now(),
                            "reference_doctype": "SC Supplier", "reference_name": s.name, "assigned_to": u,
                            "title": _("Đến hạn đánh giá lại NCC {0} ({1})").format(s.supplier_name, s.sc_review_due)[:140]
                            }).insert(ignore_permissions=True)
            n += 1
    return n
