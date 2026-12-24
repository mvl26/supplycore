"""F35 — Đối chiếu công nợ NCC.

Biên bản (SC Supplier Reconciliation) tính từ SC GL Entry tài khoản 331 theo NCC: số dư đầu kỳ, phát sinh mua, trả hàng,
thanh toán, số dư cuối kỳ. NCC xác nhận qua link có token (như F19) hoặc KT nhập từ bản ký scan; có chênh → liệt kê chứng từ
gây chênh. Submit (KTT ký, F03) khi hai bên thống nhất hoặc chênh lệch đã được giải thích đủ.
BR01: số dư cuối kỳ trước = số dư đầu kỳ này. BR02: biên bản đã chốt không sửa — hủy và sửa đổi thành biên bản thay thế.
R-09: thực hiện hợp đồng theo giá trị. R-08 (tuổi nợ) nâng cấp ở m8_accounting.api.financial_reports.ap_aging_report.
"""

import secrets

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, flt, get_datetime, get_url, getdate, now, now_datetime, today

SIGN_ROLES = {"SupplyCore Chief Accountant", "System Manager"}  # UX-R4-G3-04: KTT ký chốt biên bản


def _vnd(v):
    """UX-R4-G3-06: tiền trong thông báo dạng "105.000 ₫" như các màn hình khác."""
    from supplycore.utils.payment_request import _vnd as _f
    return _f(v)


def _can_sign(user=None):
    from supplycore.utils.approval import _acting_for
    user = user or frappe.session.user
    if user == "Administrator" or SIGN_ROLES & set(frappe.get_roles(user)):
        return True
    return bool(_acting_for(user, "SupplyCore Chief Accountant")[0])  # ủy quyền KTT

TOKEN_DAYS = 30
RATE_LIMIT = 20


def _payable():
    from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import _resolve_account
    acc = _resolve_account("331")
    if not acc:
        frappe.throw(_("Chưa cấu hình tài khoản 331 Phải trả NCC"))
    return acc


def balance(supplier, upto):
    """Số dư phải trả (Có − Nợ) tại hết ngày upto."""
    return flt(frappe.db.sql("""SELECT COALESCE(SUM(credit - debit), 0) FROM `tabSC GL Entry`
        WHERE account = %s AND party = %s AND is_cancelled = 0 AND posting_date <= %s""", (_payable(), supplier, upto))[0][0])


def compute(supplier, from_date, to_date):
    acc = _payable()
    opening = balance(supplier, add_days(from_date, -1))
    # UX-V37-01: giấy báo nợ (trả hàng) thuộc cột "Trả hàng", không trừ vào "Mua trong kỳ"
    # UX-R4-G3-02: tiền NCC hoàn cho giấy báo có (voucher_detail_no REFUND-…) là khoản thanh toán âm, không phải trả hàng
    rows = frappe.db.sql("""SELECT g.voucher_type, IF(IFNULL(pi.is_credit_note, 0) = 1 OR IFNULL(pi.is_debit_note, 0) = 1, 1, 0) cn,
            IF(IFNULL(g.voucher_detail_no, '') LIKE 'REFUND-%%', 1, 0) refund,
            SUM(g.credit) cr, SUM(g.debit) dr
        FROM `tabSC GL Entry` g LEFT JOIN `tabSC Purchase Invoice` pi ON g.voucher_type = 'SC Purchase Invoice' AND pi.name = g.voucher_no
        WHERE g.account = %s AND g.party = %s AND g.is_cancelled = 0 AND g.posting_date BETWEEN %s AND %s
        GROUP BY g.voucher_type, cn, refund""", (acc, supplier, from_date, to_date), as_dict=True)
    out = frappe._dict(opening=opening, purchases=0, returns=0, payments=0, other_adjustments=0)
    for r in rows:
        net = flt(r.cr) - flt(r.dr)
        if r.get("refund"):
            out.payments += -net
        elif r.voucher_type == "SC Purchase Invoice" and not r.cn:
            out.purchases += net
        elif r.voucher_type == "SC Purchase Invoice":
            out.returns += -net
        elif r.voucher_type == "SC Payment Entry":
            out.payments += -net
        else:
            out.other_adjustments += net
    out.closing = out.opening + out.purchases - out.returns - out.payments + out.other_adjustments
    return out


