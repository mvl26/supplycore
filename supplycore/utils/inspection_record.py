"""F21 — Biên bản kiểm nhập theo hội đồng (SC Receiving Inspection Record)."""

import json

import frappe
from frappe import _
from frappe.utils import cint, date_diff, flt, getdate, now, nowdate

from supplycore.utils import settings
from supplycore.utils import batch_status as bs

PASS, COND, FAIL = "Đạt", "Đạt có điều kiện", "Không đạt"
DRAFT, WAITING, SIGNED, CANCELLED = "Nháp", "Chờ xác nhận hội đồng", "Đã ký", "Hủy"
CHAIR = "Chủ tịch"
MANAGER_ROLES = {"SupplyCore Manager", "System Manager"}


def council_mode():
    return cint(settings.get("council_inspection") if settings.get("council_inspection") is not None else 1)


def min_members():
    return max(cint(settings.get("min_inspection_members")) or 3, 1) if council_mode() else 1


def active_record_for(pr, exclude=None):
    """BR04: biên bản còn hiệu lực (nháp hoặc đã ký) chứa phiếu nhận."""
    rows = frappe.get_all("SC Inspection Record Receipt", filters={"purchase_receipt": pr, "parenttype": "SC Receiving Inspection Record"},
                          pluck="parent")
    for name in rows:
        if name != exclude and frappe.db.get_value("SC Receiving Inspection Record", name, "docstatus") in (0, 1):
            return name
    return None


# ---------------------------------------------------------------------------
# Lập biên bản
# ---------------------------------------------------------------------------
@frappe.whitelist()
def make_from_receipts(receipts):
    """Luồng (1)(2): từ các phiếu nhận cùng NCC đang chờ kiểm nhập → biên bản nháp, hội đồng gợi ý, dòng kết quả."""
    if isinstance(receipts, str):
        receipts = json.loads(receipts) if receipts.strip().startswith("[") else [receipts]
    if not receipts:
        frappe.throw(_("Chọn ít nhất một phiếu nhận"))
    prs = [frappe.get_doc("SC Purchase Receipt", r) for r in receipts]
    from supplycore.utils.council import suggest
    wh = bs.main_store(prs[0].to_warehouse)
    c = suggest("Kiểm nhập", wh, nowdate())
    if not c:
        frappe.throw(_("Chưa có hội đồng kiểm nhập hiệu lực cho kho {0}").format(wh), title=_("Thiếu hội đồng (F05)"))
    doc = frappe.get_doc({"doctype": "SC Receiving Inspection Record", "inspection_date": nowdate(), "supplier": prs[0].supplier,
                          "council": c["name"], "receipts": [{"purchase_receipt": p.name} for p in prs],
                          "members": [{"member": m["user"], "position": m["position"], "role_in_council": m["council_role"]}
                                      for m in c["members"]]})
    doc.insert()
    return doc.name


def _receipt_rows(pr):
    for r in pr.items:
        yield r


def _current_wh(r, pr):
    """Kho đang chứa phần hàng của dòng: kho Chờ kiểm nhập nếu có tồn ở đó, ngược lại kho nhập."""
    wh = r.warehouse or pr.to_warehouse
    pending = bs.temp_warehouse(wh, bs.PENDING)
    if r.batch_no and pending:
        if any(s.warehouse == pending for s in bs.stock_by_wh(r.batch_no)):
            return pending
    return frappe.db.get_value("SC Stock Ledger Entry", {"voucher_type": "SC Purchase Receipt", "voucher_no": pr.name,
                                                        "voucher_detail_no": r.name, "is_cancelled": 0}, "warehouse") or wh


def sync_items(doc):
    names = [r.purchase_receipt for r in doc.receipts]
    doc.items = [i for i in doc.items if i.purchase_receipt in names]
    have = {i.receipt_item for i in doc.items}
    from supplycore.utils.item_master import stock_qty
    for name in names:
        pr = frappe.get_doc("SC Purchase Receipt", name)
        for r in pr.items:
            if r.name in have:
                continue
            qi = frappe.db.get_value("SC Quality Inspection", {"purchase_receipt": pr.name, "batch": r.batch_no}) if r.batch_no else None
            row = {"purchase_receipt": pr.name, "receipt_item": r.name, "item": r.item, "batch_no": r.batch_no,
                   "expiry_date": r.expiry_date, "warehouse": _current_wh(r, pr),
                   "uom": frappe.db.get_value("SC Item", r.item, "uom"), "qty_received": stock_qty(r),
                   "qty_accepted": stock_qty(r),  # UX-V26-05: mặc định đạt đủ
                   # UX-V28-06: hạn dùng đủ thì mặc định Đạt; hạn ngắn để người kiểm chọn (có điều kiện)
                   "result": PASS if (not r.expiry_date or date_diff(r.expiry_date, nowdate())
                                      >= settings.min_shelf_life_days()) else None,
                   "quality_inspection": qi, "check_packaging": 1, "check_label_vn": 1, "check_quality": 1}
            # UX-V95-01: điền sẵn theo kết luận KCS (trước đây luôn Đạt — lô KCS Không đạt lọt vào kho khả dụng nếu ký luôn)
            if qi:
                st, why = frappe.db.get_value("SC Quality Inspection", qi, ["overall_status", "failure_reason"]) or (None, None)
                if st == "Rejected":
                    reason = _reason_from_qi(why)
                    # UX-V96-02: điền sẵn Lý do (bắt buộc khi có SL không đạt) — người lập sửa lại nếu cần
                    row.update({"result": FAIL, "qty_accepted": 0, "qty_rejected": stock_qty(r), "check_quality": 0, "reject_reason": reason,
                                "note": _("KCS {0} kết luận Không đạt{1}").format(qi, (": " + why) if why else "")})
                elif st == "Conditional":
                    row.update({"result": COND, "conditional_reason": why or _("Theo phiếu KCS {0}").format(qi)})
            doc.append("items", row)


