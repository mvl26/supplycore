"""F24 — Hủy vật tư, hóa chất (SC Disposal Request).

Duyệt bằng bộ máy F03 (quy tắc "Hủy vật tư": bậc 1 Trưởng phòng VT thẩm định, bậc 2 GĐ khi > ngưỡng); Đã duyệt thì hội
đồng hủy kiểm tra, ký biên bản; nhập ngày, địa điểm, chứng từ chất thải rồi Submit = Đã hủy: xuất kho Chờ hủy, bút toán
Nợ chi phí hủy / Có hàng tồn kho, lô Đã hủy. Dòng "Trả NCC đổi hàng" (E1, E4) sinh nháp phiếu trả NCC, không ghi chi phí.
"""

import frappe
from supplycore.utils.labels import wh_label  # UX-RT-G3-06
from frappe import _
from frappe.utils import cint, flt, getdate, now, nowdate

from supplycore.utils import settings
from supplycore.utils import batch_status as bs
from supplycore.utils import approval

CHEM_ROLE = "SupplyCore Chemical Safety"
ONSITE, VENDOR, RETURN = "Tiêu hủy tại chỗ", "Thuê đơn vị xử lý", "Trả NCC"
# UX-W02: dòng trả NCC chỉ xong khi phiếu trả NCC ghi sổ (hàng rời kho Chờ hủy)
WAIT_RETURN, RETURNED, DONE = "Chờ trả NCC", "Đã trả NCC", "Đã hủy"
POSTED_STATUSES = (WAIT_RETURN, RETURNED, DONE)


def _valuation(item, warehouse, batch=None):
    from supplycore.supplycore.doctype.sc_stock_entry.sc_stock_entry import _source_valuation
    return flt(_source_valuation(item, warehouse, batch))


def _stock(item, warehouse, batch=None):
    from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE
    return flt(SLE.get_qty(item, warehouse, batch))


def _is_chem(item):
    return (frappe.get_cached_value("SC Item", item, "item_type") or "").startswith("Hóa chất")


# ---------------------------------------------------------------------------
# Trạng thái
# ---------------------------------------------------------------------------
def compute_status(doc):
    if doc.docstatus == 2:
        return "Hủy chứng từ"
    if doc.docstatus == 1:
        return doc.get("status") if doc.get("status") in POSTED_STATUSES else "Đã hủy"
    st = doc.get("approval_status") or approval.DRAFT
    if st == approval.PENDING:
        steps = approval._steps(doc)
        first = cint(steps[0]["step_no"]) if steps else 1
        return "Chờ thẩm định" if cint(doc.current_step) <= first else "Chờ phê duyệt"
    return {approval.APPROVED: "Đã duyệt", approval.REJECTED: "Từ chối"}.get(st, "Nháp")


def sync_status(doc, persist=False):
    s = compute_status(doc)
    if persist:
        doc.db_set("status", s, update_modified=False)
    else:
        doc.status = s
    return s