def _previous(doc):
    return frappe.db.get_value("SC Supplier Reconciliation",
                               {"supplier": doc.supplier, "docstatus": 1, "to_date": ["<", doc.from_date], "name": ["!=", doc.name or ""]},
                               ["name", "closing", "to_date"], as_dict=True, order_by="to_date desc")


def _opening_note(doc, prev):
    if not prev:
        return None
    if abs(flt(prev.closing) - flt(doc.opening)) > 0.5:
        return _("Số dư cuối kỳ biên bản {0} là {1}, khác số dư đầu kỳ này {2}: có chứng từ ghi lùi vào kỳ đã chốt. "
                 "Lập biên bản thay thế cho kỳ trước.").format(prev.name, _vnd(prev.closing), _vnd(doc.opening))
    if add_days(prev.to_date, 1) != getdate(doc.from_date):
        return _("Kỳ này không liền kỳ biên bản {0} (đến {1})").format(prev.name, frappe.format(prev.to_date, {"fieldtype": "Date"}))
    return None


def set_previous(doc):
    """Biên bản kỳ trước còn hiệu lực (đã chốt mới nhất cùng NCC trước kỳ) + ghi chú số dư đầu kỳ. Trả True nếu đổi."""
    prev = _previous(doc)
    old = (doc.get("previous_reconciliation"), doc.get("opening_note"))
    doc.previous_reconciliation = prev.name if prev else None
    doc.opening_note = _opening_note(doc, prev)
    return old != (doc.previous_reconciliation, doc.opening_note)


def fix_cancelled_previous(doc):
    """UX-R11-G3-02: biên bản kỳ trước đã bị hủy / thay thế → chuyển sang biên bản thay thế (đã chốt mới nhất cùng NCC
    trước kỳ) hoặc bỏ liên kết — chạy trước kiểm link của Frappe để không kẹt "Không thể liên kết tài liệu bị hủy"."""
    prev = doc.get("previous_reconciliation")
    if doc.docstatus == 2 or not prev:
        return False
    if frappe.db.get_value("SC Supplier Reconciliation", prev, "docstatus") in (1,):
        return False
    old = prev
    set_previous(doc)
    if old != doc.previous_reconciliation:
        frappe.msgprint(_("Biên bản kỳ trước {0} đã hủy / được thay thế — biên bản kỳ trước nay là {1}.").format(
            old, doc.previous_reconciliation or _("(không có)")), indicator="blue", alert=True)
    return True


def relink_next(doc):
    """UX-R11-G3-02: biên bản {doc} vừa hủy / vừa chốt (thay thế) → biên bản kỳ sau cùng NCC còn nháp / chờ duyệt
    tự lấy lại biên bản kỳ trước còn hiệu lực."""
    for name in frappe.get_all("SC Supplier Reconciliation", filters={
            "supplier": doc.supplier, "docstatus": 0, "from_date": [">", doc.to_date], "name": ["!=", doc.name]}, pluck="name"):
        d = frappe.get_doc("SC Supplier Reconciliation", name)
        if set_previous(d):
            d.db_set({"previous_reconciliation": d.previous_reconciliation, "opening_note": d.opening_note},
                     update_modified=False)


def validate_recon(doc):
    if getdate(doc.from_date) > getdate(doc.to_date):
        frappe.throw(_("Từ ngày phải trước đến ngày"))
    overlap = frappe.db.get_value("SC Supplier Reconciliation", {
        "supplier": doc.supplier, "docstatus": ["<", 2], "name": ["not in", [doc.name or "", doc.amended_from or ""]],
        "from_date": ["<=", doc.to_date], "to_date": [">=", doc.from_date]}, "name")
    if overlap:
        frappe.throw(_("Kỳ đối chiếu trùng với biên bản {0}").format(overlap))
    if doc.docstatus == 0:
        doc.update(compute(doc.supplier, doc.from_date, doc.to_date))
        set_previous(doc)
    confirmed = bool(doc.supplier_confirm_source)
    doc.difference = flt(doc.closing) - flt(doc.supplier_closing) if confirmed else 0
    if doc.docstatus == 0:
        doc.status = ("Có chênh lệch" if abs(flt(doc.difference)) > 0.5 else "NCC đã xác nhận") if confirmed else (
            "Đã gửi NCC" if doc.sent_at else "Nháp")