def _reason_from_qi(why):
    w = (why or "").lower()
    return ("Hư hỏng" if "hỏng" in w or "rách" in w or "vỡ" in w else "Sai quy cách" if "quy cách" in w
            else "Hạn dùng ngắn" if "hạn" in w else "Thiếu chứng từ" if "chứng từ" in w else "Khác")


def _docs_ok(pr_name, batch):
    for c in frappe.get_all("SC Receipt Doc Checklist", filters={"parent": pr_name, "parenttype": "SC Purchase Receipt", "received": 0},
                            fields=["batch_no"]):
        if not c.batch_no or (batch and batch in [b.strip() for b in c.batch_no.split(",")]):
            return 0
    return 1


# ---------------------------------------------------------------------------
# Kiểm tra
# ---------------------------------------------------------------------------
def validate(doc):
    if getdate(doc.inspection_date) > getdate(nowdate()):
        frappe.throw(_("Ngày kiểm nhập không được sau hôm nay"))
    # UX-V95-01: dòng ghi Đạt trong khi KCS kết luận Không đạt → báo rõ (hội đồng vẫn được quyết khác, nhưng phải thấy)
    clash, tag = [], _("⚠ Lệch KCS: biên bản ghi Đạt, phiếu KCS kết luận Không đạt.")
    for i in doc.items:
        if i.result == PASS and not flt(i.qty_rejected) and i.reject_reason:
            i.reject_reason = None  # UX-V97-02: dòng Đạt không giữ lý do không đạt cũ
        if flt(i.qty_rejected) and not i.reject_reason and i.quality_inspection:  # UX-V98-04: đổi lại Không đạt → điền lại theo KCS
            st, why = frappe.db.get_value("SC Quality Inspection", i.quality_inspection, ["overall_status", "failure_reason"]) or (None, None)
            if st == "Rejected":
                i.reject_reason = _reason_from_qi(why)
        bad = bool(i.quality_inspection and i.result == PASS
                   and frappe.db.get_value("SC Quality Inspection", i.quality_inspection, "overall_status") == "Rejected")
        note = (i.note or "").replace(tag, "").strip()
        i.note = (tag + (" " + note if note else "")) if bad else note  # UX-V97-01: dấu lệch nằm cố định trên dòng
        if bad:
            clash.append(str(i.idx))
    if clash and doc.status in (None, "", "Nháp") and frappe.session.user in (doc.owner, "Administrator"):  # UX-V101-03
        frappe.msgprint(_("Dòng {0}: biên bản ghi Đạt nhưng phiếu KCS kết luận Không đạt — kiểm lại trước khi gửi hội đồng.").format(", ".join(clash)),
                        indicator="orange", alert=True)
    seen = set()
    for r in doc.receipts:
        if r.purchase_receipt in seen:
            frappe.throw(_("Phiếu nhận {0} trùng").format(r.purchase_receipt))
        seen.add(r.purchase_receipt)
        pr = frappe.db.get_value("SC Purchase Receipt", r.purchase_receipt,
                                 ["supplier", "docstatus", "is_return", "posting_date", "to_warehouse"], as_dict=True)
        if not pr or pr.docstatus != 1 or pr.is_return:
            frappe.throw(_("{0} phải là phiếu nhận đã nhập kho").format(r.purchase_receipt))
        if pr.supplier != doc.supplier:
            frappe.throw(_("Các phiếu nhận phải cùng nhà cung cấp ({0})").format(r.purchase_receipt))
        if getdate(doc.inspection_date) < getdate(pr.posting_date):
            frappe.throw(_("Ngày kiểm nhập trước ngày nhận của {0}").format(r.purchase_receipt))
        other = active_record_for(r.purchase_receipt, exclude=doc.name)
        if other and other != doc.amended_from:
            frappe.throw(_("Phiếu nhận {0} đã thuộc biên bản {1} (F21-BR04)").format(r.purchase_receipt, other))
    from supplycore.utils.council import assert_council_valid
    wh = bs.main_store(frappe.db.get_value("SC Purchase Receipt", doc.receipts[0].purchase_receipt, "to_warehouse")) if doc.receipts else None
    assert_council_valid(doc.council, "Kiểm nhập", wh, doc.inspection_date)
    before = None if doc.is_new() else doc.get_doc_before_save()
    if doc.docstatus == 0 and before and before.council != doc.council:
        load_council_members(doc)  # UX-S01: đổi hội đồng → nạp lại thành viên
    _validate_members(doc)
    sync_items(doc)
    _validate_items(doc)
    _lock_when_waiting(doc, before)
    doc.conclusion = conclusion(doc)
    if doc.docstatus == 0 and doc.status not in (DRAFT, WAITING):
        doc.status = DRAFT