# ---------------------------------------------------------------------------
# Kiểm tra
# ---------------------------------------------------------------------------
def validate(doc):
    if bs.wh_role(doc.warehouse) != bs.TO_DESTROY:
        frappe.throw(_("{0} không phải kho Chờ hủy — chỉ hủy được hàng đang nằm trong kho Chờ hủy.").format(wh_label(doc.warehouse))
                     + "<br>" + _("Cách xử lý: mở Kho → \"Hủy vật tư: đề xuất, giá trị hủy\", tab Đề xuất hủy, chọn lô rồi bấm \"Lập đề nghị hủy\" (hệ thống tự chuyển lô sang kho Chờ hủy); hoặc lập Phiếu đổi trạng thái lô để chuyển lô sang Chờ hủy trước."))
    if doc.method == VENDOR and not doc.disposal_vendor and doc.docstatus == 0 and doc.get("approval_status") == approval.APPROVED:
        frappe.throw(_("Chọn đơn vị xử lý chất thải"))
    if doc.reason_type == "Thu hồi" and doc.recall_notice:  # E2
        rb = frappe.db.get_value("SC Recall Notice", doc.recall_notice, "batch_no")
        if rb and any(r.batch_no and r.batch_no != rb for r in doc.items):
            frappe.throw(_("Lệnh thu hồi {0} áp cho lô {1}").format(doc.recall_notice, rb))
    total, used = 0, {}
    doc.has_chemical = doc.has_hazardous = 0
    for r in doc.items:
        key = (r.item, r.batch_no or "")
        used[key] = used.get(key, 0) + flt(r.qty)
        have = _stock(r.item, doc.warehouse, r.batch_no or None)
        if used[key] > have + 1e-9:  # BR01
            msg = _("Dòng {0}: {1} lô {2} chỉ còn {3:g} ở {4}").format(r.idx, r.item, r.batch_no or "—", have, doc.warehouse)
            if have <= 1e-9:  # UX-V7-04: lô chưa nằm trong kho Chờ hủy → chỉ cách làm tiếp
                msg = _("Dòng {0}: lô {1} của {2} chưa nằm trong kho Chờ hủy {3}.").format(r.idx, r.batch_no or "—", r.item, doc.warehouse) \
                    + "<br>" + _("Cách xử lý: mở Kho → \"Hủy vật tư: đề xuất, giá trị hủy\", tab Đề xuất hủy, chọn lô rồi bấm \"Lập đề nghị hủy\" (hệ thống tự chuyển lô sang kho Chờ hủy); hoặc lập Phiếu đổi trạng thái lô để chuyển lô sang Chờ hủy trước.")
            frappe.throw(msg, title=_("Vượt tồn kho Chờ hủy (F24-BR01)"))
        r.valuation_rate = _valuation(r.item, doc.warehouse, r.batch_no)
        r.amount = flt(r.qty) * flt(r.valuation_rate)
        r.is_chemical = 1 if _is_chem(r.item) else 0
        if r.is_chemical:
            doc.has_chemical = 1
            if cint(frappe.get_cached_value("SC Item", r.item, "is_hazardous")):
                doc.has_hazardous = 1
        if not r.return_to_supplier:
            total += r.amount
    doc.total_amount = total if doc.method != RETURN else 0
    if doc.method == RETURN:
        for r in doc.items:
            r.return_to_supplier = 1
    if doc.has_hazardous and doc.method == ONSITE and not doc.onsite_permit:  # E3
        frappe.throw(_("Hóa chất nguy hiểm không tiêu hủy tại chỗ khi chưa có giấy phép"), title=_("F24-E3"))
    if doc.council:
        from supplycore.utils.council import assert_council_valid
        assert_council_valid(doc.council, "Hủy", bs.main_store(doc.warehouse), doc.disposal_date or doc.request_date)
    sync_status(doc)


def before_submit(doc):
    """Bước Đã hủy: có ngày, địa điểm, hội đồng, biên bản ký; ATHC với hóa chất (AC04)."""
    miss = [lbl for f, lbl in (("council", _("hội đồng hủy")), ("disposal_date", _("ngày hủy")),
                               ("disposal_location", _("địa điểm hủy")), ("council_minutes", _("biên bản hủy đã ký")))
            if not doc.get(f)]
    if doc.method == VENDOR and not doc.waste_manifest_no:
        miss.append(_("số chứng từ chất thải nguy hại"))
    if miss and any(not r.return_to_supplier for r in doc.items):
        frappe.throw(_("Thiếu: {0}").format(", ".join(miss)), title=_("Chưa đủ hồ sơ hủy"))
    if getdate(doc.disposal_date or nowdate()) > getdate(nowdate()):
        frappe.throw(_("Ngày hủy không được sau hôm nay"))
    if doc.has_chemical and not doc.chem_safety_confirmed_by:
        frappe.throw(_("Hủy hóa chất cần cán bộ an toàn hóa chất xác nhận"), title=_("F24-E3"))
    from supplycore.utils.period_lock import check as check_period  # BR03 (F27)
    check_period(doc.disposal_date or nowdate(), doc.warehouse)
    doc.status = WAIT_RETURN if any(r.return_to_supplier for r in doc.items) else DONE


def confirm_chemical_safety(doc):
    if CHEM_ROLE not in frappe.get_roles() and frappe.session.user != "Administrator":
        frappe.throw(_("Chỉ cán bộ an toàn hóa chất xác nhận"), frappe.PermissionError)
    doc.db_set({"chem_safety_confirmed_by": frappe.session.user, "chem_safety_confirmed_on": now()})
    return doc.chem_safety_confirmed_by