def check_ready(doc):
    """Điều kiện chốt biên bản (dùng khi trình, khi chuyển KTT ký và khi ghi sổ)."""
    # UX-R4-G3-04: không chốt kỳ chưa kết thúc — chứng từ phát sinh sau ngày chốt vẫn rơi vào kỳ
    # UX-R11-G3-01: kỳ kết thúc hôm nay cũng chưa hết — trong ngày còn chứng từ ghi vào kỳ (chỉ chốt từ ngày hôm sau)
    if getdate(doc.to_date) >= getdate(today()):
        frappe.throw(_("Kỳ đối chiếu đến {0} chưa kết thúc — chỉ chốt được khi kỳ đã kết thúc (đến hết ngày {0}), "
                       "tức từ ngày {1}.").format(
            getdate(doc.to_date).strftime("%d/%m/%Y"), getdate(add_days(doc.to_date, 1)).strftime("%d/%m/%Y")),
            title=_("Chưa hết kỳ"))
    prev = _previous(doc)
    if prev and abs(flt(prev.closing) - flt(doc.opening)) > 0.5:  # BR01
        frappe.throw(doc.opening_note or _("Số dư đầu kỳ khác số dư cuối kỳ trước"), title=_("F35-BR01"))
    if not doc.supplier_confirm_source:
        frappe.throw(_("Chưa có xác nhận số dư của NCC (qua link hoặc bản ký scan)"))
    diff = flt(doc.difference)
    if abs(diff) > 0.5:  # AC02
        if not doc.difference_items or any(not (r.explanation or "").strip() for r in doc.difference_items):
            frappe.throw(_("Chênh lệch {0}: liệt kê chứng từ gây chênh và giải thích trước khi chốt").format(
                _vnd(diff)), title=_("F35-AC02"))
        listed = sum(flt(r.amount) for r in doc.difference_items)
        if abs(listed - diff) > 0.5:
            frappe.throw(_("Tổng chứng từ chênh {0} chưa khớp chênh lệch {1}").format(
                _vnd(listed), _vnd(diff)), title=_("F35-AC02"))


def before_submit(doc):
    check_ready(doc)
    # UX-R4-G3-04: Kế toán trưởng ký chốt (F03); Kế toán lập, gửi NCC rồi bấm "Chuyển KTT ký"
    if not _can_sign():
        frappe.throw(_("Biên bản đối chiếu công nợ do Kế toán trưởng ký chốt. Bấm \"Chuyển KTT ký\" để Kế toán trưởng "
                       "kiểm tra và chốt."), frappe.PermissionError, title=_("Cần Kế toán trưởng ký"))


def before_cancel(doc):
    if not _can_sign():  # UX-R4-G3-04
        frappe.throw(_("Chỉ Kế toán trưởng hủy biên bản đối chiếu đã chốt"), frappe.PermissionError)


def request_sign(doc):
    """UX-R4-G3-04: Kế toán chuyển biên bản đã đủ điều kiện cho Kế toán trưởng ký chốt (giao việc + bình luận)."""
    if doc.docstatus != 0:
        frappe.throw(_("Biên bản đã chốt / đã hủy"))
    check_ready(doc)
    # UX-R5-G3-01: đưa biên bản vào luồng duyệt (bậc KTT) để Kế toán trưởng thấy nút "Duyệt" — duyệt bậc cuối là chốt
    from supplycore.utils import approval as eng
    started = None
    if eng.is_registered(doc.doctype) and doc.get("approval_status") in (None, "", eng.DRAFT, eng.REJECTED):
        frappe.db.sql("SELECT name FROM `tabSC Supplier Reconciliation` WHERE name = %s FOR UPDATE", doc.name)
        doc.reload()
        started = eng.start(doc)
    # Giao việc "Ký chốt" cho người duyệt của bậc hiện tại (đã lọc theo quyền xem chứng từ / ủy quyền);
    # không có bậc thì cho mọi KTT đang hoạt động
    step = eng.current_step(doc) if eng.is_registered(doc.doctype) else None
    if step:
        users = [u for u in eng.eligible_users(doc, step) if u != frappe.session.user]
    else:
        users = [u for u in frappe.get_all("Has Role", filters={"role": "SupplyCore Chief Accountant", "parenttype": "User"},
                                           pluck="parent", distinct=True)
                 if frappe.db.get_value("User", u, "enabled") and u not in ("Administrator", frappe.session.user)]
    # UX-R11-G3-HDND-D-15: như ghi sổ lùi ngày — chỉ KTT được cấu hình (phạm vi người dùng) nhận việc ký chốt
    from supplycore.utils.backdate_post import ktt_recipients
    role_holders = set(frappe.get_all("Has Role", filters={"role": "SupplyCore Chief Accountant", "parenttype": "User"},
                                      pluck="parent"))
    keep = ktt_recipients([u for u in users if u in role_holders])
    users = [u for u in users if u in keep or u not in role_holders]  # người được ủy quyền vẫn nhận
    if not users and doc.docstatus == 0:
        frappe.throw(_("Chưa có người dùng Kế toán trưởng để giao ký"))
    from frappe.desk.form.assign_to import add as _assign
    open_ = set(frappe.get_all("ToDo", filters={"reference_type": doc.doctype, "reference_name": doc.name, "status": "Open"},
                               pluck="allocated_to"))
    new = [u for u in users if u not in open_]
    if new and doc.docstatus == 0:
        _assign({"doctype": doc.doctype, "name": doc.name, "assign_to": new,
                 "description": _("Ký chốt biên bản đối chiếu công nợ {0} — {1}").format(doc.name, doc.supplier_name or doc.supplier)})
    doc.add_comment("Info", _("{0} chuyển Kế toán trưởng ký chốt").format(frappe.utils.get_fullname(frappe.session.user)))
    return {"assigned": users, "approval_status": started or doc.get("approval_status")}