def _content_key(d):
    items = [(i.receipt_item, flt(i.qty_accepted), flt(i.qty_rejected), i.result or "", i.reject_reason or "") for i in d.items]
    return items, sorted(m.member for m in d.members), d.council


def _lock_when_waiting(doc, before):
    """UX-V28-04: đã gửi hội đồng thì khóa kết quả và thành phần; muốn sửa bấm "Rút lại để sửa" (xác nhận cũ mất hiệu lực)."""
    if doc.docstatus != 0 or not before or before.status != WAITING or doc.flags.sc_council_action:
        return
    if _content_key(before) != _content_key(doc):
        frappe.throw(_("Biên bản đã gửi hội đồng xác nhận — kết quả và thành viên đã khóa. Bấm \"Rút lại để sửa\" "
                       "(các xác nhận đã có sẽ mất hiệu lực, gửi lại hội đồng sau khi sửa)."), title=_("Đã gửi hội đồng"))


@frappe.whitelist()
def withdraw(name):
    """UX-V28-04: rút biên bản đang chờ hội đồng về Nháp để sửa; xóa các xác nhận và việc cần làm của thành viên."""
    doc = frappe.get_doc("SC Receiving Inspection Record", name)
    doc.check_permission("write")
    if doc.docstatus != 0 or doc.status != WAITING:
        frappe.throw(_("Chỉ rút lại biên bản đang chờ hội đồng xác nhận"))
    if frappe.session.user not in (doc.owner, "Administrator") and "System Manager" not in frappe.get_roles():
        frappe.throw(_("Chỉ người lập biên bản được rút lại"), frappe.PermissionError)
    for m in doc.members:
        m.confirmed, m.confirmed_on, m.dissent, m.opinion = 0, None, 0, None
    doc.status = DRAFT
    doc.flags.sc_council_action = True
    doc.save()
    for t in frappe.get_all("ToDo", filters={"reference_type": doc.doctype, "reference_name": doc.name, "status": "Open"},
                            pluck="name"):
        frappe.db.set_value("ToDo", t, "status", "Cancelled")
    doc.add_comment("Comment", _("Người lập rút biên bản về Nháp để sửa — các xác nhận trước không còn hiệu lực"))
    return doc.status


def on_trash(doc, method=None):
    # UX-V28-04: không xóa biên bản đang chờ hội đồng / đã có xác nhận
    # UX-V80-04: biên bản đã hủy là hồ sơ có ý kiến hội đồng — giữ lại, không xóa (câu báo cũ chỉ sai sang "Rút lại để sửa")
    if doc.docstatus == 2:
        frappe.throw(_("Biên bản kiểm nhập đã hủy được giữ lại làm hồ sơ (có ý kiến hội đồng) — không xóa. "
                       "Biên bản đã hủy không còn hiệu lực với phiếu nhập."), title=_("Không xóa biên bản đã hủy"))
    if doc.status == WAITING or any(m.confirmed for m in doc.members):
        frappe.throw(_("Biên bản đã gửi hội đồng hoặc đã có thành viên xác nhận — bấm \"Rút lại để sửa\" trước khi xóa."),
                     title=_("Đã gửi hội đồng"))


def load_council_members(doc):
    """UX-S01: thành viên tham dự theo hội đồng hiện tại; ai vẫn còn trong hội đồng mới giữ nguyên xác nhận / ý kiến."""
    old = {m.member: m for m in doc.members}
    rows = []
    for cm in frappe.get_doc("SC Council", doc.council).members:
        o = old.get(cm.user)
        row = {"member": cm.user, "full_name": cm.full_name, "position": cm.position, "role_in_council": cm.council_role}
        if o and o.confirmed:
            row.update({"confirmed": 1, "confirmed_on": o.confirmed_on, "dissent": o.dissent, "opinion": o.opinion})
        rows.append(row)
    doc.set("members", rows)