# ---------------------------------------------------------------------------
# Submit / hủy chứng từ
# ---------------------------------------------------------------------------
def on_submit(doc):
    reason = _("Đề nghị hủy {0}").format(doc.name)
    destroy = [r for r in doc.items if not r.return_to_supplier]
    ret = [r for r in doc.items if r.return_to_supplier]
    date = doc.disposal_date or nowdate()
    if destroy:
        se = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Issue", "posting_date": date,
                             "from_warehouse": doc.warehouse, "purpose": _("Hủy vật tư"), "remarks": reason,
                             "items": [{"item": r.item, "uom": frappe.db.get_value("SC Item", r.item, "uom"), "qty": r.qty,
                                        "batch": r.batch_no, "valuation_rate": r.valuation_rate} for r in destroy]})
        se.flags.sc_status_change = True
        se.flags.ignore_permissions = True
        se.insert()
        se.submit()
        doc.db_set("stock_entry", se.name)
        value = flt(se.total_value) or sum(flt(r.amount) for r in destroy)  # BR02: giá vốn lúc submit
        doc.db_set("total_amount", value)
        _post_gl(doc, value, date)
        for b in {r.batch_no for r in destroy if r.batch_no}:
            if not bs.stock_by_wh(b):
                bs.set_status(b, bs.DESTROYED, reason)
            elif bs.usable_qty(b) > 1e-9 and not frappe.db.get_value("SC Batch", b, "blocked"):
                # UX-V52-04: chỉ hủy phần ở kho Chờ hủy — phần còn lại trả về trạng thái theo vị trí
                frappe.db.set_value("SC Batch", b, "sc_batch_status", bs.AVAILABLE)
                bs.refresh(b, reason)
    if ret:
        _make_return(doc, ret)
    doc.db_set("status", posted_status(doc))


def posted_status(doc):
    if not any(r.return_to_supplier for r in doc.items):
        return DONE
    rr = doc.get("return_receipt") or frappe.db.get_value("SC Disposal Request", doc.name, "return_receipt")
    if not rr or frappe.db.get_value("SC Purchase Receipt", rr, "docstatus") != 1:
        return WAIT_RETURN
    return RETURNED if all(r.return_to_supplier for r in doc.items) else DONE


def on_return_receipt_change(pr, method=None):
    """Phiếu trả NCC ghi sổ / hủy → cập nhật trạng thái đề nghị hủy liên kết (UX-W02)."""
    if not pr.get("is_return"):
        return
    for name in frappe.get_all("SC Disposal Request", filters={"return_receipt": pr.name, "docstatus": 1}, pluck="name"):
        d = frappe.get_doc("SC Disposal Request", name)
        d.db_set("status", posted_status(d), update_modified=False)


def _account(field, default):
    acc = settings.get(field) or default
    return frappe.db.get_value("SC GL Account", acc, "name") or frappe.db.get_value("SC GL Account", {"account_code": acc}, "name")


def _post_gl(doc, value, date):
    post_disposal_gl("SC Disposal Request", doc.name, value, date, doc.reason_type)


def post_disposal_gl(voucher_type, voucher_no, value, date, reason_label):
    """Bút toán hàng hủy Nợ chi phí hủy / Có hàng tồn kho (TK cấu hình). UX-R4-G2-09: dùng chung cho Đề nghị hủy và
    phiếu hủy theo lệnh thu hồi — hai đường hủy hạch toán như nhau.
    UX-V31-Q2 (D5-02 / D4-02, BA chốt (b)): Nợ 811 chi phí khác (hoặc TK cấu hình) / Có 152."""
    value = flt(value, 0)
    if value <= 0:
        return
    # UX-V31-Q2: mặc định 811; site chưa có TK 811 thì vẫn rơi về 642 như trước (không bỏ bút toán)
    exp = _account("disposal_expense_account", "811") or _account("disposal_expense_account", "642")
    inv = _account("disposal_inventory_account", "152")
    if not (exp and inv):
        frappe.msgprint(_("Chưa có tài khoản chi phí hủy / hàng tồn kho — bỏ qua bút toán"), indicator="orange", alert=True)
        return
    from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
    SCGLEntry.post_journal(entries=[
        {"account": exp, "debit": value, "remarks": _("{0} — chi phí hủy ({1})").format(voucher_no, reason_label)},
        {"account": inv, "credit": value, "remarks": _("{0} — xuất hủy hàng tồn kho").format(voucher_no)},
    ], voucher_type=voucher_type, voucher_no=voucher_no, posting_date=date)