def _close_sign_todos(doc):
    """UX-R5-G3-02: biên bản đã chốt / đã hủy — đóng việc "Ký chốt" đã giao cho Kế toán trưởng."""
    for t in frappe.get_all("ToDo", filters={"reference_type": doc.doctype, "reference_name": doc.name, "status": "Open"},
                            pluck="name"):
        frappe.db.set_value("ToDo", t, "status", "Closed" if doc.docstatus == 1 else "Cancelled", update_modified=False)


def on_submit(doc):
    doc.db_set({"status": "Đã chốt", "confirm_token": None})
    _close_sign_todos(doc)  # UX-R5-G3-02
    if doc.amended_from:
        frappe.db.set_value("SC Supplier Reconciliation", doc.amended_from, "status", "Đã thay thế", update_modified=False)
    relink_next(doc)  # UX-R11-G3-02


def on_cancel(doc):
    doc.db_set("status", "Đã hủy")
    _close_sign_todos(doc)  # UX-R5-G3-02
    relink_next(doc)  # UX-R11-G3-02


# ---------------------------------------------------------------------------
# Lập hàng loạt, gửi NCC, NCC xác nhận
# ---------------------------------------------------------------------------
@frappe.whitelist(methods=["POST"])
def create_batch(from_date, to_date):
    """(1) Biên bản nháp cho mọi NCC có phát sinh trong kỳ hoặc còn số dư."""
    if not frappe.has_permission("SC Supplier Reconciliation", "create"):
        frappe.throw(_("Không có quyền"), frappe.PermissionError)
    acc = _payable()
    sups = [r[0] for r in frappe.db.sql("""SELECT party FROM `tabSC GL Entry` WHERE account = %s AND is_cancelled = 0
        AND party_type = 'SC Supplier' AND IFNULL(party, '') != '' AND posting_date <= %s
        GROUP BY party HAVING SUM(CASE WHEN posting_date >= %s THEN 1 ELSE 0 END) > 0 OR ABS(SUM(credit - debit)) > 0.5""",
                                        (acc, to_date, from_date))]
    made, skipped = [], []
    for s in sups:
        if frappe.db.exists("SC Supplier Reconciliation", {"supplier": s, "docstatus": ["<", 2],
                                                           "from_date": ["<=", to_date], "to_date": [">=", from_date]}):
            skipped.append(s)
            continue
        d = frappe.get_doc({"doctype": "SC Supplier Reconciliation", "supplier": s, "from_date": from_date, "to_date": to_date})
        d.insert()
        made.append(d.name)
    return {"created": made, "skipped": skipped}


def confirm_url(token):
    return get_url(f"/supplycore/recon-confirm/{token}")