@frappe.whitelist()
def switch_to_current_council(name):
    """UX-S01: biên bản nháp đang trỏ hội đồng đã bị thay thế → chuyển sang hội đồng mới, nạp lại thành viên."""
    from supplycore.utils.council import current_of
    doc = frappe.get_doc("SC Receiving Inspection Record", name)
    doc.check_permission("write")
    if doc.docstatus != 0:
        frappe.throw(_("Biên bản đã ký hoặc đã hủy"))
    new = current_of(doc.council)
    if not new:
        frappe.throw(_("Hội đồng {0} chưa bị thay thế").format(doc.council))
    doc.council = new
    doc.flags.sc_council_action = True
    doc.save()
    return new


def _validate_members(doc):
    council_users = {m.user: m for m in frappe.get_doc("SC Council", doc.council).members}
    attending = [m.member for m in doc.members]
    if len(set(attending)) != len(attending):
        frappe.throw(_("Thành viên trùng"))
    for m in doc.members:
        if m.member not in council_users:
            frappe.throw(_("{0} không thuộc hội đồng {1}").format(m.member, doc.council))
        cm = council_users[m.member]
        m.position = m.position or cm.position
        m.role_in_council = m.role_in_council or cm.council_role
        if m.substitute_for:  # E1: dự khuyết thay thành viên vắng
            if m.substitute_for not in council_users or m.substitute_for in attending:
                frappe.throw(_("{0} chỉ thay được thành viên hội đồng vắng mặt").format(m.member))
            if council_users[m.substitute_for].council_role == CHAIR:
                m.role_in_council = CHAIR
    if council_mode() and not any(m.role_in_council == CHAIR for m in doc.members):
        frappe.throw(_("Biên bản phải có Chủ tịch hội đồng (hoặc người thay)"))


def _validate_items(doc):
    min_days = settings.min_shelf_life_days()
    for i in doc.items:
        i.check_expiry_min = 1 if not i.expiry_date else int(date_diff(i.expiry_date, doc.inspection_date) >= min_days)
        i.check_docs = _docs_ok(i.purchase_receipt, i.batch_no)
        if not i.result:
            continue
        if i.result == FAIL and flt(i.qty_accepted) == flt(i.qty_received) and not flt(i.qty_rejected):
            i.qty_accepted = 0  # UX-V26-05: SL đạt mặc định = SL nhận; chọn Không đạt cả dòng thì chuyển hết sang không đạt
        if i.result == FAIL and not flt(i.qty_accepted) and not flt(i.qty_rejected):
            i.qty_rejected = i.qty_received
        if i.result in (PASS, COND) and not flt(i.qty_accepted) and not flt(i.qty_rejected):
            i.qty_accepted = i.qty_received
        # UX-V26-05: nhập SL đạt thì Không đạt tự tính = SL nhận − SL đạt (và ngược lại)
        if flt(i.qty_accepted) and not flt(i.qty_rejected) and flt(i.qty_accepted) < flt(i.qty_received):
            i.qty_rejected = flt(i.qty_received) - flt(i.qty_accepted)
        elif flt(i.qty_rejected) and not flt(i.qty_accepted) and i.result != FAIL and flt(i.qty_rejected) < flt(i.qty_received):
            i.qty_accepted = flt(i.qty_received) - flt(i.qty_rejected)
        if i.result == FAIL and flt(i.qty_accepted):
            frappe.throw(_("Dòng {0}: Không đạt thì SL đạt = 0").format(i.idx))
        if i.result in (PASS, COND) and not flt(i.qty_accepted):  # HDND-C-03: kết luận Đạt mà không có hàng đạt
            frappe.throw(_("Dòng {0}: kết luận \"{1}\" nhưng SL đạt = 0 (SL không đạt {2}). Sửa SL đạt và SL không đạt theo "
                           "kết quả hội đồng, hoặc chọn kết luận \"Không đạt\".").format(i.idx, i.result, bs._fq(i.qty_rejected)),
                         title=_("Kết luận không khớp số lượng"))
        if abs(flt(i.qty_accepted) + flt(i.qty_rejected) - flt(i.qty_received)) > 1e-6:  # E3
            frappe.throw(_("Dòng {0}: SL đạt + không đạt phải bằng SL nhận ({1:g})").format(i.idx, flt(i.qty_received)),
                         title=_("F21-E3"))
        if flt(i.qty_rejected) and not i.reject_reason:
            frappe.throw(_("Dòng {0}: chọn Lý do không đạt (bấm ▸ ở đầu dòng để mở phần chi tiết)").format(i.idx))
        if i.result == PASS and not i.check_expiry_min and flt(i.qty_accepted):  # AC03
            frappe.throw(_("Dòng {0}: hạn dùng còn dưới {1} ngày. Chọn \"Đạt có điều kiện\", ghi lý do và xin Trưởng phòng VT duyệt "
                           "(F21-E4)").format(i.idx, min_days), title=_("Hạn dùng ngắn"))
        if i.result == COND and not (i.conditional_reason or "").strip():
            frappe.throw(_("Dòng {0}: ghi lý do chấp nhận có điều kiện").format(i.idx))
        if i.result != COND:
            i.conditional_approved_by = None