def _make_return(doc, rows):
    """E1/E4: trả NCC đổi hàng → nháp phiếu trả liên kết, xuất từ kho Chờ hủy khi submit phiếu trả."""
    supplier = None
    for r in rows:
        supplier = supplier or (frappe.db.get_value("SC Batch", r.batch_no, "supplier") if r.batch_no else None)
    if not supplier:
        frappe.msgprint(_("Không xác định được NCC của lô — lập phiếu trả NCC thủ công"), indicator="orange", alert=True)
        return
    # UX-W02: biên bản kiểm nhập có thể đã sinh nháp phiếu trả cho cùng lô (xuất từ kho Biệt trữ) → dùng lại, trỏ sang kho Chờ hủy
    batches = [r.batch_no for r in rows if r.batch_no]
    old = frappe.db.sql("""SELECT DISTINCT p.name FROM `tabSC Purchase Receipt` p JOIN `tabSC Purchase Receipt Item` i ON i.parent = p.name
        WHERE p.is_return = 1 AND p.docstatus = 0 AND p.supplier = %(s)s AND i.batch_no IN %(b)s
        ORDER BY p.creation""", {"s": supplier, "b": batches}, pluck=True) if batches else []
    if old:
        ret = frappe.get_doc("SC Purchase Receipt", old[0])
        keep = [i for i in ret.items if i.batch_no not in batches]
        ret.set("items", keep)
        for r in rows:
            ret.append("items", {"item": r.item, "qty": r.qty, "uom": r.uom or frappe.db.get_value("SC Item", r.item, "uom"),
                                 "rate": r.valuation_rate, "warehouse": doc.warehouse, "batch_no": r.batch_no,
                                 "expiry_date": r.expiry_date})
        ret.to_warehouse = doc.warehouse
        ret.remarks = "\n".join(x for x in [ret.remarks, _("Trả NCC đổi hàng theo đề nghị hủy {0}").format(doc.name)] if x)
        ret.flags.ignore_permissions = True
        ret.save()
        doc.db_set("return_receipt", ret.name)
        frappe.msgprint(_("Dùng lại nháp phiếu trả NCC {0} (đổi kho xuất sang {1})").format(ret.name, doc.warehouse),
                        indicator="blue", alert=True)
        return
    ret = frappe.get_doc({"doctype": "SC Purchase Receipt", "is_return": 1, "supplier": supplier, "posting_date": nowdate(),
                          "to_warehouse": doc.warehouse, "qc_required": 0, "return_reason": doc.reason_type,
                          "remarks": _("Trả NCC đổi hàng theo đề nghị hủy {0}").format(doc.name),
                          "items": [{"item": r.item, "qty": r.qty, "uom": r.uom or frappe.db.get_value("SC Item", r.item, "uom"),
                                     "rate": r.valuation_rate, "warehouse": doc.warehouse, "batch_no": r.batch_no,
                                     "expiry_date": r.expiry_date} for r in rows]})
    ret.flags.ignore_permissions = True
    ret.insert()
    doc.db_set("return_receipt", ret.name)


def on_cancel(doc):
    if doc.stock_entry:
        se = frappe.get_doc("SC Stock Entry", doc.stock_entry)
        if se.docstatus == 1:
            se.flags.ignore_permissions = True
            se.flags.sc_status_change = True
            se.cancel()
    from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
    SCGLEntry.cancel_voucher("SC Disposal Request", doc.name)
    if doc.return_receipt and frappe.db.get_value("SC Purchase Receipt", doc.return_receipt, "docstatus") == 0:
        if not frappe.db.get_value("SC Purchase Receipt", doc.return_receipt, "inspection_record"):  # nháp dùng chung với BBKN thì giữ
            frappe.delete_doc("SC Purchase Receipt", doc.return_receipt, ignore_permissions=True, force=1)
    for b in {r.batch_no for r in doc.items if r.batch_no}:
        if frappe.db.get_value("SC Batch", b, "sc_batch_status") == bs.DESTROYED:
            bs.set_status(b, bs.TO_DESTROY, _("Hủy chứng từ {0}").format(doc.name))
    doc.db_set("status", "Hủy chứng từ")


def protect_files(doc, method=None):
    """BR04: tệp biên bản hủy, chứng từ chất thải lưu tối thiểu 10 năm — không cho xóa."""
    if doc.attached_to_doctype == "SC Disposal Request" and frappe.db.get_value("SC Disposal Request", doc.attached_to_name,
                                                                                "docstatus") == 1:
        frappe.throw(_("Tệp của đề nghị hủy đã thực hiện phải lưu tối thiểu 10 năm (F24-BR04)"))