def send_to_supplier(doc):
    """(2) Email PF-11 kèm link xác nhận; gửi lại sinh token mới."""
    if doc.docstatus != 0:
        frappe.throw(_("Biên bản đã chốt"))
    from supplycore.utils.po_dispatch import recipients
    to = recipients(doc.supplier)
    if not to:
        frappe.throw(_("NCC {0} chưa có email").format(doc.supplier))
    token = secrets.token_urlsafe(24)
    expires = add_to_date(now_datetime(), days=TOKEN_DAYS)
    doc.db_set({"confirm_token": token, "confirm_token_expires": expires, "sent_at": now(),
                "status": doc.status if doc.supplier_confirm_source else "Đã gửi NCC"})
    fmt = _vnd  # UX-R4-G3-06
    msg = f"""<p>Kính gửi {frappe.utils.escape_html(doc.supplier_name or doc.supplier)},</p>
        <p>Bệnh viện gửi biên bản đối chiếu công nợ <b>{doc.name}</b> kỳ {getdate(doc.from_date).strftime('%d/%m/%Y')} –
        {getdate(doc.to_date).strftime('%d/%m/%Y')}: số dư cuối kỳ bệnh viện còn phải trả <b>{fmt(doc.closing)}</b>.</p>
        <p>Vui lòng xác nhận hoặc nhập số liệu của quý công ty tại: <a href="{confirm_url(token)}">{confirm_url(token)}</a>
        (hiệu lực đến {expires.strftime('%d/%m/%Y')}, không cần tài khoản).</p>"""
    attachments = [{"print_format_attachment": 1, "doctype": doc.doctype, "name": doc.name,
                    "print_format": "PF-11 Biên bản đối chiếu công nợ", "print_letterhead": 0}]
    try:
        frappe.sendmail(recipients=to, subject=_("[Đối chiếu công nợ] {0}").format(doc.name), message=msg, attachments=attachments,
                        reference_doctype=doc.doctype, reference_name=doc.name, delayed=True)
    except frappe.OutgoingEmailError:
        # Chưa có tài khoản email gửi đi: vẫn cấp link để KT gửi NCC qua kênh khác
        frappe.msgprint(_("Chưa cấu hình email gửi đi. Gửi link này cho NCC: {0}").format(confirm_url(token)), indicator="orange")
        return {"sent_to": None, "url": confirm_url(token)}
    return {"sent_to": ", ".join(to), "url": confirm_url(token)}


def apply_supplier_balance(doc, supplier_closing, source, note=None):
    """(3) Ghi số dư NCC xác nhận (link / bản ký scan / điện thoại)."""
    if doc.docstatus != 0:
        frappe.throw(_("Biên bản đã chốt"))
    doc.supplier_closing = flt(supplier_closing)
    doc.supplier_confirm_source = source
    doc.supplier_confirmed_on = now()
    doc.supplier_note = (note or "")[:1000] or doc.supplier_note
    doc.flags.sc_system_write = True  # UX-V31-D17-01: hàm nghiệp vụ được ghi nguồn / ngày xác nhận
    doc.save(ignore_permissions=source == "NCC qua link")
    if abs(flt(doc.difference)) > 0.5:
        owner = doc.owner if doc.owner not in ("Administrator", "Guest") else None
        frappe.get_doc({"doctype": "SC Alert", "alert_type": "supplier_recon_diff", "severity": "Warning", "alert_date": now(),
                        "reference_doctype": doc.doctype, "reference_name": doc.name, "assigned_to": owner,
                        "title": _("NCC {0} báo số dư khác {1}").format(doc.supplier_name or doc.supplier,
                                                                       frappe.utils.fmt_money(flt(doc.difference), precision=0) + " ₫")[:140]
                        }).insert(ignore_permissions=True)
    return doc.status


def recon_by_token(token):
    if not token or len(token) < 20:
        return None
    name = frappe.db.get_value("SC Supplier Reconciliation", {"confirm_token": token, "docstatus": 0}, "name")
    if not name:
        return None
    doc = frappe.get_doc("SC Supplier Reconciliation", name)
    if doc.confirm_token_expires and get_datetime(doc.confirm_token_expires) < now_datetime():
        return None
    return doc


def rate_limited(token):
    r = frappe.cache()
    key = r.make_key(f"supplycore:recon_confirm:{token[:40]}")
    n = r.incr(key)
    if n == 1:
        r.expire(key, 3600)
    return n > RATE_LIMIT


@frappe.whitelist(allow_guest=True, methods=["POST"])
def supplier_confirm(token, agree, supplier_closing=None, note=None):
    if rate_limited(token or ""):
        frappe.throw(_("Quá số lần truy cập, thử lại sau"), frappe.RateLimitExceededError)
    doc = recon_by_token(token)
    if not doc:
        frappe.throw(_("Link xác nhận đã hết hiệu lực. Vui lòng liên hệ bệnh viện để được gửi lại."))
    agree = str(agree) in ("1", "true", "True")
    if not agree and supplier_closing in (None, ""):
        frappe.throw(_("Nhập số dư theo sổ sách của quý công ty"))
    frappe.flags.ignore_permissions = True
    return apply_supplier_balance(doc, doc.closing if agree else flt(supplier_closing), "NCC qua link", note)