def conclusion(doc):
    acc = sum(flt(i.qty_accepted) for i in doc.items if i.result)
    rej = sum(flt(i.qty_rejected) for i in doc.items if i.result)
    if not acc and not rej:
        return None
    return PASS if not rej else (FAIL if not acc else "Đạt một phần")


def before_submit(doc):
    missing = [str(i.idx) for i in doc.items if not i.result]
    if missing:  # BR02
        frappe.throw(_("Dòng {0} chưa có kết quả").format(", ".join(missing)), title=_("F21-BR02"))
    unapproved = [str(i.idx) for i in doc.items if i.result == COND and not i.conditional_approved_by]
    if unapproved:
        frappe.throw(_("Dòng {0} đạt có điều kiện chưa được Trưởng phòng VT duyệt").format(", ".join(unapproved)))
    confirmed = [m for m in doc.members if m.confirmed]
    need = min_members()
    if len(confirmed) < need:  # AC01
        frappe.throw(_missing_msg(doc, len(confirmed), need), title=_("Chưa đủ thành viên hội đồng"))
    if council_mode():
        if not any(m.confirmed and m.role_in_council == CHAIR for m in doc.members):
            frappe.throw(_("Chủ tịch hội đồng chưa xác nhận"))
        if {m.member for m in confirmed} == {doc.owner}:  # BR01
            frappe.throw(_("Người lập không thể là người duy nhất xác nhận (F21-BR01)"))
    doc.status = SIGNED


def _who(m):
    return "{0} ({1})".format(m.full_name or m.member, m.role_in_council or _("thành viên"))


def _missing_msg(doc, have, need):
    """UX-T01: nói rõ còn thiếu ai — trước đây chỉ "Mới 2/3 thành viên xác nhận"."""
    waiting = [_who(m) for m in doc.members if not m.confirmed and m.role_in_council != CHAIR]
    chair = next((m for m in doc.members if not m.confirmed and m.role_in_council == CHAIR), None)
    msg = _("Mới {0}/{1} thành viên xác nhận.").format(have, need)
    if waiting:
        msg += " " + _("Còn chờ: {0}.").format(", ".join(waiting))
    if chair:  # UX-V28-03: nêu cả Chủ tịch — xác nhận sau cùng bằng nút "Xác nhận và ký biên bản"
        msg += " " + _("Sau cùng Chủ tịch {0} bấm \"Xác nhận và ký biên bản\" (nút hiện khi các thành viên khác đã xác nhận).").format(
            chair.full_name or chair.member)
    return msg


# ---------------------------------------------------------------------------
# Hành động
# ---------------------------------------------------------------------------
@frappe.whitelist()
def send_for_confirmation(name):
    doc = frappe.get_doc("SC Receiving Inspection Record", name)
    doc.check_permission("write")
    missing = [str(i.idx) for i in doc.items if not i.result]
    if missing:
        frappe.throw(_("Nhập kết quả cho dòng {0} trước khi gửi hội đồng").format(", ".join(missing)))
    doc.status = WAITING
    doc.save()
    if any((i.note or "").startswith("⚠ Lệch KCS") for i in doc.items):  # UX-V97-01
        frappe.msgprint(_("Đã gửi hội đồng. Lưu ý: có dòng ghi Đạt trái với kết luận Không đạt của KCS — hội đồng xem ghi chú dòng."),
                        indicator="orange", title=_("Lệch kết luận KCS"))
    for m in doc.members:  # (4) ToDo cho từng thành viên
        if not m.confirmed and not frappe.db.exists("ToDo", {"reference_type": doc.doctype, "reference_name": doc.name,
                                                             "allocated_to": m.member, "status": "Open"}):
            frappe.get_doc({"doctype": "ToDo", "allocated_to": m.member, "reference_type": doc.doctype, "reference_name": doc.name,
                            "description": _("Xác nhận biên bản kiểm nhập {0} ({1})").format(doc.name, doc.supplier_name),
                            "date": nowdate(), "priority": "High"}).insert(ignore_permissions=True)
    return doc.status