# ---------------------------------------------------------------------------
# Đề xuất, lập đề nghị
# ---------------------------------------------------------------------------
@frappe.whitelist()
def suggestions(warehouse=None):
    """(1)/AC01: lô hết hạn hoặc Chờ hủy / Thu hồi còn tồn, chưa nằm trong đề nghị hủy đang mở."""
    from supplycore.utils.scope import warehouse_condition
    cond, params = "", {}
    if warehouse:
        cond = " AND (sle.warehouse = %(w)s OR w.sc_parent_store = %(w)s)"
        params["w"] = warehouse
    rows = frappe.db.sql(f"""SELECT sle.item, i.item_name, sle.batch batch_no, b.expiry_date, b.sc_batch_status, sle.warehouse,
            IF(w.sc_warehouse_role = 'Bình thường', sle.warehouse, w.sc_parent_store) store, i.uom, SUM(sle.qty_change) qty,
            DATEDIFF(CURDATE(), b.expiry_date) days_expired
        FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Batch` b ON b.name = sle.batch
        JOIN `tabSC Item` i ON i.name = sle.item JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        WHERE sle.is_cancelled = 0 AND (b.expiry_date < CURDATE() OR b.sc_batch_status = 'Thu hồi'
            OR w.sc_warehouse_role = 'Chờ hủy' OR (b.sc_batch_status = 'Chờ hủy' AND b.blocked = 1))
        {cond}{warehouse_condition('sle.warehouse')}
        GROUP BY sle.item, sle.batch, sle.warehouse HAVING qty > 0 ORDER BY b.expiry_date""", params, as_dict=True)
    from supplycore.utils.guards import stock_visible_rows  # UX-R10-G2-02: tích hợp 403, kho đang đếm mù không lộ SL
    rows = stock_visible_rows(rows)
    open_rows = set(frappe.db.sql("""SELECT CONCAT(i.batch_no, '|', d.warehouse) FROM `tabSC Disposal Request Item` i
        JOIN `tabSC Disposal Request` d ON d.name = i.parent WHERE d.docstatus = 0""", pluck=True))
    for r in rows:
        r.valuation_rate = _valuation(r.item, r.warehouse, r.batch_no)
        r.amount = flt(r.qty) * r.valuation_rate
        r.in_request = f"{r.batch_no}|{r.warehouse}" in open_rows
        r.reason = "Thu hồi" if r.sc_batch_status == bs.RECALLED else ("Hết hạn" if (r.days_expired or 0) > 0 else "Khác")
        r.in_to_destroy = bs.wh_role(r.warehouse) == bs.TO_DESTROY  # UX-V53-04
    return rows


@frappe.whitelist()
def make_request(rows, reason_type=None, store=None):
    """(2) TK chọn lô → chuyển sang kho Chờ hủy (F23) → đề nghị hủy nháp."""
    import json
    rows = json.loads(rows) if isinstance(rows, str) else rows
    if not rows:
        frappe.throw(_("Chọn ít nhất một lô"))
    # UX-W05: kiểm quyền TRƯỚC khi chuyển lô sang kho Chờ hủy (trước đây chuyển xong mới kiểm khi tạo đề nghị)
    frappe.has_permission("SC Disposal Request", "create", throw=True)
    from supplycore.utils.scope import assert_warehouse_scope
    for wh in {r["warehouse"] for r in rows}:
        assert_warehouse_scope(wh, _("lập đề nghị hủy"))
    stores = {bs.main_store(r["warehouse"]) for r in rows} - {None}
    if len(stores) > 1:
        frappe.throw(_("Mỗi đề nghị hủy chỉ cho một kho chính"))
    # UX-W01: lô ở kho tạm dùng chung (không thuộc kho chính nào) → người dùng chọn kho chính nhận hàng chờ hủy
    if stores:
        if store and store not in stores:
            frappe.throw(_("Các lô đã chọn thuộc kho {0}").format(next(iter(stores))))
        store = stores.pop()
    else:
        shared = next(r["warehouse"] for r in rows)
        store = bs.resolve_store(shared, store)
        if not store:
            frappe.throw(bs.shared_store_msg(shared).replace(_("rồi lưu lại"), _("rồi bấm lại")), title=_("Cần chọn kho chính"))
    target = bs.temp_warehouse(store, bs.TO_DESTROY)
    if not target:
        frappe.throw(_("{0} chưa có kho con Chờ hủy — tạo kho con trong Danh mục kho rồi thử lại").format(wh_label(store)))
    items, recall = [], None
    for r in rows:
        qty = flt(r.get("qty")) or _stock(r["item"], r["warehouse"], r.get("batch_no"))
        if r["warehouse"] != target:
            if r.get("batch_no"):
                bs.transfer(r["batch_no"], r["warehouse"], target, qty, _("Chuyển chờ hủy"))
        if r.get("batch_no"):
            if frappe.db.get_value("SC Batch", r["batch_no"], "sc_batch_status") != bs.RECALLED:
                if bs.usable_qty(r["batch_no"]) > 1e-9:  # UX-V52-04: phần còn lại vẫn dùng được
                    bs.refresh(r["batch_no"], _("Đề nghị hủy"))
                else:
                    bs.set_status(r["batch_no"], bs.TO_DESTROY, _("Đề nghị hủy"))
            recall = recall or frappe.db.get_value("SC Recall Notice", {"batch_no": r["batch_no"], "docstatus": 1})
        items.append({"item": r["item"], "batch_no": r.get("batch_no"), "qty": qty, "source_warehouse": r["warehouse"],
                      "reason_detail": r.get("reason_detail")})
    # UX-V39-04: lý do theo thực trạng lô — chỉ ghi "Hết hạn" khi có lô đã quá hạn; KCS không đạt → "Kém chất lượng"
    def _auto_reason():
        if recall:
            return "Thu hồi"
        lots = [r.get("batch_no") for r in rows if r.get("batch_no")]
        info = frappe.get_all("SC Batch", filters={"name": ["in", lots or [""]]}, fields=["expiry_date", "qc_status"])
        if any(b.expiry_date and getdate(b.expiry_date) <= getdate(nowdate()) for b in info):
            return "Hết hạn"
        if any(b.qc_status == "Rejected" for b in info):
            return "Kém chất lượng"
        return "Khác"
    reason = reason_type or _auto_reason()
    doc = frappe.get_doc({"doctype": "SC Disposal Request", "request_date": nowdate(), "warehouse": target,
                          "reason_type": reason, "recall_notice": recall if reason == "Thu hồi" else None, "items": items})
    doc.insert()
    return doc.name