# ---------------------------------------------------------------------------
# R-09 Thực hiện hợp đồng theo giá trị
# ---------------------------------------------------------------------------
@frappe.whitelist()
def contract_value_execution(supplier=None):
    """Giá trị HĐ, đã nhận, đã hóa đơn, đã thanh toán, còn lại (theo dòng PO gắn hợp đồng)."""
    if not frappe.has_permission("Framework Contract", "read"):
        frappe.throw(_("Không có quyền"), frappe.PermissionError)
    cond, args = "fc.docstatus = 1", {}
    if supplier:
        cond += " AND fc.supplier = %(s)s"
        args["s"] = supplier
    from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import line_vat_rate_sql
    _lv = line_vat_rate_sql()  # UX-R9-G3-02: thuế suất theo dòng với hóa đơn nhiều thuế suất
    # UX-R13-G3-01: "đã thanh toán" = tổng − còn nợ của hóa đơn (gồm cả phần cấn giấy báo nợ), không chỉ tiền chi
    rows = frappe.db.sql(f"""SELECT fc.name framework_contract, fc.contract_number, fc.supplier, fc.supplier_name, fc.valid_to,
            fc.status, fc.total_value, IFNULL(fc.amendment_added_value, 0) amendment_added_value, IFNULL(fc.sc_advance_paid, 0) - IFNULL(fc.sc_advance_deducted, 0) advance_open,
            (SELECT COALESCE(SUM(pri.amount), 0) FROM `tabSC Purchase Receipt Item` pri
               JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent AND pr.docstatus = 1 AND IFNULL(pr.is_return, 0) = 0
               JOIN `tabSC Purchase Order Item` poi ON poi.name = pri.po_item_ref WHERE poi.sc_framework_contract = fc.name) received,
            (SELECT COALESCE(SUM(pii.amount * (1 + {_lv} / 100)), 0) FROM `tabSC PI Item` pii
               JOIN `tabSC Purchase Invoice` pi ON pi.name = pii.parent AND pi.docstatus = 1
               JOIN `tabSC Purchase Order Item` poi ON poi.name = pii.po_item_ref WHERE poi.sc_framework_contract = fc.name) invoiced,
            (SELECT COALESCE(SUM(pii.amount * (1 + {_lv} / 100) * (pi.grand_total - IFNULL(pi.outstanding_amount, 0)) / NULLIF(pi.grand_total, 0)), 0)
               FROM `tabSC PI Item` pii JOIN `tabSC Purchase Invoice` pi ON pi.name = pii.parent AND pi.docstatus = 1
               JOIN `tabSC Purchase Order Item` poi ON poi.name = pii.po_item_ref WHERE poi.sc_framework_contract = fc.name) paid
        FROM `tabFramework Contract` fc WHERE {cond} ORDER BY fc.valid_to, fc.name""", args, as_dict=True)
    from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import round_vnd
    for r in rows:
        # HDND-XS-12: phân bổ theo tỷ lệ cho phần lẻ — số tiền hiển thị làm tròn đồng (nửa lên, như hóa đơn)
        for k in ("total_value", "amendment_added_value", "received", "invoiced", "paid", "advance_open"):
            r[k] = round_vnd(r.get(k))
        # FC-OPT-ADD: hàng nhận gồm cả dòng thêm theo phụ lục → so với giá trị gốc + bổ sung
        full = flt(r.total_value) + flt(r.amendment_added_value)
        r.remaining = full - flt(r.received)
        r.received_pct = round(100 * flt(r.received) / full, 1) if full else 0
        r.unpaid = flt(r.invoiced) - flt(r.paid)
    return rows



def open_invoices(supplier, upto):
    """UX-V14-06 (PF-11): hóa đơn còn nợ tại ngày cuối kỳ — kèm biên bản để hai bên dò từng hóa đơn."""
    return frappe.db.sql("""SELECT name, supplier_invoice_no, invoice_date, due_date, grand_total, outstanding_amount
        FROM `tabSC Purchase Invoice` WHERE supplier = %s AND docstatus = 1 AND invoice_date <= %s AND outstanding_amount > 0.5
        ORDER BY invoice_date, name""", (supplier, upto), as_dict=True)