@frappe.whitelist()
def confirm(name, opinion=None, dissent=0):
    """(4)(5): thành viên xác nhận, có thể bảo lưu ý kiến (E2). Chủ tịch xác nhận cuối → biên bản được ký (submit)."""
    doc = frappe.get_doc("SC Receiving Inspection Record", name)
    if doc.docstatus != 0:
        frappe.throw(_("Biên bản đã ký hoặc đã hủy"))
    row = next((m for m in doc.members if m.member == frappe.session.user), None)
    if not row:
        frappe.throw(_("Anh/chị không có tên trong thành phần tham dự"), frappe.PermissionError)
    if doc.status != WAITING and council_mode():
        frappe.throw(_("Biên bản chưa gửi hội đồng xác nhận"))
    if row.role_in_council == CHAIR and council_mode():
        # UX-T01: Chủ tịch xác nhận = ký biên bản → phải sau cùng; báo trước khi ghi, nêu tên người còn thiếu
        others = sum(1 for m in doc.members if m.confirmed and m.name != row.name)
        if others + 1 < min_members():
            frappe.throw(_("Chủ tịch hội đồng xác nhận sau cùng (xác nhận của Chủ tịch là ký biên bản). ")
                         + _missing_msg(doc, others, min_members()), title=_("Chưa đủ thành viên hội đồng"))
    doc.flags.sc_council_action = True
    row.confirmed, row.confirmed_on = 1, now()
    row.opinion = (opinion or "").strip() or None
    from supplycore.api.test_mode import impersonator
    if impersonator():  # môi trường thử: ghi rõ xác nhận do Administrator thao tác thay
        doc.add_comment("Comment", _("{0} thao tác thay cho {1}: xác nhận biên bản").format(impersonator(), frappe.session.user))
    row.dissent = 1 if str(dissent).strip().lower() in ("1", "true", "bảo lưu ý kiến") else 0
    if row.dissent and not row.opinion:
        frappe.throw(_("Ghi nội dung ý kiến bảo lưu"))
    doc.flags.ignore_permissions = True
    doc.save()
    frappe.db.set_value("ToDo", {"reference_type": doc.doctype, "reference_name": doc.name, "allocated_to": row.member,
                                 "status": "Open"}, "status", "Closed")
    if row.role_in_council == CHAIR or not council_mode():
        doc.submit()
    return doc.status


@frappe.whitelist()
def approve_conditional(name, row):
    """E4: Trưởng phòng VT duyệt chấp nhận có điều kiện."""
    if not MANAGER_ROLES & set(frappe.get_roles()) and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ Trưởng phòng Vật tư duyệt chấp nhận có điều kiện"), frappe.PermissionError)
    doc = frappe.get_doc("SC Receiving Inspection Record", name)
    r = next((i for i in doc.items if i.name == row), None)
    if not r or r.result != COND:
        frappe.throw(_("Dòng không ở trạng thái Đạt có điều kiện"))
    r.conditional_approved_by = frappe.session.user
    doc.flags.ignore_permissions = True
    doc.save()
    return r.conditional_approved_by


# ---------------------------------------------------------------------------
# Ký xong: chuyển kho, trạng thái lô, trả NCC
# ---------------------------------------------------------------------------
def _move(item, batch, from_wh, to_wh, qty, reason, date):
    if not qty or from_wh == to_wh:
        return None
    if batch:
        return bs.transfer(batch, from_wh, to_wh, qty, reason, date)
    se = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Transfer", "posting_date": date,
                         "from_warehouse": from_wh, "to_warehouse": to_wh, "purpose": _("Kiểm nhập"), "remarks": reason[:500],
                         "items": [{"item": item, "uom": frappe.db.get_value("SC Item", item, "uom"), "qty": qty}]})
    se.flags.sc_status_change = True
    se.flags.ignore_permissions = True
    se.insert()
    se.submit()
    return se.name


def on_submit(doc):
    reason = _("Biên bản kiểm nhập {0}").format(doc.name)
    entries, rejected = [], []
    for i in doc.items:
        store = bs.main_store(i.warehouse)
        quarantine = bs.temp_warehouse(store, bs.QUARANTINE) or i.warehouse
        if flt(i.qty_accepted):
            entries.append(_move(i.item, i.batch_no, i.warehouse, store, flt(i.qty_accepted), reason, nowdate()))
        if flt(i.qty_rejected):
            entries.append(_move(i.item, i.batch_no, i.warehouse, quarantine, flt(i.qty_rejected), reason, nowdate()))
            rejected.append((i, quarantine))
        if i.batch_no:
            qc = "Accepted" if i.result == PASS and not flt(i.qty_rejected) else (
                "Rejected" if i.result == FAIL else "Conditional")
            frappe.db.set_value("SC Batch", i.batch_no, "qc_status", qc)
            if i.result == FAIL:
                bs.set_status(i.batch_no, bs.QUARANTINE, reason)
            else:
                if flt(i.qty_accepted):
                    bs.clear_qc_block(i.batch_no, reason)  # HDND-C-02: gỡ cờ khóa do KCS "Không đạt" trước đó
                bs.refresh(i.batch_no, reason)
    doc.db_set("stock_entries", json.dumps([e for e in entries if e]))
    _sync_qi(doc, signed=True)
    for r in doc.receipts:
        rows = [i for i in doc.items if i.purchase_receipt == r.purchase_receipt]
        acc, rej = sum(flt(i.qty_accepted) for i in rows), sum(flt(i.qty_rejected) for i in rows)
        frappe.db.set_value("SC Purchase Receipt", r.purchase_receipt, {
            "inspection_record": doc.name, "qc_status": "Pass" if not rej else ("Fail" if not acc else "Partial Pass"),
            "officially_received_at": now()})
        frappe.db.sql("""UPDATE `tabSC Receipt Doc Checklist` SET qc_confirmed = 1 WHERE parent = %s AND received = 1""",
                      r.purchase_receipt)
    if rejected:
        _make_return(doc, rejected)
        _notify_purchasing(doc, rejected)