def daily_check():
    """Job: đề xuất danh sách hủy — alert disposal_suggestion cho quản lý kho theo kho chính."""
    by_store = {}
    for r in suggestions():
        if not r.in_request:
            by_store.setdefault(r.store, []).append(r)
    n = 0
    for store, rows in by_store.items():
        if frappe.db.exists("SC Alert", {"alert_type": "disposal_suggestion", "resolved": 0, "reference_name": store}):
            continue
        users = [u for u in frappe.get_all("Has Role", filters={"role": "SupplyCore Manager", "parenttype": "User"},
                                           pluck="parent", distinct=True) if u not in ("Administrator", "Guest")][:3] or [None]
        for u in users:
            frappe.get_doc({"doctype": "SC Alert", "alert_type": "disposal_suggestion", "severity": "Info", "alert_date": now(),
                            "reference_doctype": "SC Warehouse", "reference_name": store, "assigned_to": u,
                            "title": _("{0}: {1} lô đề xuất hủy").format(store, len(rows))[:140],
                            "message": _("Giá trị ước tính {0:,.0f} đ. Mở Đề xuất hủy để lập đề nghị.").format(
                                sum(flt(r.amount) for r in rows))}).insert(ignore_permissions=True)
            n += 1
    return n


@frappe.whitelist()
def value_report(from_date=None, to_date=None):
    """Báo cáo "Giá trị hủy theo kỳ, kho, lý do"."""
    from supplycore.utils.guards import require, STOCK_REVIEW  # UX-R3-G4-07
    require(STOCK_REVIEW | {"QC Officer", "Pharmacy Officer"}, 'báo cáo giá trị hủy')
    cond, params = ["d.docstatus = 1"], {}
    if from_date:
        cond.append("d.disposal_date >= %(f)s"); params["f"] = from_date
    if to_date:
        cond.append("d.disposal_date <= %(t)s"); params["t"] = to_date
    # UX-V52-11: đề nghị không có ngày hủy (trả NCC) → kỳ theo ngày ghi sổ
    return frappe.db.sql(f"""SELECT DATE_FORMAT(IFNULL(d.disposal_date, DATE(d.modified)), '%%Y-%%m') period, IFNULL(w.sc_parent_store, d.warehouse) store,
            d.reason_type, COUNT(DISTINCT d.name) requests, SUM(d.total_amount) amount
        FROM `tabSC Disposal Request` d LEFT JOIN `tabSC Warehouse` w ON w.name = d.warehouse
        WHERE {' AND '.join(cond)} GROUP BY period, store, d.reason_type ORDER BY period DESC, amount DESC""", params, as_dict=True)