def _make_return(doc, rejected):
    """(6) Phần Không đạt: nháp phiếu trả NCC (phiếu nhận is_return, xuất từ kho Biệt trữ)."""
    first = frappe.get_doc("SC Purchase Receipt", rejected[0][0].purchase_receipt)
    ret = frappe.get_doc({"doctype": "SC Purchase Receipt", "is_return": 1, "supplier": doc.supplier,
                          "purchase_order": first.purchase_order, "return_against": first.name, "posting_date": nowdate(),
                          "to_warehouse": rejected[0][1], "qc_required": 0,
                          "return_reason": "; ".join(sorted({i.reject_reason for i, _q in rejected if i.reject_reason})),
                          "remarks": _("Không đạt theo biên bản kiểm nhập {0}").format(doc.name)})
    for i, q in rejected:
        src = frappe.db.get_value("SC Purchase Receipt Item", i.receipt_item,
                                  ["rate", "conversion_factor", "supplier_batch_no"], as_dict=True) or {}
        rate = flt(src.get("rate")) / (flt(src.get("conversion_factor")) or 1)
        ret.append("items", {"item": i.item, "qty": flt(i.qty_rejected), "uom": i.uom, "rate": rate, "warehouse": q,
                             "batch_no": i.batch_no, "expiry_date": i.expiry_date,  # UX-S02: giữ số lô NCC
                             "supplier_batch_no": src.get("supplier_batch_no")
                             or frappe.db.get_value("SC Batch", i.batch_no, "supplier_batch_no")})
    ret.flags.ignore_permissions = True
    ret.insert()
    # UX-V82-02: phiếu trả nháp thuộc người lập phiếu nhập (thủ kho sửa / xóa được), không thuộc người ký biên bản
    if first.owner and first.owner not in ("Administrator", "Guest"):
        frappe.db.set_value("SC Purchase Receipt", ret.name, "owner", first.owner, update_modified=False)
    doc.db_set("return_receipt", ret.name)


def _notify_purchasing(doc, rejected):
    po = frappe.db.get_value("SC Purchase Receipt", rejected[0][0].purchase_receipt, "purchase_order")
    owner = frappe.db.get_value("SC Purchase Order", po, "owner") if po else None
    users = [owner] if owner and owner != "Administrator" else [
        u for u in frappe.get_all("Has Role", filters={"role": "Purchase Officer", "parenttype": "User"}, pluck="parent", distinct=True)
        if u not in ("Administrator", "Guest")][:3]
    lines = "; ".join(f"{i.item} lô {i.batch_no or '—'}: {flt(i.qty_rejected):g} ({i.reject_reason})" for i, _q in rejected)
    for u in users or [doc.owner]:
        frappe.get_doc({"doctype": "SC Alert", "alert_type": "inspection_rejected", "severity": "Warning", "alert_date": now(),
                        "reference_doctype": doc.doctype, "reference_name": doc.name, "assigned_to": u,
                        "title": _("Hàng không đạt kiểm nhập — {0}").format(doc.supplier_name or doc.supplier)[:140],
                        "message": lines[:1000]}).insert(ignore_permissions=True)


def on_cancel(doc):
    """BR03: hủy để lập biên bản thay thế — đảo phiếu chuyển kho, xóa nháp phiếu trả NCC."""
    for se in reversed(json.loads(doc.stock_entries or "[]")):
        s = frappe.get_doc("SC Stock Entry", se)
        if s.docstatus == 1:
            s.flags.ignore_permissions = True
            s.flags.sc_status_change = True
            s.cancel()
    if doc.return_receipt and frappe.db.get_value("SC Purchase Receipt", doc.return_receipt, "docstatus") == 0:
        frappe.delete_doc("SC Purchase Receipt", doc.return_receipt, ignore_permissions=True, force=1)
    for r in doc.receipts:
        # UX-V81: hủy biên bản → phiếu nhập chưa nhập chính thức
        frappe.db.set_value("SC Purchase Receipt", r.purchase_receipt, {"inspection_record": None, "qc_status": "Pending",
                                                                       "officially_received_at": None})
    for i in doc.items:
        if i.batch_no:
            frappe.db.set_value("SC Batch", i.batch_no, "qc_status", "Pending")
            if frappe.db.get_value("SC Batch", i.batch_no, "sc_batch_status") not in bs.LOCK_STATUSES:
                frappe.db.set_value("SC Batch", i.batch_no, "sc_batch_status", bs.PENDING)
            bs.refresh(i.batch_no, _("Hủy biên bản {0}").format(doc.name))
    _sync_qi(doc, signed=False)
    doc.db_set("status", CANCELLED)


def _sync_qi(doc, signed):
    """UX-V29-02: phiếu kiểm tra QC tự sinh lúc nhập kho theo kết quả biên bản (ký → Đạt / Không đạt; hủy biên bản → chờ)."""
    for i in doc.items:
        flt_ = {"purchase_receipt": i.purchase_receipt}
        if i.batch_no:
            flt_["batch"] = i.batch_no
        st = (("Accepted" if i.result == PASS and not flt(i.qty_rejected) else "Rejected" if i.result == FAIL else "Conditional")
              if signed else "Pending")
        for qi in frappe.get_all("SC Quality Inspection", filters=flt_, fields=["name", "overall_status", "action_taken", "remarks"]):
            want_action = ({"Accepted": "Accept", "Rejected": "Return to Supplier", "Conditional": "Conditional Accept"}.get(st)
                           if signed else "Pending")
            if qi.overall_status == st:
                # UX-V84-01: kết quả KCS đã trùng (vd. KCS lưu Đạt, hội đồng cũng Đạt) → chỉ đồng bộ Hành động
                if want_action and qi.action_taken != want_action:
                    frappe.db.set_value("SC Quality Inspection", qi.name, "action_taken", want_action, update_modified=False)
                continue
            # UX-V82-04: ghi chú hiện trên phiếu (ô Ghi chú), tiếng Việt; hủy biên bản → Hành động về Chờ xử lý
            _vi = {"Pending": "Chờ kiểm", "Accepted": "Đạt", "Rejected": "Không đạt", "Conditional": "Đạt có điều kiện"}
            note = _("[{0}] Kết quả đổi {1} → {2} theo biên bản kiểm nhập {3} ({4}).").format(
                frappe.utils.now()[:16], _vi.get(qi.overall_status, qi.overall_status or "—"), _vi.get(st, st), doc.name,
                _("đã ký") if signed else _("đã hủy"))
            vals = {"overall_status": st, "remarks": ((qi.remarks or "").strip() + "\n" + note).strip()}
            if not signed:
                vals["action_taken"] = "Pending"
            else:  # UX-V83-04: Hành động khớp kết quả hội đồng
                vals["action_taken"] = {"Accepted": "Accept", "Rejected": "Return to Supplier",
                                        "Conditional": "Conditional Accept"}.get(st, qi.action_taken)
            frappe.db.set_value("SC Quality Inspection", qi.name, vals, update_modified=False)



@frappe.whitelist()
def pending_receipts(supplier=None):
    """Phiếu nhận đã nhập kho, chưa có biên bản hiệu lực — để chọn lập biên bản."""
    from supplycore.utils.guards import require, STOCK_REVIEW  # UX-R3-G4-07
    require(STOCK_REVIEW | {"QC Officer", "Pharmacy Officer", "SupplyCore Council Member"}, 'phiếu nhận chờ lập biên bản')
    from supplycore.utils.scope import warehouse_condition
    cond, params = "", {}
    if supplier:
        cond, params = " AND p.supplier = %(s)s", {"s": supplier}
    rows = frappe.db.sql(f"""SELECT p.name, p.posting_date, p.supplier, p.supplier_name, p.to_warehouse, p.total_qty,
            p.sc_doc_complete, DATEDIFF(CURDATE(), p.posting_date) age
        FROM `tabSC Purchase Receipt` p WHERE p.docstatus = 1 AND p.is_return = 0 AND IFNULL(p.inspection_record, '') = ''
        AND p.qc_required = 1{cond}{warehouse_condition('p.to_warehouse')} ORDER BY p.posting_date LIMIT 300""", params, as_dict=True)
    rows = [r for r in rows if not active_record_for(r.name)]
    if rows:  # UX-R4-G1-04: SL theo từng ĐVT ("1.000 Cái + 500 Đôi"), không cộng lẫn
        from supplycore.utils.labels import qty_label
        by = {}
        for q in frappe.db.sql("""SELECT parent, IFNULL(uom, '') uom, SUM(qty) qty FROM `tabSC Purchase Receipt Item`
                WHERE parent IN %s GROUP BY parent, uom ORDER BY parent, uom""", ([r.name for r in rows],), as_dict=True):
            by.setdefault(q.parent, []).append(q)
        for r in rows:
            parts = by.get(r.name) or []
            if len(parts) > 1:
                r.qty_by_uom = " + ".join(f"{qty_label(q.qty)} {q.uom}".strip() for q in parts)
    return rows
