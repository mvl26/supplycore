"""Backend API cho SupplyCore SPA frontend.

Frappe v15 strict field whitelist trên /api/resource/<dt> chặn nhiều custom
fields. Frontend cần linh hoạt query bất kỳ field nào — wrap qua đây.

F02-BR03: đọc theo người dùng dùng frappe.get_list (áp quyền vai trò + User Permission
theo kho/khoa + điều kiện phạm vi chứng từ nhiều phía); SQL thô thêm điều kiện
supplycore.utils.scope.warehouse_condition.
"""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt, formatdate

from supplycore.utils.scope import has_warehouse_link, scope_missing, warehouse_condition
from supplycore.utils.labels import wh_label  # UX-R2-G2-01


def _scoped_list(doctype, **kwargs):
    """frappe.get_list (có quyền); không có quyền đọc doctype đó → []."""
    # UX-V100-02: hỏi quyền trước — get_list báo lỗi tiếng Anh ra màn hình (msgprint) rồi mới ném PermissionError
    if not frappe.has_permission(doctype, "read"):
        return []
    try:
        return frappe.get_list(doctype, **kwargs)
    except frappe.PermissionError:
        frappe.clear_messages()
        return []


def _e1_empty(doctype) -> bool:
    """F02-E1: thủ kho chưa được phân kho → danh sách dữ liệu kho trống."""
    return scope_missing() and has_warehouse_link(doctype)


LINK_TITLE_FIELDS = {"SC Supplier": "supplier_name", "SC Item": "item_name", "SC Warehouse": "warehouse_name"}


@frappe.whitelist()
def list_docs(doctype, fields=None, filters=None, order_by=None, limit=20, start=0, or_filters=None):
    """List docs với fields linh hoạt — bypass Frappe.client.get_list whitelist.

    Vẫn check role permission qua frappe.has_permission.
    or_filters: list điều kiện OR (vd tìm theo mã HOẶC tên) — L11/T05.
    """
    import json
    if not frappe.has_permission(doctype, "read"):
        # UX-V100-02: ô liên kết chỉ cần tên hiển thị (vd. tên NCC trên lô của Dược sĩ) — cho đọc name + tên, theo đúng mã đã biết
        tf = LINK_TITLE_FIELDS.get(doctype)
        f = json.loads(fields) if isinstance(fields, str) else (fields or [])
        flt_ = json.loads(filters) if isinstance(filters, str) else (filters or {})
        # UX-V101-01: ô liên kết gửi filters dạng [["name", "=", mã]] — nhận cả dạng dict lẫn list một điều kiện theo name
        by_name = (isinstance(flt_, dict) and set(flt_) == {"name"}) or (
            isinstance(flt_, list) and len(flt_) == 1 and len(flt_[0]) == 3 and flt_[0][0] == "name" and flt_[0][1] in ("=", "in"))
        if tf and set(f) <= {"name", tf} and by_name:
            return frappe.get_all(doctype, fields=list(set(f) | {"name"}), filters=flt_, limit=20)
        frappe.throw(_("Không có quyền đọc {0}").format(doctype), frappe.PermissionError)

    if isinstance(fields, str):
        fields = json.loads(fields)
    if isinstance(filters, str):
        filters = json.loads(filters)
    if isinstance(or_filters, str):
        or_filters = json.loads(or_filters)

    fields = fields or ["name"]
    filters = filters or {}
    if _e1_empty(doctype):
        return []

    try:
        kwargs = dict(
            fields=fields,
            filters=filters,
            # UX-V31-D22-03: hàng chờ yêu cầu khẩn lên đầu (phiếu lĩnh / yêu cầu chuyển kho)
            order_by=(("sc_is_urgent desc, " if doctype in ("SC Dispensing Request", "SC Transfer Request")
                       and "sc_is_urgent" not in (order_by or "") else "") + (order_by or "modified desc")),
            limit_page_length=int(limit) if limit else 0,
            limit_start=int(start) if start else 0,
        )
        if or_filters:
            kwargs["or_filters"] = or_filters
        return _mark_returned(doctype, frappe.get_list(doctype, **kwargs))
    except frappe.PermissionError:
        raise
    except Exception as e:
        frappe.log_error(message=f"list_docs({doctype}): {e}", title="frontend.list_docs")
        frappe.throw(_("Lỗi truy vấn {0}: {1}").format(doctype, str(e)[:200]))


def _mark_returned(doctype, rows):
    """UX-R11-G3-R10-G3-12: danh sách — chứng từ "Từ chối" mà dòng nhật ký duyệt cuối là "Trả lại" (người duyệt / KTT trả
    người lập sửa) → approval_returned = 1 để hiện "Đã trả lại để sửa" (cùng logic approval.summary "returned")."""
    try:
        from supplycore.utils.approval import LOG_RESET, REJECTED
        names = [r.get("name") for r in rows or [] if isinstance(r, dict) and r.get("approval_status") == REJECTED]
        if not names:
            return rows
        last = {}
        for p, a in frappe.db.sql("""SELECT parent, action FROM `tabSC Approval Log` WHERE parenttype = %s AND parent IN %s
                ORDER BY parent, idx""", (doctype, tuple(names))):
            last[p] = a
        for r in rows:
            if r.get("approval_status") == REJECTED:
                r["approval_returned"] = 1 if last.get(r.get("name")) == LOG_RESET else 0
    except Exception:
        pass
    return rows


@frappe.whitelist()
def search_framework_contract(q=None, limit=20, filters=None):
    """L11: tìm HĐ khung theo mã HĐ, số HĐ, mã NCC, tên NCC, và MÃ/TÊN VẬT TƯ
    trong danh mục (child) — điều mà or_filters đơn giản không làm được."""
    if not frappe.has_permission("Framework Contract", "read"):
        frappe.throw(_("Không có quyền đọc HĐ khung"), frappe.PermissionError)
    q = (q or "").strip()
    params = {"lim": int(limit or 20)}
    cond = ""
    # UX-V15-06: lọc của ô chọn (vd phụ lục chỉ chọn hợp đồng đã ký, đang hiệu lực) — chỉ nhận trường an toàn, phép "="
    if isinstance(filters, str):
        filters = json.loads(filters or "[]")
    extra = []
    explicit_status = False
    for i, f in enumerate(filters or []):
        if isinstance(f, (list, tuple)) and len(f) >= 3 and f[0] in ("docstatus", "status", "supplier") and f[1] == "=":
            params[f"f{i}"] = f[2]
            extra.append(f"fc.`{f[0]}` = %(f{i})s")
            explicit_status = explicit_status or f[0] in ("docstatus", "status")
        # HDND-B-07 / HD-18: ô HĐ khung của đơn mua / yêu cầu vật tư — chỉ hợp đồng đang hiệu lực hôm nay
        elif isinstance(f, (list, tuple)) and len(f) >= 3 and f[0] == "valid_today" and cint(f[2]):
            params["today"] = frappe.utils.today()
            extra.append("IFNULL(fc.valid_from, %(today)s) <= %(today)s AND IFNULL(fc.valid_to, %(today)s) >= %(today)s")
        # UX-V22-02: chỉ hợp đồng có vật tư của đơn
        elif isinstance(f, (list, tuple)) and len(f) >= 3 and f[0] == "item" and f[1] in ("=", "in") and f[2]:
            vals = f[2] if isinstance(f[2], (list, tuple)) else [f[2]]
            params[f"items{i}"] = tuple(vals)
            from supplycore.utils.contract_rows import match_sql  # F39: kể cả mã cỡ của dòng
            extra.append(f"EXISTS (SELECT 1 FROM `tabFC Item` x WHERE x.parent = fc.name AND {match_sql('x', f'items{i}', many=True)})")
    if not explicit_status:
        # UX-V22-02: mặc định không gợi ý hợp đồng đã hủy / đã kết thúc
        extra.append("fc.docstatus < 2 AND IFNULL(fc.status, '') NOT IN ('Expired', 'Terminated', 'Liquidated', 'Cancelled', 'Kết thúc', 'Hết hạn', 'Đã hủy', 'Closed')")
    if q:
        params["like"] = f"%{q}%"
        cond = """WHERE (fc.name LIKE %(like)s
                  OR fc.supplier LIKE %(like)s
                  OR fc.supplier_name LIKE %(like)s
                  OR fc.contract_number LIKE %(like)s
                  OR EXISTS (
                     SELECT 1 FROM `tabFC Item` fci
                     WHERE fci.parent = fc.name
                       AND (fci.item_code LIKE %(like)s OR fci.item_name LIKE %(like)s)
                  ) OR EXISTS (
                     SELECT 1 FROM `tabFC Item Size` fsz
                     WHERE fsz.parent = fc.name AND fsz.parenttype = 'Framework Contract'
                       AND (fsz.item_code LIKE %(like)s OR fsz.item_name LIKE %(like)s OR fsz.mfr_code LIKE %(like)s)
                  ))"""
    if extra:
        cond = (cond + " AND " if cond else "WHERE ") + " AND ".join(extra)
    return frappe.db.sql(f"""
        SELECT fc.name, fc.contract_number, fc.supplier_name
        FROM `tabFramework Contract` fc
        {cond}
        ORDER BY (fc.status = 'Active') DESC, fc.modified DESC
        LIMIT %(lim)s
    """, params, as_dict=True)


@frappe.whitelist()
def get_doc(doctype, name):
    """Get full doc + child tables."""
    # UX-P06: một câu báo thống nhất, không lộ tên kỹ thuật (SPA ghép tên chứng từ tiếng Việt)
    if not frappe.db.exists(doctype, name):
        frappe.throw(_("Không tìm thấy chứng từ {0} (có thể đã bị xóa).").format(name), frappe.DoesNotExistError)
    if not frappe.has_permission(doctype, "read", doc=name):
        if doctype in ("SC Stock Ledger Entry", "Batch Expiry Alert"):  # UX-R13-G2-01: kho đang đếm mù với người đếm
            from supplycore.utils.stock_count import assert_not_blind
            assert_not_blind(frappe.db.get_value(doctype, name, "warehouse"))
        if doctype == "SC Change Request":  # UX-V66-08: phiếu của người khác — không phải chuyện phạm vi kho/khoa
            frappe.throw(_("Phiếu {0} là đề nghị của người khác — anh/chị chỉ xem được phiếu do mình đề nghị.").format(name),
                         frappe.PermissionError)
        frappe.throw(_("Chứng từ {0} nằm ngoài phạm vi kho/khoa được giao cho anh/chị. Liên hệ quản trị viên nếu cần xem.")
                     .format(name), frappe.PermissionError)
    _d = frappe.get_doc(doctype, name)
    if doctype == "SC Supplier":  # UX-V31-C4: trường ngân hàng NCC (permlevel 1) — Thủ kho / vai ngoài tài chính không xem
        _d.apply_fieldlevel_read_permissions()
    if doctype == "SC Inventory Count Sheet":  # UX-R4-G2-05: SPA không qua getdoc của Desk — che cờ "Đếm lại" như onload
        _d.onload()
    out = _d.as_dict()
    if doctype == "SC Supplier" and out.get("bank_account_no") and not out.get("bank_verified"):
        # UX-R7-G3-03: người vừa nhập / đổi tài khoản không tự xác nhận (confirm_bank chặn) — giao diện ẩn nút với người đó
        from supplycore.utils.supplier_docs import bank_last_editor
        out["sc_bank_self_edited"] = 1 if (frappe.session.user != "Administrator"
                                           and bank_last_editor(name) == frappe.session.user) else 0
    if doctype == "SC Alert":  # UX-R6-R6-G4-06: SPA ẩn nút xử lý / tạm ẩn / phân công khi máy chủ không cho vai này thao tác
        try:
            _d._need_act()
            out["sc_can_act"] = 1
            out["sc_assignees"] = _alert_assignees()  # UX-R13-G4-05: hộp Phân công chọn theo họ tên
        except frappe.PermissionError:
            out["sc_can_act"] = 0
            frappe.clear_last_message()
    if doctype == "SC Receiving Inspection Record":  # UX-T01: SPA biết khi nào Chủ tịch được ký
        from supplycore.utils.inspection_record import min_members
        out["min_members_required"] = min_members()
        if out.get("docstatus") == 0 and out.get("council"):  # UX-S01: hội đồng đã bị thay thế
            from supplycore.utils.council import current_of
            out["council_replaced_by"] = current_of(out["council"])
    if doctype == "SC Dispensing Request" and out.get("from_warehouse"):  # UX-V24-02: tồn kho cấp cạnh từng dòng
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry
        for r in out.get("items") or []:
            if r.get("item"):
                # UX-V68-05: "Kho cấp còn" = tồn dùng được; phần biệt trữ / chưa đạt KCS tách riêng
                from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import usable_qty_at
                # UX-V72-03: tổng tồn thực tại kho (kể cả lô chờ KCS / biệt trữ), không dùng get_available_qty (đã loại lô chờ)
                # UX-V100-03: theo lô dương (lô âm là dữ liệu sai) và gồm cả kho tạm Chờ kiểm nhập / Biệt trữ của kho cấp
                whs = [out["from_warehouse"]] + [f'{out["from_warehouse"]} - {x}' for x in ("Chờ kiểm nhập", "Biệt trữ")]
                _all = flt(sum(flt(x[0]) for x in frappe.db.sql("""SELECT SUM(qty_change) q FROM `tabSC Stock Ledger Entry`
                    WHERE item = %s AND warehouse IN %s AND is_cancelled = 0 GROUP BY warehouse, IFNULL(batch, '')""",
                    (r["item"], tuple(whs))) if flt(x[0]) > 0))
                r["available_at_source"] = usable_qty_at(r["item"], out["from_warehouse"])
                r["blocked_at_source"] = max(_all - r["available_at_source"], 0)
    # UX-V44-07: yêu cầu vật tư liệt kê đơn mua lập từ nó
    if doctype == "SC Material Request":
        pos = set(frappe.get_all("SC Purchase Order", filters={"material_request": name, "docstatus": ["<", 2]}, pluck="name"))
        pos |= {r[0] for r in frappe.db.sql("""SELECT DISTINCT l.parent FROM `tabSC PO Request Link` l JOIN `tabSC Purchase Order` po
            ON po.name = l.parent WHERE l.material_request = %s AND po.docstatus < 2""", name)}
        out["sc_pos"] = [{"name": p, "status_label": "nháp" if frappe.db.get_value("SC Purchase Order", p, "docstatus") == 0 else "đã duyệt"}
                         for p in sorted(pos)]
    # UX-V74-05: phiếu nhập đã trả NCC hết → ẩn "Lập phiếu trả NCC" / "Lập biên bản kiểm nhập"
    if doctype == "SC Purchase Receipt" and out.get("docstatus") == 1 and not out.get("is_return"):
        _recv = sum(flt(r.get("qty")) for r in out.get("items") or [])
        _ret = flt(frappe.db.sql("""SELECT COALESCE(SUM(ABS(i.qty)), 0) FROM `tabSC Purchase Receipt Item` i
            JOIN `tabSC Purchase Receipt` p ON p.name = i.parent
            WHERE p.return_against = %s AND p.is_return = 1 AND p.docstatus = 1""", name)[0][0])
        out["sc_fully_returned"] = 1 if _recv and _ret >= _recv - 1e-9 else 0
    # UX-V73-04: dự trù khoa — người hiện tại có quyền Trưởng khoa duyệt không (ẩn nút với người không có quyền)
    if doctype == "SC Department Forecast" and out.get("department"):
        _u = frappe.session.user
        out["sc_can_head_approve"] = 1 if (_u == "Administrator" or _u == frappe.db.get_value("SC Department", out["department"], "head_user")
                                           or {"SupplyCore Manager", "System Manager"} & set(frappe.get_roles())) else 0
        # UX-V78-03: khoa chưa gán Trưởng khoa → giao diện báo rõ thay vì ẩn nút không lời giải thích
        out["sc_head_missing"] = 0 if frappe.db.get_value("SC Department", out["department"], "head_user") else 1
    # UX-V67-02: yêu cầu cấp phát vượt hạn mức tháng của khoa — giao diện hiện nút xác nhận cho Trưởng phòng
    if doctype == "SC Dispensing Request" and out.get("docstatus") == 0:
        _dr = frappe.get_doc(doctype, name)
        out["sc_quota_over"] = _dr._quota_text() if (not _dr.quota_override_acknowledged and _dr.quota_status()[0]) else None
    if doctype == "SC Dispensing Request" and out.get("docstatus") in (0, 1):  # UX-V70-03: cảnh báo thiếu hàng dùng được
        _w = [w for w in frappe.get_doc(doctype, name).approval_warnings() if w.startswith(_("Kho cấp không đủ hàng dùng được"))]
        out["sc_stock_warning"] = _w[0] if _w else None
    if doctype == "SC Dispensing Request" and out.get("quota_override_acknowledged"):  # UX-V68-06: lý do xác nhận vượt
        _c = frappe.db.get_value("Comment", {"reference_doctype": doctype, "reference_name": name, "comment_type": "Info",
                                             "content": ["like", "%Xác nhận vượt hạn mức%"]}, "content", order_by="creation desc")
        out["sc_quota_ack_reason"] = (frappe.utils.strip_html(_c).split("Lý do:")[-1].strip() if _c and "Lý do:" in _c else None)
    # UX-V63-10: hồ sơ thẩm định nháp — tình trạng giấy tờ tính lại theo NCC hiện tại
    if doctype == "SC Supplier Onboarding" and out.get("docstatus") == 0 and out.get("supplier"):
        from supplycore.utils.supplier_docs import compute_status
        st, _b, miss = compute_status(frappe.get_doc("SC Supplier", out["supplier"]))
        out["doc_status"], out["doc_missing"] = st, ", ".join(miss) or None
    # UX-V43-09: gói thầu thuộc kế hoạch đã hủy → giao diện khóa sửa
    if doctype == "Framework Contract" and out.get("supplier"):  # UX-R3-G1-09: nút cho phép NCC danh sách đen chỉ khi cần
        out["sc_supplier_blacklisted"] = 1 if frappe.db.get_value("SC Supplier", out["supplier"], "blacklist_flag") else 0
    if doctype == "SC Tender Package" and out.get("tender_plan"):
        out["sc_plan_cancelled"] = 1 if frappe.db.get_value("SC Tender Plan", out["tender_plan"], "docstatus") == 2 else 0
    if doctype == "SC Purchase Receipt":
        from supplycore.utils.batch_status import _pending_mode
        out["sc_pending_mode"] = 1 if _pending_mode() else 0  # UX-V96-03
        if out.get("is_return"):  # UX-R3-G3-04: trạng thái giấy báo nợ / giấy báo có để ẩn nút đã dùng
            for f in ("debit_note", "credit_note"):
                out[f"sc_{f}_ds"] = frappe.db.get_value("SC Purchase Invoice", out.get(f), "docstatus") if out.get(f) else None
        if out.get("is_return") and out.get("return_against"):  # UX-V96-04/05: hàng trả đã được tính tiền chưa
            # UX-R11-G3-03: xét theo dòng hóa đơn (HĐĐT gộp nhiều PO chỉ ghi phiếu nhập đầu ở đầu phiếu) — như backend
            from supplycore.supplycore.doctype.sc_purchase_receipt.sc_purchase_receipt import _orig_invoice_of
            out["sc_orig_billed"] = 1 if _orig_invoice_of(out["return_against"]) else 0
    # UX-V36-08: phiếu nhập gốc liệt kê các phiếu trả NCC đã lập từ nó
    if doctype == "SC Purchase Receipt" and not out.get("is_return"):
        # UX-V86-01: hóa đơn mua đã có → nút "Mở hóa đơn mua" thay cho "Tạo hóa đơn mua"
        out["sc_invoice"] = frappe.db.get_value("SC Purchase Invoice", {"purchase_receipt": name, "docstatus": ["!=", 2],
                                                "is_debit_note": 0, "is_credit_note": 0}, "name")
        if not out["sc_invoice"]:
            # UX-R12-G3-05: HĐĐT gộp nhiều PO chỉ ghi phiếu nhập đầu ở đầu phiếu — tra theo dòng hóa đơn (pr_item_ref, như
            # _billed_lines / _orig_invoice_of) → phiếu nhập thứ hai hiện "Mở hóa đơn mua", không hiện "Tạo hóa đơn mua"
            out["sc_invoice"] = (frappe.db.sql("""SELECT pi.name FROM `tabSC PI Item` pii
                JOIN `tabSC Purchase Invoice` pi ON pi.name = pii.parent
                JOIN `tabSC Purchase Receipt Item` pri ON pri.name = pii.pr_item_ref
                WHERE pri.parent = %s AND pi.docstatus < 2 AND COALESCE(pi.is_debit_note, 0) = 0
                  AND COALESCE(pi.is_credit_note, 0) = 0
                ORDER BY pi.docstatus DESC, pi.creation LIMIT 1""", name) or [[None]])[0][0]
        # UX-R3-G3-01: còn SL chưa lập hóa đơn → hiện nút "Lập hóa đơn bổ sung"
        if out.get("sc_invoice") and out.get("docstatus") == 1:
            from supplycore.m8_accounting.doctype.sc_purchase_invoice.sc_purchase_invoice import pr_remaining_qty
            out["sc_unbilled_qty"] = round(sum(v for v in pr_remaining_qty(name).values() if v > 0), 6)
            out["sc_invoice_draft"] = 1 if frappe.db.exists("SC Purchase Invoice", {"purchase_receipt": name, "docstatus": 0,
                                                                                    "is_debit_note": 0, "is_credit_note": 0}) else 0
        out["sc_returns"] = frappe.get_all("SC Purchase Receipt", filters={"return_against": name, "docstatus": ["<", 2]},
                                           fields=["name", "docstatus", "total_qty", "total_value", "debit_note"],
                                           order_by="creation asc")
    return out


@frappe.whitelist()
def count_docs(doctype, filters=None):
    """Count docs."""
    if not frappe.has_permission(doctype, "read"):
        frappe.throw(_("Không có quyền").format(doctype), frappe.PermissionError)
    import json
    if isinstance(filters, str):
        filters = json.loads(filters)
    if _e1_empty(doctype):
        return 0
    # UX-R7-G4-01: Frappe 16 không nhận chuỗi "count(*) as n" trong fields — dùng get_count (theo quyền, chạy cả v15/v16)
    # UX-R7-G4-01 (rà thêm): không dùng frappe.client.get_count (đọc cả form_dict → lỗi "unexpected keyword argument")
    from supplycore.utils.v16_compat import count_list
    return count_list(doctype, filters or {})


@frappe.whitelist()
def submit_doc(doctype, name, backdate_reason=None):
    """Submit doc — tránh TimestampMismatchError do client-side fetch dance.

    frappe.client.submit() yêu cầu pass full doc dict + modified timestamp;
    nếu doc bị modify giữa fetch và submit → TimestampMismatchError.
    Wrapper này fetch fresh + submit trong cùng request.
    """
    if not frappe.has_permission(doctype, "submit", doc=name):
        frappe.throw(_("Anh/chị không có quyền ghi sổ {0} {1}").format(_dt_vi(doctype), name),  # UX-R6-G2-08
                      frappe.PermissionError)
    import time
    for attempt in range(3):  # UX-R2-G1-04: deadlock giữa các giao dịch đồng thời → InnoDB đã hủy giao dịch, thử lại
        try:
            frappe.db.sql(f"SELECT name FROM `tab{doctype}` WHERE name = %s FOR UPDATE", name)  # UX-D12-05
            doc = frappe.get_doc(doctype, name)
            if backdate_reason:  # UX-V31-Q12: lý do KTT ghi lùi ngày quá giới hạn
                doc.flags.sc_backdate_reason = backdate_reason
            doc.submit()
            break
        except frappe.QueryDeadlockError:
            frappe.db.rollback()
            frappe.clear_last_message()
            if attempt < 2:
                time.sleep(0.3 * (attempt + 1))
                continue
            frappe.throw(_("Đang có người thao tác cùng vật tư / chứng từ — bấm ghi sổ lại sau ít giây."), title=_("Đang có người thao tác"))
        except (frappe.QueryTimeoutError, frappe.TimestampMismatchError):
            frappe.db.rollback()
            frappe.clear_last_message()
            frappe.throw(_("Chứng từ đang được người khác thao tác — tải lại trang rồi thử lại."), title=_("Đang có người thao tác"))
    return doc.as_dict()


@frappe.whitelist()
def cancel_doc(doctype, name, reason=None):
    """Hủy chứng từ đã ghi sổ. UX-U10: bắt buộc lý do, ghi vào dòng thời gian của chứng từ."""
    if not frappe.has_permission(doctype, "cancel", doc=name):
        frappe.throw(_("Không có quyền hủy {0} {1}. Vai trò được hủy: {2}").format(doctype, name, _roles_with(doctype, "cancel")),
                      frappe.PermissionError)
    reason = (reason or "").strip()
    if len(reason) < 5:
        frappe.throw(_("Nhập lý do hủy (ít nhất 5 ký tự)"))
    doc = frappe.get_doc(doctype, name)
    doc.flags.cancel_reason = reason  # UX-D15-01: kỳ khóa sổ ghi lý do hủy vào nhật ký
    doc.cancel()
    doc.add_comment("Comment", _("Lý do hủy: {0}").format(reason))
    return doc.as_dict()


@frappe.whitelist()
def cancel_impact(doctype, name):
    """UX-U10: hậu quả khi hủy — để hộp xác nhận nêu rõ trước khi người dùng bấm."""
    frappe.has_permission(doctype, "read", doc=name, throw=True)
    from frappe.utils import flt
    doc = frappe.get_doc(doctype, name)
    out = []
    fmt = lambda v: f"{flt(v):,.3f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")
    # UX-V33-06: chứng từ bị chặn hủy theo thiết kế → báo ngay khi mở hộp, không liệt kê "sẽ đảo sổ…"
    blocked = _cancel_block(doctype, doc)
    if blocked:
        return ["⛔ " + blocked]
    if doctype == "SC Payment Request":
        # UX-V55-12: báo trước phiếu chi nháp lập theo đề nghị sẽ bị xóa
        drafts = frappe.get_all("SC Payment Entry", filters={"sc_payment_request": name, "docstatus": 0}, pluck="name")
        if drafts:
            out.append(_("Xóa phiếu chi nháp lập theo đề nghị này: {0}").format(", ".join(drafts)))
    if doctype == "SC Receiving Inspection Record":
        # UX-V48-07: báo trước phiếu kho sẽ bị đảo
        import json as _json
        for se in _json.loads(doc.get("stock_entries") or "[]"):
            sd = frappe.db.get_value("SC Stock Entry", se, ["docstatus", "from_warehouse", "to_warehouse"], as_dict=True)
            if sd and sd.docstatus == 1:
                q = flt(frappe.db.sql("SELECT COALESCE(SUM(qty), 0) FROM `tabSC Stock Entry Item` WHERE parent = %s", se)[0][0])
                out.append(_("Đảo phiếu kho {0}: trả {1} từ {2} về {3}").format(se, fmt(q), sd.to_warehouse or "—", sd.from_warehouse or "—"))
        out.append(_("Lô quay về trạng thái Chờ KCS / khóa; phiếu nhập về Chờ kiểm nhập"))
        # UX-V86-04: báo trước phiếu trả NCC nháp tự lập sẽ bị xóa
        if doc.get("return_receipt") and frappe.db.get_value("SC Purchase Receipt", doc.return_receipt, "docstatus") == 0:
            out.append(_("Xóa phiếu trả NCC nháp {0} (lập khi ký biên bản)").format(doc.return_receipt))
    if doctype == "SC Purchase Order":
        by_fc = {}
        for r in doc.items:
            if r.get("sc_framework_contract"):
                by_fc[r.sc_framework_contract] = by_fc.get(r.sc_framework_contract, 0) + flt(r.qty) - flt(r.get("received_qty"))
        for fc, q in by_fc.items():
            if q > 0:
                out.append(_("Trả {0} đơn vị về hợp đồng {1}").format(fmt(q), fc))
        if doc.get("sent_to_supplier_at"):
            out.append(_("Đơn đã gửi NCC — cần báo NCC hủy giao"))
        prs = frappe.get_all("SC Purchase Receipt Item", filters={"purchase_order": name, "docstatus": 1}, pluck="parent", distinct=True) \
            if frappe.get_meta("SC Purchase Receipt Item").has_field("purchase_order") else []
        if prs:
            out.append(_("Đã có phiếu nhập {0} — phải hủy phiếu nhập trước").format(", ".join(prs[:3])))
    if doctype == "SC Award Decision":  # UX-V14-01: nêu trước hợp đồng bị hủy / xóa theo
        from supplycore.utils.award import _contracts, _po_on
        fcs = _contracts(doc)
        pos = _po_on(fcs)
        if pos:
            out.append(_("Hợp đồng đã có đơn hàng {0} — không hủy được kết quả").format(", ".join(pos[:3])))
        for f in fcs:
            ds = frappe.db.get_value("Framework Contract", f, "docstatus")
            out.append(_("Hủy hợp đồng {0}").format(f) if ds == 1 else _("Xóa hợp đồng nháp {0}").format(f))
        if doc.tender_package:
            out.append(_("Gói {0} quay về Đang đánh giá").format(doc.tender_package))
    if doctype == "Framework Contract" and doc.get("award_decision"):
        out.append(_("Gỡ hợp đồng khỏi kết quả {0} (có thể tạo lại hợp đồng từ kết quả)").format(doc.award_decision))
    if doctype in ("SC Purchase Receipt", "SC Stock Entry", "SC Patient Dispensing", "SC Stock Reconciliation"):
        rows = frappe.db.sql("""SELECT warehouse, SUM(qty_change) q FROM `tabSC Stock Ledger Entry`
            WHERE voucher_type = %s AND voucher_no = %s AND is_cancelled = 0 GROUP BY warehouse""", (doctype, name), as_dict=True)
        for r in rows:
            out.append(_("Đảo sổ kho {0}: {1}{2} đơn vị").format(r.warehouse, "−" if flt(r.q) > 0 else "+", fmt(abs(flt(r.q)))))
    if frappe.db.exists("SC GL Entry", {"voucher_type": doctype, "voucher_no": name}) if frappe.db.table_exists("SC GL Entry") else False:
        out.append(_("Đảo bút toán kế toán của chứng từ"))
    # UX-V23-03: yêu cầu cấp phát đã xuất kho — nói rõ hàng đã ra khỏi kho
    if doctype == "SC Dispensing Request" and doc.get("stock_entry"):
        out.insert(0, _("Đã xuất kho theo phiếu {0} — hủy phiếu xuất trước, yêu cầu sẽ về Đã duyệt").format(doc.stock_entry))
    if doctype == "SC Stock Entry" and (doc.get("purpose") or "").startswith("Dispensing Request "):
        out.append(_("Yêu cầu cấp phát {0} quay về Đã duyệt để xuất lại").format(doc.purpose[19:]))
    # UX-V50-07: chỉ gợi ý "Tạo bản sửa đổi" khi người dùng có nút đó (quyền lập mới)
    if doctype != "SC Inventory Count Sheet" and frappe.has_permission(doctype, "create"):
        out.append(_("Chứng từ chuyển sang Đã hủy, không sửa lại được — muốn làm lại bấm \"Tạo bản sửa đổi\" trên chứng từ đã hủy"))
    else:
        out.append(_("Chứng từ chuyển sang Đã hủy, không sửa lại được"))
    return out


def _roles_with(doctype, ptype):
    """UX-V25-01: thông báo thiếu quyền nêu vai trò có quyền (tên tiếng Việt)."""
    from supplycore.utils.approval import role_label

    tbl = "Custom DocPerm" if frappe.db.exists("Custom DocPerm", {"parent": doctype}) else "DocPerm"
    roles = sorted({r for r in frappe.get_all(tbl, filters={"parent": doctype, "permlevel": 0, ptype: 1}, pluck="role")
                    if r not in ("System Manager", "Administrator")})
    return ", ".join(role_label(r) for r in roles) or _("Quản trị hệ thống")


def _tr_received(tr):
    rc = frappe.db.get_value("SC Transfer Request", tr, "sc_transfer_receipt") if tr else None
    return rc if rc and frappe.db.get_value("SC Transfer Receipt", rc, "docstatus") == 1 else None


@frappe.whitelist()
def cancel_block(doctype, name):
    """UX-V40-07: chứng từ bị chặn hủy theo thiết kế → giao diện ẩn nút Hủy và hiện lý do."""
    frappe.has_permission(doctype, "read", doc=name, throw=True)
    return _cancel_block(doctype, frappe.get_doc(doctype, name))


def _cancel_block(doctype, doc):
    # UX-RT-G4-04: kỳ khóa sổ chỉ Kế toán trưởng / quản trị hủy — vai khác không thấy nút Hủy
    if doctype == "SC Period Closing":
        from supplycore.utils.period_lock import LOCK_ROLES
        if frappe.session.user != "Administrator" and not LOCK_ROLES & set(frappe.get_roles()):
            return _("Chỉ Kế toán trưởng hủy / mở lại kỳ khóa sổ.")
    # UX-R5-G3-02: biên bản đối chiếu công nợ đã chốt — chỉ Kế toán trưởng (hoặc người được ủy quyền KTT) hủy
    if doctype == "SC Supplier Reconciliation":
        from supplycore.utils.supplier_recon import _can_sign
        if not _can_sign():
            return _("Chỉ Kế toán trưởng hủy biên bản đối chiếu công nợ đã chốt.")
    # UX-V70-09: phiếu kiểm kê còn phiếu đối soát nháp — báo ngay trong hộp thoại, không đợi bấm Hủy
    if doctype == "SC Inventory Count Sheet" and doc.get("stock_reconciliation"):
        _sr = frappe.db.get_value("SC Stock Reconciliation", doc.stock_reconciliation, ["docstatus", "status"], as_dict=True)
        if _sr and _sr.docstatus == 0 and _sr.status != "Rejected":
            return _("Còn phiếu điều chỉnh tồn {0} (nháp) lập từ phiếu kiểm kê này — Trưởng phòng VT từ chối hoặc xóa phiếu đó trước.").format(
                doc.stock_reconciliation)
    # UX-V85-01: biên bản kiểm nhập còn hóa đơn mua ghi sổ — báo ngay trong hộp thoại
    if doctype == "SC Receiving Inspection Record":
        prs = list({r.purchase_receipt for r in doc.items if r.get("purchase_receipt")})
        pis = frappe.get_all("SC Purchase Invoice", filters={"purchase_receipt": ["in", prs], "docstatus": 1,
                             "is_debit_note": 0, "is_credit_note": 0}, pluck="name") if prs else []
        if pis:
            return _("Hóa đơn mua {0} lập theo biên bản này đang ghi sổ — hủy hóa đơn trước (Trưởng phòng VT).").format(", ".join(pis))
    # UX-V70-09: phiếu nhập còn phiếu trả NCC hiệu lực
    if doctype == "SC Purchase Receipt" and not doc.get("is_return"):
        _ret = frappe.db.get_value("SC Purchase Receipt", {"return_against": doc.name, "docstatus": 1}, "name")
        if _ret:
            return _("Phiếu nhập đã có phiếu trả NCC {0} — hủy phiếu trả trước.").format(_ret)
    # UX-V58-05: phiếu đếm thuộc đợt còn hiệu lực — hủy qua đợt
    if doctype == "SC Inventory Count Sheet" and doc.get("campaign") \
            and frappe.db.get_value("SC Stock Count Campaign", doc.campaign, "status") != "Đã hủy":
        return _("Phiếu đếm thuộc đợt kiểm kê {0} — hủy qua nút \"Hủy đợt\" trên đợt.").format(doc.campaign)
    # UX-V49-06: phiếu nhập còn biên bản kiểm nhập hiệu lực → báo ngay trong hộp thoại
    if doctype == "SC Purchase Receipt" and not doc.get("is_return"):
        rir = (frappe.db.sql("""SELECT r.name FROM `tabSC Receiving Inspection Record` r
            JOIN `tabSC Inspection Record Receipt` x ON x.parent = r.name
            WHERE x.purchase_receipt = %s AND r.docstatus = 1 LIMIT 1""", doc.name) or [[None]])[0][0]
        if rir:
            return _("Phiếu nhập đã có biên bản kiểm nhập {0} (hàng đã chuyển vào kho sử dụng) — hủy biên bản {0} trước, "
                     "rồi mới hủy phiếu nhập.").format(rir)
    # UX-V40-07: kho nhận đã xác nhận nhận hàng → cả phiếu xuất chuyển và yêu cầu chuyển đều không hủy
    if doctype == "SC Stock Entry" and _tr_received(doc.get("transfer_request")):
        return _("Kho nhận đã xác nhận nhận hàng ({0}) — không hủy; chênh lệch xử lý bằng phiếu điều chỉnh hoặc phiếu chuyển trả.").format(
            _tr_received(doc.transfer_request))
    if doctype == "SC Transfer Request" and _tr_received(doc.name):
        return _("Kho nhận đã xác nhận nhận hàng ({0}) — yêu cầu chuyển kho đã hoàn tất, không hủy; muốn trả lại hàng thì lập yêu cầu chuyển ngược.").format(
            _tr_received(doc.name))
    if doctype == "SC Stock Entry":
        for dt, label in (("SC Transfer Receipt", _("phiếu xác nhận nhận hàng")),
                          ("SC Receiving Inspection Record", _("biên bản kiểm nhập"))):
            owner = frappe.db.get_value(dt, {"docstatus": 1, "stock_entries": ["like", f'%"{doc.name}"%']}, "name")
            if owner:
                return _("Phiếu kho do {0} {1} sinh ra — không hủy riêng; xử lý chênh lệch bằng chứng từ đó.").format(label, owner)
    if doctype == "SC Transfer Request" and doc.get("stock_entry") \
            and frappe.db.get_value("SC Stock Entry", doc.stock_entry, "docstatus") == 1:
        return _("Đã có phiếu kho {0} — hủy phiếu kho trước, sau đó mới hủy yêu cầu chuyển kho.").format(doc.stock_entry)
    if doctype == "SC Cabinet Replenishment" and doc.get("linked_transfer"):
        se = frappe.db.get_value("SC Transfer Request", doc.linked_transfer, "stock_entry")
        if se and frappe.db.get_value("SC Stock Entry", se, "docstatus") == 1:
            return _("Kho đã xuất hàng ({0}) — không hủy được phiếu bù.").format(se)
    if doctype == "SC Stock Reconciliation" and doc.get("count_sheet"):  # UX-V37-03
        camp = frappe.db.get_value("SC Inventory Count Sheet", doc.count_sheet, "campaign")
        if camp and frappe.db.get_value("SC Stock Count Campaign", camp, "docstatus") == 1:
            return _("Phiếu điều chỉnh theo biên bản đợt kiểm kê {0} đã hoàn tất — không hủy riêng.").format(camp)
    # UX-V45-06: báo giá còn phiếu so sánh / đơn mua hiệu lực tham chiếu
    if doctype == "SC Supplier Quotation":
        cmp_ = frappe.db.sql("""SELECT DISTINCT c.name FROM `tabSC Quotation Comparison` c LEFT JOIN `tabSC Quotation Comparison Row` r
            ON r.parent = c.name WHERE c.docstatus = 1 AND (r.supplier_quotation = %(q)s OR c.selected_quotation = %(q)s)""", {"q": doc.name})
        po = frappe.db.sql("""SELECT DISTINCT i.parent FROM `tabSC Purchase Order Item` i JOIN `tabSC Purchase Order` p ON p.name = i.parent
            WHERE p.docstatus = 1 AND i.sc_supplier_quotation = %s""", doc.name)
        if cmp_ or po:
            refs = ", ".join([r[0] for r in cmp_] + [r[0] for r in po])
            return _("Báo giá đang được dùng ở {0} — hủy các chứng từ đó trước (đơn mua, phiếu so sánh).").format(refs)
    # UX-V44-04: phụ lục đã hiệu lực không hủy; hợp đồng có phụ lục hiệu lực → thanh lý bằng phụ lục loại Thanh lý
    if doctype == "SC Contract Amendment":
        # UX-R12-G1-01: phụ lục "Thêm mặt hàng" hủy được khi các dòng thêm chưa có đơn / lệnh gọi hàng (như before_cancel)
        from supplycore.utils.contract_amendment import ADD_TYPE, added_line_orders
        if doc.get("amendment_type") == ADD_TYPE:
            used = added_line_orders(doc)
            if not used:
                return None
            return _("Các mặt hàng phụ lục {0} thêm đã được đặt hàng ({1}) — không hủy được phụ lục. Xóa / hủy các chứng từ đó trước, "
                     "hoặc lập phụ lục \"Đổi số lượng\" để giảm khối lượng.").format(doc.get("amendment_no") or doc.name, ", ".join(used[:10]))
        return _("Phụ lục đã có hiệu lực không hủy được — lập phụ lục khác để điều chỉnh (hoặc phụ lục Thanh lý để chấm dứt hợp đồng).")
    if doctype == "Framework Contract":
        am = frappe.db.get_value("SC Contract Amendment", {"framework_contract": doc.name, "docstatus": 1}, "name")
        if am:
            return _("Hợp đồng đã có phụ lục {0} hiệu lực — không hủy; muốn chấm dứt thì lập phụ lục loại \"Thanh lý\".").format(am)
    if doctype == "SC Transfer Receipt":
        return _("Phiếu xác nhận nhận hàng không hủy — chênh lệch xử lý bằng phiếu điều chỉnh hoặc phiếu chuyển trả.")
    return None


@frappe.whitelist(methods=["POST"])
def amend_doc(doctype, name):
    """UX-V23-05: lập bản sửa đổi nháp từ chứng từ đã hủy (amended_from)."""
    src = frappe.get_doc(doctype, name)
    src.check_permission("read")
    if src.docstatus != 2:
        frappe.throw(_("Chỉ tạo bản sửa đổi từ chứng từ đã hủy"))
    if not frappe.has_permission(doctype, "create"):
        frappe.throw(_("Không có quyền tạo {0}. Vai trò được tạo: {1}").format(_(doctype), _roles_with(doctype, "create")),
                     frappe.PermissionError)
    if frappe.get_meta(doctype).has_field("amended_from"):
        existing = frappe.db.get_value(doctype, {"amended_from": name, "docstatus": ["<", 2]}, "name")
        if existing:
            return {"name": existing}
    new = frappe.copy_doc(src)
    if new.meta.has_field("amended_from"):
        new.amended_from = name
    new.docstatus = 0
    new.insert()
    return {"name": new.name}


def _linked_receipts(name):
    """HDND-C-09: liên kết hai chiều giữa phiếu nhập / phiếu trả NCC / phiếu nhập hàng đổi."""
    me = frappe.db.get_value("SC Purchase Receipt", name, ["return_against", "replacement_pr"], as_dict=True) or {}
    rel = []
    if me.get("return_against"):
        rel.append((me.return_against, _("Phiếu nhập gốc")))
    if me.get("replacement_pr"):
        rel.append((me.replacement_pr, _("Phiếu nhập hàng đổi")))
    for n in frappe.get_all("SC Purchase Receipt", filters={"replacement_pr": name}, pluck="name"):
        rel.append((n, _("Đổi cho phiếu trả")))
    for n in frappe.get_all("SC Purchase Receipt", filters={"return_against": name, "is_return": 1}, pluck="name"):
        rel.append((n, _("Phiếu trả NCC")))
    if not rel:
        return []
    rows = {r.name: r for r in _scoped_list("SC Purchase Receipt", filters={"name": ["in", [n for n, _l in rel]]},
                                            fields=["name", "posting_date", "supplier_name", "return_status", "docstatus"],
                                            limit=50)}
    out = []
    for n, label in rel:
        if n in rows:
            r = rows[n]
            out.append({"name": n, "relation": label, "posting_date": r.posting_date, "supplier_name": r.supplier_name,
                        "return_status": r.return_status, "docstatus": r.docstatus})
    return out


@frappe.whitelist()
def related_docs(doctype, name):
    """Trả related/reverse-link docs cho 1 doc cụ thể.

    Mapping mỗi doctype → related queries:
    - Framework Contract → POs link FC + items
    - SC Purchase Order → PRs + PIs + MR liên quan
    - SC Purchase Receipt → QIs + Batches + PI
    - SC Quality Inspection → PR + Item
    - SC Item → Batches + recent SLE
    - SC Batch → SLE + Recall + Trace movements
    - SC Patient → recent PDs
    - SC Dispensing Request → PD generated
    """
    out = {}
    if not frappe.has_permission(doctype, "read", doc=name):
        frappe.throw(_("Không có quyền đọc {0}").format(doctype), frappe.PermissionError)

    if doctype == "Framework Contract":
        out["purchase_orders"] = _scoped_list("SC Purchase Order",
            filters={"framework_contract": name},
            fields=["name", "transaction_date", "supplier_name", "grand_total", "status", "docstatus"],  # UX-V63-08
            order_by="transaction_date desc", limit=20)

    elif doctype == "SC Purchase Order":
        out["material_requests"] = frappe.db.get_all("SC Material Request Item",
            filters={"po": name} if frappe.db.has_column("SC Material Request Item", "po") else {},
            fields=["parent"], limit=10) if frappe.db.has_column("SC Material Request Item", "po") else []
        out["purchase_receipts"] = _scoped_list("SC Purchase Receipt",
            filters={"purchase_order": name},
            fields=["name", "posting_date", "supplier_name", "is_return", "qc_status", "docstatus"],  # UX-V62-08
            order_by="posting_date desc", limit=20)

    elif doctype == "SC Purchase Receipt":
        out["quality_inspections"] = _scoped_list("SC Quality Inspection",
            filters={"purchase_receipt": name},
            fields=["name", "inspection_date", "item", "supplier", "batch", "overall_status", "docstatus"],
            order_by="inspection_date desc", limit=50)
        # Batches từ PR Item
        out["batches"] = frappe.db.sql("""
            SELECT DISTINCT pri.batch_no AS name, b.item, b.supplier, b.expiry_date, b.qc_status
            FROM `tabSC Purchase Receipt Item` pri
            LEFT JOIN `tabSC Batch` b ON b.name = pri.batch_no
            WHERE pri.parent = %s AND pri.batch_no IS NOT NULL
        """, name, as_dict=True)
        out["purchase_invoices"] = _scoped_list("SC Purchase Invoice",
            filters={"purchase_receipt": name},
            fields=["name", "invoice_date", "supplier", "grand_total", "outstanding_amount", "status", "docstatus"],
            limit=10)
        out["linked_receipts"] = _linked_receipts(name)  # HDND-C-09: phiếu trả ↔ phiếu nhập hàng đổi (hai chiều)

    elif doctype == "SC Purchase Invoice":  # UX-V64-10
        # UX-R9-G4-09: hóa đơn gộp nhiều PO / phiếu nhập — liệt kê đủ theo dòng (po_item_ref / pr_item_ref)
        from supplycore.utils.printing import sc_pi_links
        lk = sc_pi_links(name)
        out["purchase_orders"] = _scoped_list("SC Purchase Order", filters={"name": ["in", lk.pos]},
            fields=["name", "transaction_date", "supplier_name", "grand_total", "status", "docstatus"], limit=50) if lk.pos else []
        out["purchase_receipts"] = _scoped_list("SC Purchase Receipt", filters={"name": ["in", lk.prs]},
            fields=["name", "posting_date", "supplier_name", "is_return", "qc_status", "docstatus"], limit=50) if lk.prs else []
        pes = frappe.get_all("SC Payment Reference", filters={"purchase_invoice": name, "parenttype": "SC Payment Entry"},
                             pluck="parent", distinct=True)
        out["payment_entries"] = _scoped_list("SC Payment Entry", filters={"name": ["in", pes]},
            fields=["name", "payment_date", "amount", "payment_method", "status", "docstatus"], limit=20) if pes else []

    elif doctype == "SC Quality Inspection":
        # Trả PR + Item info qua get_doc
        pass

    elif doctype == "SC Item":
        out["batches"] = _scoped_list("SC Batch",
            filters={"item": name, "disabled": 0},
            fields=["name", "supplier", "supplier_batch_no", "manufacturing_date",
                     "expiry_date", "qc_status", "blocked"],
            order_by="expiry_date asc", limit=50)
        # Stock balance per warehouse
        out["stock_balance"] = frappe.db.sql("""
            SELECT warehouse, COALESCE(SUM(qty_change), 0) AS qty,
                   COALESCE(SUM(qty_change * valuation_rate), 0) AS value
            FROM `tabSC Stock Ledger Entry`
            WHERE item = %s AND is_cancelled = 0{wh}
            GROUP BY warehouse
            HAVING qty > 0
            ORDER BY qty DESC
        """.replace("{wh}", warehouse_condition("warehouse")), name, as_dict=True)
        out["recent_movements"] = _scoped_list("SC Stock Ledger Entry",
            filters={"item": name, "is_cancelled": 0},
            fields=["name", "posting_date", "warehouse", "batch", "qty_change",
                     "balance_qty", "voucher_type", "voucher_no"],
            order_by="creation desc", limit=20)

    elif doctype == "SC Batch":
        out["movements"] = _scoped_list("SC Stock Ledger Entry",
            filters={"batch": name, "is_cancelled": 0},
            fields=["name", "posting_date", "warehouse", "qty_change", "balance_qty",
                     "voucher_type", "voucher_no"],
            order_by="creation desc", limit=50)
        out["recalls"] = _scoped_list("SC Recall Notice",
            filters={"batch_no": name},
            fields=["name", "recall_date", "severity", "status", "docstatus"],
            limit=5)
        out["stock_balance"] = frappe.db.sql("""
            SELECT warehouse, COALESCE(SUM(qty_change), 0) AS qty
            FROM `tabSC Stock Ledger Entry`
            WHERE batch = %s AND is_cancelled = 0{wh}
            GROUP BY warehouse
            HAVING qty > 0
        """.replace("{wh}", warehouse_condition("warehouse")), name, as_dict=True)

    elif doctype == "SC Patient":
        out["dispensings"] = _scoped_list("SC Patient Dispensing",
            filters={"patient": name, "docstatus": 1},
            fields=["name", "dispensing_date", "ward", "total_cost", "patient_pays"],
            order_by="dispensing_date desc", limit=20)

    elif doctype == "SC Dispensing Request":
        out["patient_dispensings"] = _scoped_list("SC Patient Dispensing",
            filters={"dispensing_request": name},
            fields=["name", "dispensing_date", "patient", "patient_name", "total_cost"],
            limit=10)
        # UX-R6-G1-08: cấp nhiều lần → liệt kê mọi phiếu xuất của yêu cầu (trường "Phiếu kho" chỉ giữ phiếu gần nhất)
        out["stock_entries"] = _scoped_list("SC Stock Entry", filters={"purpose": f"Dispensing Request {name}"},
            fields=["name", "posting_date", "from_warehouse", "total_qty", "total_value", "docstatus"],
            order_by="creation asc", limit=50)

    elif doctype == "SC Patient Dispensing":  # UX-R6-G1-08: phiếu cấp người bệnh lấy dòng từ mọi phiếu xuất của yêu cầu
        dr = frappe.db.get_value("SC Patient Dispensing", name, "dispensing_request")
        out["stock_entries"] = _scoped_list("SC Stock Entry", filters={"purpose": f"Dispensing Request {dr}", "docstatus": 1},
            fields=["name", "posting_date", "from_warehouse", "total_qty", "total_value", "docstatus"],
            order_by="creation asc", limit=50) if dr else []

    elif doctype == "SC Supplier":
        out["framework_contracts"] = _scoped_list("Framework Contract",
            filters={"supplier": name},
            fields=["name", "contract_number", "valid_from", "valid_to", "total_value",
                     "remaining_value", "status"],
            limit=20)
        out["purchase_orders"] = _scoped_list("SC Purchase Order",
            filters={"supplier": name, "docstatus": 1},
            fields=["name", "transaction_date", "grand_total", "status"],
            order_by="transaction_date desc", limit=10)

    elif doctype == "SC Warehouse":
        # Tồn kho tại warehouse này — top 30 items
        out["stock_balance"] = frappe.db.sql("""
            SELECT sle.item, i.item_name, sle.batch,
                   COALESCE(SUM(sle.qty_change), 0) AS qty,
                   COALESCE(SUM(sle.qty_change * sle.valuation_rate), 0) AS value,
                   b.expiry_date, b.qc_status
            FROM `tabSC Stock Ledger Entry` sle
            LEFT JOIN `tabSC Item` i ON i.name = sle.item
            LEFT JOIN `tabSC Batch` b ON b.name = sle.batch
            WHERE sle.warehouse = %s AND sle.is_cancelled = 0
            GROUP BY sle.item, sle.batch
            HAVING qty > 0
            ORDER BY value DESC LIMIT 30
        """, name, as_dict=True)
        out["recent_movements"] = _scoped_list("SC Stock Ledger Entry",
            filters={"warehouse": name, "is_cancelled": 0},
            fields=["name", "posting_date", "item", "batch", "qty_change",
                     "voucher_type", "voucher_no"],
            order_by="creation desc", limit=15)

    elif doctype == "SC Recall Notice":
        # UX-R2-G2-07: cột "Số chứng từ" hiện số chứng từ gốc (không phải mã dòng nội bộ), trạng thái tiếng Việt ở frontend
        out["affected_items"] = frappe.db.sql("""SELECT
                CASE WHEN voucher_type = 'Stock Balance' OR IFNULL(voucher_no, '') IN ('', '—') THEN 'Tồn kho hiện tại'
                     ELSE voucher_no END AS voucher_no,
                warehouse, department, patient, qty_dispensed, recovered_qty, destroyed_qty, status
            FROM `tabSC Recall Affected Item` WHERE parent = %s ORDER BY idx LIMIT 50""", name, as_dict=True)

    # UX-V63-08: khối liên quan hiện tên NCC thay cho mã
    for rows in out.values():
        if isinstance(rows, list) and rows and isinstance(rows[0], dict) and "supplier" in rows[0] and "supplier_name" not in rows[0]:
            for r in rows:
                sup = r.pop("supplier", None)
                r["supplier_name"] = frappe.get_cached_value("SC Supplier", sup, "supplier_name") if sup else None
    return out


@frappe.whitelist()
def stock_balance(item=None, warehouse=None, batch=None, item_group=None):
    """UC-16: tồn kho per item/warehouse/batch. Aggregate SLE. F02: chỉ kho trong phạm vi."""
    from supplycore.utils.guards import technical_only
    if technical_only():  # UX-R3-G2-09: tài khoản tích hợp không xem tồn kho / giá trị
        frappe.throw(_("Tài khoản tích hợp không xem tồn kho"), frappe.PermissionError)
    from supplycore.utils.stock_count import blind_condition
    conds = ["sle.is_cancelled = 0" + warehouse_condition("sle.warehouse") + blind_condition("sle.warehouse")]  # UX-D4-12
    params = {}
    if item:
        conds.append("sle.item = %(item)s"); params["item"] = item
    if warehouse:
        conds.append("sle.warehouse = %(wh)s"); params["wh"] = warehouse
    if batch:  # UX-R07: gõ một phần mã lô cũng ra
        conds.append("sle.batch LIKE %(batch)s"); params["batch"] = f"%{batch.strip()}%"
    if item_group:
        conds.append("i.item_group = %(g)s"); params["g"] = item_group

    rows = frappe.db.sql(f"""
        SELECT sle.item, i.item_name, sle.warehouse, sle.batch,
               COALESCE(SUM(sle.qty_change), 0) AS qty,
               COALESCE(SUM(sle.qty_change * sle.valuation_rate), 0) AS value,
               b.expiry_date, b.qc_status, b.blocked, b.sc_batch_status,
               IFNULL(w.sc_warehouse_role, 'Bình thường') AS warehouse_role,
               MIN(CASE WHEN sle.qty_change > 0 THEN sle.posting_date END) AS received_date,
               b.supplier, sup.supplier_name
        FROM `tabSC Stock Ledger Entry` sle
        LEFT JOIN `tabSC Item` i ON i.name = sle.item
        LEFT JOIN `tabSC Batch` b ON b.name = sle.batch
        LEFT JOIN `tabSC Supplier` sup ON sup.name = b.supplier
        LEFT JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        WHERE {' AND '.join(conds)}
        GROUP BY sle.item, sle.warehouse, sle.batch
        HAVING ABS(qty) > 0.000001 OR ABS(value) > 0.5
        ORDER BY i.item_name, sle.warehouse, b.expiry_date ASC
        LIMIT 1000
    """, params, as_dict=True)
    # UX-V13-01: xuất không ghi lô trừ vào lô theo FEFO — tổng khớp sổ kho / R-02
    # UX-V57-06: số theo lô đúng sổ kho (không dồn phần xuất không ghi lô vào lô theo FEFO). Phần âm không lô hiện riêng,
    # đánh dấu loose_negative để giao diện ghi rõ "xuất không ghi lô — chờ gán lô"; tổng theo kho vẫn khớp sổ.
    rows = [r for r in rows if abs(flt(r.get("qty"))) > 1e-6 or abs(flt(r.get("value"))) > 0.5][:500]
    from supplycore.utils.stock_reports import value_negative
    value_negative(rows)  # UX-D5-13
    for r in rows:
        if not r.get("batch") and flt(r.get("qty")) < 0:
            r["loose_negative"] = 1
        elif not r.get("batch") and abs(flt(r.get("qty"))) <= 1e-6:
            r["value_residual"] = 1  # UX-V58-10: còn chênh lệch giá trị, không còn số lượng
    # L21/T09: đánh dấu tồn KHẢ DỤNG = đã QC Đạt và KHÔNG bị khoá. Lô chưa QC
    # (Pending/NULL), Không đạt (Rejected), Có điều kiện (Conditional) hoặc bị
    # khoá KHÔNG tính vào tồn khả dụng — frontend cộng riêng để không thổi phồng
    # tồn. Vẫn trả về mọi dòng để hiển thị nhóm riêng kèm badge trạng thái.
    from supplycore.utils.batch_status import LOCK_STATUSES, NORMAL, PENDING, QUARANTINE, TO_DESTROY, IN_TRANSIT, AVAILABLE
    role_status = {PENDING: PENDING, QUARANTINE: QUARANTINE, TO_DESTROY: TO_DESTROY, IN_TRANSIT: IN_TRANSIT}
    for r in rows:
        # UX-R04: trạng thái hiển thị theo LÔ-KHO (F23-E1). Trạng thái lô là mức xấu nhất mọi kho — 1 chai hỏng
        # vào kho Biệt trữ khiến mọi dòng của lô hiện "Biệt trữ". Chỉ trạng thái khóa (thu hồi, tạm khóa…) áp cả lô.
        lot = r.get("sc_batch_status")
        # UX-V71-05: lô cả lô đang Biệt trữ / Chờ kiểm nhập (không phải bán phần) → giữ trạng thái lô, không khả dụng —
        # cùng định nghĩa "lô dùng được" với yêu cầu cấp phát / phiếu xuất (lô bán phần vẫn giữ Khả dụng ở batch_status._set_partial)
        if r.get("batch") and lot and lot != AVAILABLE and lot not in LOCK_STATUSES and r.get("warehouse_role") == NORMAL:
            from supplycore.utils.batch_status import lot_status_at
            _st = lot_status_at(r["batch"], r["warehouse"], lot)
            if _st != AVAILABLE:
                r["sc_batch_status"] = _st
                r["lot_status"] = lot
                r["available"] = 0
                continue
        if lot not in LOCK_STATUSES and r.get("batch"):
            if r.get("warehouse_role") != NORMAL:
                r["sc_batch_status"] = role_status.get(r.get("warehouse_role"), lot)
            else:
                r["sc_batch_status"] = PENDING if r.get("qc_status") == "Pending" else AVAILABLE
        r["lot_status"] = lot  # trạng thái cả lô — trang chi tiết lô
        # F23-BR03: hàng ở kho tạm vẫn trong tồn kế toán nhưng là cột Không khả dụng
        # UX-V72-02: KCS "Có điều kiện" là dùng được — cùng định nghĩa với cấp phát / FEFO / phiếu xuất
        from supplycore.utils.batch_status import qc_usable  # UX-R9-G2-01: một định nghĩa "QC dùng được"
        r["available"] = 1 if (r.get("batch") and qc_usable(r.get("qc_status")) and not r.get("blocked")
                               and r.get("warehouse_role") == "Bình thường") else 0
        # UX-V73-07: dòng không lô — vật tư không quản lý lô thì dùng được ở kho thường; vật tư quản lý lô
        # thì là tồn "chưa gắn lô" (phiếu xuất cấp phát không xuất được) — gắn nhãn để người xem biết vì sao không khả dụng
        if not r.get("batch") and flt(r.get("qty")) > 0:
            if frappe.get_cached_value("SC Item", r.get("item"), "has_batch_no"):
                r["loose_no_batch"] = 1
            elif r.get("warehouse_role") == "Bình thường":
                r["available"] = 1
    # UX-V17-02: vị trí (kệ) đang cất theo lô-kho
    if rows:
        # UX-R8-G2-01: cùng cách tính tồn ô (lot_bin_splits) — không cộng thô sổ kho theo ô (xuất không ghi ô)
        from supplycore.m4_wms.doctype.bin_location.bin_location import lot_bin_splits
        from supplycore.utils.printing import fmt_qty  # 7,5 — dấu phẩy thập phân (R8-G2-07)
        bins = {}
        for key, g in lot_bin_splits(items=list({r["item"] for r in rows})).items():
            for b, q in sorted(g["bins"].items(), key=lambda x: x[0]):
                code = frappe.get_cached_value("Bin Location", b, "bin_code") or b
                bins.setdefault(key, []).append(f"{code} ({fmt_qty(q)})")
        for r in rows:
            # UX-V59-10: dòng không còn số lượng / xuất không ghi lô — không hiện vị trí
            r["bins"] = "" if flt(r.get("qty")) <= 1e-6 else ", ".join(bins.get((r["item"], r["warehouse"], r.get("batch") or ""), []))
    return rows


@frappe.whitelist()
def items_in_warehouse(warehouse=None):
    """Danh sách MÃ vật tư CÓ TỒN (>0) trong 1 kho — để giới hạn dropdown vật tư
    ở phiếu chuyển kho / cấp phát chỉ hiện VT thực sự đang có trong kho nguồn.
    Trả list[str] mã item; rỗng nếu kho không truyền hoặc không có tồn."""
    if not warehouse:
        return []
    from supplycore.utils.guards import stock_hidden
    if stock_hidden(warehouse):  # UX-R9-G2-03: tích hợp → 403; ngoài phạm vi / kho đang đếm mù → []
        return []
    # UX-V99-03: theo từng lô — vật tư còn lô dương vẫn hiện dù tổng cả mã âm vì một lô âm (dữ liệu sai)
    rows = frappe.db.sql(f"""
        SELECT DISTINCT t.item FROM (
            SELECT sle.item, IFNULL(sle.batch, '') b, SUM(sle.qty_change) q
            FROM `tabSC Stock Ledger Entry` sle
            WHERE sle.warehouse = %(wh)s AND sle.is_cancelled = 0{warehouse_condition("sle.warehouse")}
            GROUP BY sle.item, IFNULL(sle.batch, '')
        ) t WHERE t.q > 0
    """, {"wh": warehouse})
    return [r[0] for r in rows]


@frappe.whitelist()
def warehouse_stock_for_item(warehouse, item=None):
    """List batches của item (hoặc tất cả) trong warehouse với bin + qty.
    UC-18: hỗ trợ TR form khi user chọn item → hiện tồn + bin.
    """
    if not warehouse:
        return []
    from supplycore.utils.guards import stock_hidden
    # UX-R9-G2-03: hàng rào chung — tích hợp → 403; ngoài phạm vi / kho đang đếm mù (D4-12) → không trả dòng nào
    # (trước chỉ ẩn SL nhưng vẫn lộ danh sách lô còn tồn)
    if stock_hidden(warehouse):
        return []
    _blind = False
    conds = ["sle.warehouse = %(wh)s", "sle.is_cancelled = 0" + warehouse_condition("sle.warehouse")]
    params = {"wh": warehouse}
    if item:
        conds.append("sle.item = %(item)s")
        params["item"] = item
    # UX-R01: tồn tính theo lô-kho, KHÔNG theo kệ — phiếu xuất ghi sổ không kèm kệ nên gộp theo kệ làm
    # lô đã xuất hết vẫn hiện số nhập ban đầu. Kệ chỉ để tham khảo (kệ đã từng nhập lô). Cùng nguồn với
    # SCStockLedgerEntry.get_available_qty — lô chờ QC / bị khóa hiện nhưng không chọn được.
    rows = frappe.db.sql(f"""
        SELECT sle.item, i.item_name, i.uom, sle.batch,
               GROUP_CONCAT(DISTINCT CASE WHEN sle.qty_change > 0 THEN sle.bin_location END) AS bin_location,
               GROUP_CONCAT(DISTINCT CASE WHEN sle.qty_change > 0 THEN IFNULL(bl.bin_code, sle.bin_location) END) AS bin_code,  -- UX-V72-06
               COALESCE(SUM(sle.qty_change), 0) AS qty,
               MIN(sle.posting_date) AS received_date,
               b.expiry_date, b.qc_status, b.sc_batch_status,
               CASE WHEN IFNULL(b.blocked, 0) = 1 OR b.qc_status IN ('Pending', 'Rejected') THEN 1 ELSE 0 END AS blocked,
               -- UX-V70-10: trạng thái lô trả về để bảng đánh dấu "không xuất" (vẫn chọn được cho chuyển kho / hủy)
               i.safety_stock
        FROM `tabSC Stock Ledger Entry` sle
        LEFT JOIN `tabSC Item` i ON i.name = sle.item
        LEFT JOIN `tabSC Batch` b ON b.name = sle.batch
        LEFT JOIN `tabBin Location` bl ON bl.name = sle.bin_location
        WHERE {' AND '.join(conds)}
        GROUP BY sle.item, sle.batch
        HAVING qty > 0
        ORDER BY b.expiry_date ASC, sle.batch
    """, params, as_dict=True)
    # UX-V71: trạng thái lô theo đúng kho này (lô biệt trữ một phần ở kho tạm thì phần ở kho thường vẫn Khả dụng)
    from supplycore.utils import batch_status as _bs
    from supplycore.utils.batch_status import lot_status_at
    normal_wh = _bs.wh_role(warehouse) == _bs.NORMAL
    # UX-R11-G2-03: cột Vị trí lấy ô đang còn hàng (lot_bin_splits — cùng nguồn Tồn kho / FEFO), không mọi ô từng xếp
    if rows:
        from supplycore.m4_wms.doctype.bin_location.bin_location import lot_bin_splits, ordered_bins
        from supplycore.utils.printing import fmt_qty
        _splits = lot_bin_splits(items=list({r.item for r in rows}), warehouse=warehouse)
        for r in rows:
            g = _splits.get((r.item, warehouse, r.batch or "")) or {"bins": {}}
            parts = [(b, q) for b, q in ordered_bins(g["bins"]) if q > 1e-9]
            r["bin_location"] = ",".join(b for b, _q in parts) or None
            r["bin_code"] = ", ".join("{0} ({1})".format(frappe.get_cached_value("Bin Location", b, "bin_code") or b, fmt_qty(q))
                                      for b, q in parts) or None
    for r in rows:
        if r.get("batch") and r.get("sc_batch_status"):
            r["sc_batch_status"] = lot_status_at(r["batch"], warehouse, r["sc_batch_status"])
            # UX-V87-07: lô đang Biệt trữ / Tạm khóa / Thu hồi / Chờ hủy tại kho thường → không cho chọn để chuyển / xuất
            if normal_wh and r["sc_batch_status"] in (_bs.QUARANTINE,) + _bs.LOCK_STATUSES:
                r["blocked"] = 1
    if _blind:  # UX-R2-G2-04: giữ danh sách lô / thứ tự FEFO, ẩn số lượng
        for r in rows:
            r.update({"qty": None, "blind_count": 1})
    return rows


@frappe.whitelist()
def check_safety_after_transfer(warehouse, item, qty):
    """Kiểm tra nếu chuyển qty từ warehouse → tồn còn lại có dưới safety_stock không.
    Trả {current, after, safety_stock, below_safety, warning_msg}.
    """
    from supplycore.utils.guards import stock_hidden
    if stock_hidden(warehouse):  # UX-R9-G2-03: không lộ tồn kho ngoài phạm vi / đang đếm mù
        return {"current": None, "transfer_qty": flt(qty), "after_transfer": None, "safety_stock": None,
                "below_safety": False, "warning_msg": None, "hidden": 1}
    current = flt(frappe.db.sql("""
        SELECT COALESCE(SUM(qty_change), 0)
        FROM `tabSC Stock Ledger Entry`
        WHERE warehouse = %s AND item = %s AND is_cancelled = 0
    """, (warehouse, item))[0][0])
    safety = flt(frappe.db.get_value("SC Item", item, "safety_stock") or 0)
    after = current - flt(qty)
    below = safety > 0 and after < safety
    return {
        "current": current,
        "transfer_qty": flt(qty),
        "after_transfer": after,
        "safety_stock": safety,
        "below_safety": below,
        "warning_msg": f"⚠ Sau chuyển còn {after:.0f} < safety stock {safety:.0f}" if below else None,
    }


@frappe.whitelist()
def fefo_pick_guide(item, warehouse, qty_needed):
    """UC-17/UC-21: FEFO picking guide.
    Trả picking plan: lô nào lấy trước, bin nào, qty bao nhiêu.

    Sort batches by expiry_date ASC (first-expired-first-out).
    Skip blocked batches. Skip batches HD đã hết.
    """
    from supplycore.utils.guards import stock_hidden
    from supplycore.utils.printing import fmt_qty
    # UX-R8-G2-04 + UX-R9-G2-03: tài khoản tích hợp → 403; kho ngoài phạm vi / đang đếm mù → không lộ lô, ô, tồn
    _hidden = stock_hidden(warehouse)
    qty_needed = flt(qty_needed)
    if qty_needed <= 0:
        return {"error": _("Số lượng cần lấy phải lớn hơn 0"), "picks": [], "total_picked": 0}
    if _hidden:
        return {"item": item, "warehouse": warehouse, "qty_needed": qty_needed, "total_picked": 0,
                "shortage": qty_needed, "is_sufficient": False, "picks": [], "hidden": 1,
                "summary": _("Không xem được tồn của kho này (ngoài phạm vi phụ trách hoặc đang kiểm kê đếm mù)")}

    # UX-R8-G2-01: tồn theo LÔ ở kho (không cộng thô theo ô — xuất không ghi ô); ô lấy từ lot_bin_splits
    from supplycore.utils.batch_status import usable_qc_sql
    rows = frappe.db.sql(f"""
        SELECT sle.batch,
               COALESCE(SUM(sle.qty_change), 0) AS qty,
               b.expiry_date, b.qc_status, b.blocked,
               DATEDIFF(b.expiry_date, CURDATE()) AS days_left
        FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Batch` b ON b.name = sle.batch
        WHERE sle.warehouse = %s AND sle.item = %s AND sle.is_cancelled = 0
          AND b.disabled = 0
          AND COALESCE(b.blocked, 0) = 0
          AND {usable_qc_sql("b")}
          AND (b.expiry_date IS NULL OR b.expiry_date >= CURDATE())
        GROUP BY sle.batch, b.expiry_date, b.qc_status, b.blocked
        HAVING qty > 0
        ORDER BY b.expiry_date ASC, sle.batch
    """, (warehouse, item), as_dict=True)
    # UX-R9-G2-01: cùng định nghĩa "lô dùng được" với yêu cầu cấp phát / phiếu kho tự chọn FEFO (Đạt có điều kiện = dùng được;
    # lô biệt trữ / tạm khóa tại kho này thì không)
    from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import batch_usable
    rows = [r for r in rows if batch_usable(r["batch"], warehouse)]
    from supplycore.m4_wms.doctype.bin_location.bin_location import lot_bin_splits, ordered_bins
    splits = lot_bin_splits(items=[item], warehouse=warehouse) if rows else {}

    picks = []
    remaining = qty_needed
    for r in rows:
        if remaining <= 1e-9:
            break
        g = splits.get((item, warehouse, r["batch"])) or {"bins": {}, "unplaced": flt(r["qty"])}
        # hàng chưa xếp ô lấy trước (cùng quy tắc tồn ô), rồi tới từng ô
        # UX-R11-G2-01: thứ tự ô = ordered_bins (cùng quy tắc với phân bổ ô khi ghi sổ và _replay_bins)
        places = ([("", g["unplaced"])] if g["unplaced"] > 1e-9 else []) + ordered_bins(g["bins"])
        for b, avail in places:
            if remaining <= 1e-9:
                break
            pick_qty = min(flt(avail), remaining)
            code = (frappe.get_cached_value("Bin Location", b, "bin_code") or b) if b else _("(chưa xếp ô)")
            exp = formatdate(r["expiry_date"], "dd/MM/yyyy") if r["expiry_date"] else ""
            picks.append({
                "batch": r["batch"],
                "bin_location": code,
                "bin": b or None,
                "expiry_date": str(r["expiry_date"]) if r["expiry_date"] else None,
                "days_left": int(r["days_left"]) if r["days_left"] is not None else None,
                "available": flt(avail),
                "lot_qty": flt(r["qty"]),
                "pick_qty": pick_qty,
                "qc_status": r["qc_status"],
                "instruction": _("Lấy {0} từ lô {1} tại {2} (HD {3}, còn {4} ngày)").format(
                    fmt_qty(pick_qty), r["batch"], code, exp, r["days_left"]),
            })
            remaining -= pick_qty

    remaining = max(flt(remaining, 6), 0.0)
    total_picked = qty_needed - remaining
    n_lots = len({p["batch"] for p in picks})
    return {
        "item": item, "warehouse": warehouse,
        "qty_needed": qty_needed,
        "total_picked": total_picked,
        "shortage": remaining,
        "is_sufficient": remaining <= 1e-6,
        "picks": picks,
        "summary": (_("Đủ {0} / {1} qua {2} lô").format(fmt_qty(total_picked), fmt_qty(qty_needed), n_lots)
                    if remaining <= 1e-6
                    else _("⚠ THIẾU {0}: chỉ có {1} / {2}").format(fmt_qty(remaining), fmt_qty(total_picked), fmt_qty(qty_needed))),
    }


@frappe.whitelist()
def pending_putaway(warehouse=None, limit=50, placed=0):
    """List SLE recent (PR/SE Material Receipt) chưa có bin_location.
    UC: phiếu xếp hàng lên kệ.
    UX-V17-02: chỉ kho có khai vị trí (kho tạm / đang chuyển không xếp kệ); placed=1 → dòng đã xếp để xem / đổi vị trí.
    UX-V17-01: mỗi dòng hóa chất kèm blocked_bins {vị trí: lý do tương kỵ}.
    """
    from supplycore.m4_wms.api.quick_stock import QUICK_ROLES
    from supplycore.utils.guards import require
    require(QUICK_ROLES, _("xếp hàng lên kệ"))  # UX-R3-G2-11: như assign_bin
    from frappe.utils import cint
    conds = ["sle.qty_change > 0", "sle.is_cancelled = 0" + warehouse_condition("sle.warehouse"),
              "(sle.bin_location IS NOT NULL AND sle.bin_location != '')" if cint(placed)
              else "(sle.bin_location IS NULL OR sle.bin_location = '')",
              "sle.voucher_type IN ('SC Purchase Receipt', 'SC Stock Entry')",
              "EXISTS (SELECT 1 FROM `tabBin Location` bl WHERE bl.warehouse = sle.warehouse AND bl.enabled = 1)",
              # UX-V79: chỉ kho thường (kho tạm Chờ kiểm nhập / Biệt trữ / Cách ly không xếp kệ); lô Không đạt không xếp
              "IFNULL((SELECT w.sc_warehouse_role FROM `tabSC Warehouse` w WHERE w.name = sle.warehouse), 'Bình thường') = 'Bình thường'",
              "(sle.batch IS NULL OR sle.batch = '' OR IFNULL((SELECT bb.qc_status FROM `tabSC Batch` bb WHERE bb.name = sle.batch), '') != 'Rejected')"]
    params = {}
    if warehouse:
        conds.append("sle.warehouse = %(wh)s")
        params["wh"] = warehouse
    rows = frappe.db.sql(f"""
        SELECT sle.name AS sle_name, sle.posting_date,
               sle.item, i.item_name, sle.warehouse, sle.batch,
               sle.qty_change AS qty,
               sle.voucher_type, sle.voucher_no, sle.bin_location,
               b.expiry_date, b.qc_status, i.sc_is_chemical
        FROM `tabSC Stock Ledger Entry` sle
        LEFT JOIN `tabSC Item` i ON i.name = sle.item
        LEFT JOIN `tabSC Batch` b ON b.name = sle.batch
        WHERE {' AND '.join(conds)}
        ORDER BY sle.creation DESC
        LIMIT %(lim)s
    """, {**params, "lim": int(limit)}, as_dict=True)
    from supplycore.utils.chemical import bin_conflicts
    bins_of = {}
    for r in rows:
        r.blocked_bins = {}
        if not r.sc_is_chemical:
            continue
        if r.warehouse not in bins_of:
            bins_of[r.warehouse] = frappe.get_all("Bin Location", filters={"warehouse": r.warehouse, "enabled": 1}, pluck="name")
        for b in bins_of[r.warehouse]:
            if b == r.bin_location:
                continue
            c = bin_conflicts(r.item, b)
            if c:
                r.blocked_bins[b] = _("tương kỵ với {0}").format("; ".join(f"{o} ({', '.join(cls)})" for o, cls in c))
    return rows


@frappe.whitelist()
def assign_bin(assignments):
    """Bulk assign bin_location cho list SLE rows.
    Args: assignments = [{sle_name, bin_location}]
    """
    import json
    from supplycore.m4_wms.api.quick_stock import QUICK_ROLES
    from supplycore.utils.guards import require
    from supplycore.utils.scope import allowed_warehouses
    require(QUICK_ROLES, _("xếp hàng lên kệ"))  # UX-R2-G2-01: chỉ thủ kho / nhân viên kho / quản lý
    if isinstance(assignments, str):
        assignments = json.loads(assignments)
    whs = allowed_warehouses()
    updated, touched = 0, set()
    adding = {}  # UX-R2-G2-01: SL thêm vào từng vị trí trong lượt này (kiểm sức chứa)
    for a in assignments or []:
        if not (a.get("sle_name") and a.get("bin_location")):
            continue
        # Verify bin thuộc warehouse của SLE
        sle = frappe.db.get_value("SC Stock Ledger Entry", a["sle_name"],
            ["warehouse", "qty_change", "bin_location", "item"], as_dict=True)
        if not sle:
            continue
        if whs is not None and sle.warehouse not in whs:  # UX-R2-G2-01: phạm vi kho
            frappe.throw(_("{0} nằm ngoài phạm vi kho được giao cho tài khoản của anh/chị").format(wh_label(sle.warehouse)),
                         frappe.PermissionError, title=_("Ngoài phạm vi kho"))
        bin_wh = frappe.db.get_value("Bin Location", a["bin_location"], "warehouse")
        if bin_wh != sle.warehouse:
            frappe.throw(_("Bin {0} không thuộc kho {1}").format(
                a["bin_location"], sle.warehouse))
        if sle.bin_location != a["bin_location"]:
            adding[a["bin_location"]] = adding.get(a["bin_location"], 0) + flt(sle.qty_change)
            cap, cur, cuom = frappe.db.get_value("Bin Location", a["bin_location"],
                                                 ["capacity_qty", "current_qty", "capacity_uom"]) or (0, 0, None)
            from supplycore.m4_wms.doctype.bin_location.bin_location import bin_qty  # UX-R7-G2-01: SL thực đang ở ô
            cur = bin_qty(a["bin_location"])
            if flt(cap) > 0 and not (cuom and cuom != frappe.db.get_value("SC Item", sle.item, "uom")) \
                    and flt(cur) + adding[a["bin_location"]] > flt(cap) + 1e-9:
                frappe.throw(_("Vị trí {0} sức chứa {1}, đang có {2} — xếp thêm {3} sẽ vượt. "  # UX-R5-G2-06: bỏ mã kỹ thuật
                               "Chọn vị trí khác hoặc chia sang nhiều vị trí.").format(
                    frappe.db.get_value("Bin Location", a["bin_location"], "bin_code") or a["bin_location"],
                    *[__import__("supplycore.utils.labels", fromlist=["qty_label"]).qty_label(x)
                      for x in (cap, cur, adding[a["bin_location"]])]), title=_("Vượt sức chứa vị trí (SC-E-BIN-CAPACITY)"))  # UX-R3-G2-13
        from supplycore.utils.item_master import check_storage  # F08-BR04
        item = frappe.db.get_value("SC Stock Ledger Entry", a["sle_name"], "item")
        check_storage([(a["sle_name"], item, sle.warehouse, a["bin_location"])])
        # UX-V17-01 (F37-AC02): không cất hóa chất vào vị trí đang chứa nhóm tương kỵ
        from supplycore.utils.chemical import bin_conflicts
        clash = bin_conflicts(item, a["bin_location"])
        if clash:
            frappe.throw(_("{0} không cất được vào {1} — tương kỵ với {2}").format(
                item, frappe.db.get_value("Bin Location", a["bin_location"], "bin_code") or a["bin_location"],
                "; ".join(f"{o} ({', '.join(cls)})" for o, cls in clash)), title=_("Hóa chất tương kỵ"))
        old = frappe.db.get_value("SC Stock Ledger Entry", a["sle_name"], "bin_location")
        frappe.db.sql("""
            UPDATE `tabSC Stock Ledger Entry`
            SET bin_location = %s
            WHERE name = %s
        """, (a["bin_location"], a["sle_name"]))
        touched.update(b for b in (old, a["bin_location"]) if b)
        updated += 1
        if old != a["bin_location"]:  # UX-V31-D23-01: lưu lịch sử đổi vị trí (ai, lúc nào, từ → đến)
            codes = {b: frappe.db.get_value("Bin Location", b, "bin_code") or b for b in (old, a["bin_location"]) if b}
            txt = _("Xếp kệ {0} (SL {1}, dòng sổ kho {2}): {3} → {4}").format(
                item, frappe.utils.fmt_money(flt(sle.qty_change), precision=0).replace(",", "."), a["sle_name"],
                codes.get(old, _("chưa có vị trí")), codes[a["bin_location"]])
            for b in (old, a["bin_location"]):
                if b:
                    frappe.get_doc({"doctype": "Comment", "comment_type": "Info", "reference_doctype": "Bin Location",
                                    "reference_name": b, "content": txt}).insert(ignore_permissions=True)
    # UX-V17-02: cập nhật SL đang chứa / tỷ lệ đầy / trạng thái của vị trí
    for b in touched:
        frappe.get_doc("Bin Location", b).recompute_occupancy()
    return {"updated": updated}


@frappe.whitelist()
def item_eligible_uoms(item=None):
    """Trả về danh sách UOM hợp lệ cho 1 vật tư.

    SC Item có 3 trường UOM: uom (tồn kho), buy_uom (mua), use_uom (sử dụng/BHYT).
    Frontend dùng để filter dropdown UOM trong child table — chỉ hiển thị các UOM
    của item đang chọn, không phải toàn bộ SC UOM.
    """
    if not item:
        return []
    row = frappe.db.get_value("SC Item", item,
                                ["uom", "buy_uom", "use_uom"], as_dict=True)
    if not row:
        return []
    conv = frappe.get_all("SC Item UOM Conversion", filters={"parent": item, "parenttype": "SC Item"},
                          pluck="uom", order_by="conversion_factor desc")  # F08: bảng quy đổi nhiều cấp
    return [u for u in dict.fromkeys([row.uom, row.buy_uom, row.use_uom, *conv]).keys() if u]


@frappe.whitelist()
def contract_items(contract=None):
    """UX-V14-09: đơn mua theo hợp đồng — ô chọn vật tư chỉ liệt kê vật tư của hợp đồng."""
    if not contract:
        return []
    frappe.has_permission("Framework Contract", "read", doc=contract, throw=True)
    codes = frappe.get_all("FC Item", filters={"parent": contract, "parenttype": "Framework Contract"}, pluck="item_code",
                           distinct=True, ignore_permissions=True)
    # F39: cùng mọi mã cỡ gắn với dòng
    from supplycore.utils.contract_rows import SIZE_DT, has_size_table
    if has_size_table():
        codes += [c for c in frappe.get_all(SIZE_DT, filters={"parent": contract, "parenttype": "Framework Contract"},
                                            pluck="item_code", ignore_permissions=True) if c not in codes]
    return codes


@frappe.whitelist()
def framework_contracts_for_item(item=None):
    """Trả về danh sách Framework Contract (Active, đã duyệt) có chứa vật tư `item`.

    Frontend dùng để filter dropdown 'HĐ khung' trong bảng chi tiết Yêu cầu vật tư —
    chỉ gợi ý HĐ khung nào thực sự có vật tư đang chọn ở dòng đó (scope theo mã VT).
    """
    if not item:
        return []
    from supplycore.utils.contract_rows import contract_rows_for_item  # F39: kể cả mã cỡ của dòng
    return sorted({r.fc for r in contract_rows_for_item(item, check_dates=False)}, reverse=True)


@frappe.whitelist()
def pd_item_autofetch(item=None, warehouse=None):
    """Auto-fetch UOM + đơn giá + lô FEFO khi cấp phát/xuất kho 1 vật tư
    tại 1 kho. Lô được chọn = lô có qty > 0 trong kho, QC Accepted (hoặc
    chưa gắn QC), không blocked, sort expiry_date ASC (FEFO).
    """
    if not item or not warehouse:
        return {}
    from supplycore.utils.guards import stock_hidden
    uom = frappe.db.get_value("SC Item", item, "uom")
    if stock_hidden(warehouse):  # UX-R9-G2-03: tích hợp → 403; ngoài phạm vi / đếm mù → không trả lô, tồn, giá
        return {"uom": uom, "unit_cost": 0, "batch": None, "available_qty": 0, "expiry_date": None, "hidden": 1}

    # Đơn giá: ưu tiên valuation_rate gần nhất trong kho; fallback unit_price
    # từ FC Item Active rẻ nhất.
    val_row = frappe.db.sql("""
        SELECT valuation_rate FROM `tabSC Stock Ledger Entry`
        WHERE item=%s AND warehouse=%s AND is_cancelled=0
              AND valuation_rate > 0
        ORDER BY posting_date DESC, creation DESC LIMIT 1
    """, (item, warehouse))
    unit_cost = flt(val_row[0][0]) if val_row else 0

    if not unit_cost:
        from supplycore.utils.contract_rows import contract_rows_for_item  # F39: mã cỡ lấy giá dòng hợp đồng
        fc_row = contract_rows_for_item(item, check_dates=False)
        unit_cost = flt(fc_row[0].unit_price) if fc_row else 0

    # FEFO batch trong kho
    from supplycore.utils.batch_status import usable_qc_sql
    from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import batch_usable
    batch_row = [r for r in frappe.db.sql(f"""
        SELECT sle.batch, SUM(sle.qty_change) AS qty,
               b.expiry_date, b.qc_status, b.blocked
        FROM `tabSC Stock Ledger Entry` sle
        LEFT JOIN `tabSC Batch` b ON b.name = sle.batch
        WHERE sle.item=%s AND sle.warehouse=%s AND sle.is_cancelled=0
          AND sle.batch IS NOT NULL AND sle.batch != ''
          AND (b.blocked = 0 OR b.blocked IS NULL)
          AND {usable_qc_sql("b")}
          AND (b.expiry_date IS NULL OR b.expiry_date >= CURDATE())
        GROUP BY sle.batch
        HAVING qty > 0
        ORDER BY b.expiry_date ASC, sle.batch ASC
    """, (item, warehouse), as_dict=True) if batch_usable(r.batch, warehouse)][:1]  # UX-R9-G2-01: QC dùng được chung
    batch = batch_row[0].batch if batch_row else None
    # UX-V56-04: cùng cách tính với máy chủ khi lưu (giá vốn của lô tại kho)
    from supplycore.utils.disposal import _valuation
    v = _valuation(item, warehouse, batch) if batch else 0
    if v > 0:
        unit_cost = v

    return {
        "uom": uom,
        "unit_cost": unit_cost,
        "batch": batch,
        "available_qty": flt(batch_row[0].qty) if batch_row else 0,
        "expiry_date": str(batch_row[0].expiry_date) if batch_row and batch_row[0].expiry_date else None,
    }


@frappe.whitelist()
def usable_batches(item=None, warehouse=None):
    """UX-V36-06: lô của vật tư còn tồn tại kho, đạt KCS (hoặc không cần), không khóa — theo FEFO."""
    if not item or not warehouse:
        return []
    frappe.has_permission("SC Batch", "read", throw=True)
    from supplycore.utils.guards import stock_hidden
    if stock_hidden(warehouse):  # UX-R9-G2-03
        return []
    from supplycore.utils.batch_status import usable_qc_sql
    from supplycore.m7_dispensing.doctype.sc_dispensing_request.sc_dispensing_request import batch_usable
    return [r[0] for r in frappe.db.sql(f"""
        SELECT sle.batch FROM `tabSC Stock Ledger Entry` sle LEFT JOIN `tabSC Batch` b ON b.name = sle.batch
        WHERE sle.item = %s AND sle.warehouse = %s AND sle.is_cancelled = 0 AND IFNULL(sle.batch, '') != ''
          AND IFNULL(b.blocked, 0) = 0 AND {usable_qc_sql("b")}
        GROUP BY sle.batch HAVING SUM(sle.qty_change) > 0 ORDER BY MIN(b.expiry_date)""", (item, warehouse))
        if batch_usable(r[0], warehouse)]  # UX-R9-G2-01: "Đạt có điều kiện" chọn được như phiếu kho tự chọn FEFO


@frappe.whitelist()
def bins_for_warehouse(warehouse=None):
    """List bins. Nếu warehouse=None → trả tất cả bins kèm warehouse
    để frontend có thể group + lọc theo từng row Putaway."""
    filters = {"warehouse": warehouse} if warehouse else {}
    return _scoped_list("Bin Location",
        filters=filters,
        fields=["name", "bin_code", "warehouse"],
        order_by="warehouse asc, bin_code asc", limit=500)


@frappe.whitelist()
def warehouse_summary():
    """Liệt kê warehouse trong phạm vi + tổng SL + tổng giá trị + số items."""
    from supplycore.utils.guards import deny_technical_stock  # UX-R10-G2-02
    from supplycore.utils.stock_count import blind_warehouses_for
    deny_technical_stock()
    blind = set(blind_warehouses_for())
    rows = frappe.db.sql(f"""
        SELECT
            w.name AS name,
            w.warehouse_name,
            w.warehouse_type,
            w.is_group,
            w.disabled,
            COALESCE(SUM(sle.qty_change), 0) AS total_qty,
            COALESCE(SUM(sle.qty_change * sle.valuation_rate), 0) AS total_value,
            COUNT(DISTINCT sle.item) AS distinct_items
        FROM `tabSC Warehouse` w
        LEFT JOIN `tabSC Stock Ledger Entry` sle
            ON sle.warehouse = w.name AND sle.is_cancelled = 0
        WHERE w.is_group = 0 AND w.disabled = 0{warehouse_condition("w.name")}
        GROUP BY w.name
        ORDER BY total_value DESC
    """, as_dict=True)
    for r in rows:  # UX-R10-G2-02: kho đang đếm mù → không lộ tổng SL / giá trị với người đếm
        if r.name in blind:
            r.total_qty = r.total_value = r.distinct_items = None
    return rows


@frappe.whitelist()
def save_doc(doctype, name, fields):
    """Update doc fields + save (Draft only). Tránh TimestampMismatch."""
    import json
    if isinstance(fields, str):
        fields = json.loads(fields)
    if not frappe.has_permission(doctype, "write", doc=name):
        frappe.throw(_("Không có quyền sửa {0} {1}").format(_dt_vi(doctype), name),
                      frappe.PermissionError)
    doc = frappe.get_doc(doctype, name)
    for k, v in (fields or {}).items():
        if k not in ("name", "doctype", "owner", "creation", "modified", "modified_by",
                     "docstatus", "idx", "parent", "parentfield", "parenttype"):
            doc.set(k, v)
    doc.flags.sc_ui_edit = True  # UX-V15-02: sửa qua form — khóa nội dung chứng từ đã trình duyệt
    doc.save()
    return doc.as_dict()


@frappe.whitelist()
def save_and_submit(doctype, name, fields=None):
    """Lưu fields + submit TRONG CÙNG 1 request (atomic).

    Dùng cho mobile Tiếp nhận: nhập SL/hạn dùng rồi xác nhận. Nếu submit lỗi
    (QC/validate/expiry...) thì cả phần save cũng rollback (Frappe bọc mỗi
    request trong 1 transaction) → không để phiếu ở trạng thái 'đã sửa nhưng
    chưa submit' nửa vời.
    """
    import json
    if isinstance(fields, str):
        fields = json.loads(fields)
    if not frappe.has_permission(doctype, "write", doc=name):
        frappe.throw(_("Không có quyền sửa {0} {1}").format(_dt_vi(doctype), name),
                      frappe.PermissionError)
    if not frappe.has_permission(doctype, "submit", doc=name):
        frappe.throw(_("Anh/chị không có quyền ghi sổ {0} {1}").format(_dt_vi(doctype), name),  # UX-R6-G2-08
                      frappe.PermissionError)
    doc = frappe.get_doc(doctype, name)
    for k, v in (fields or {}).items():
        if k not in ("name", "doctype", "owner", "creation", "modified", "modified_by",
                     "docstatus", "idx", "parent", "parentfield", "parenttype"):
            doc.set(k, v)
    doc.save()
    doc.submit()
    return doc.as_dict()


@frappe.whitelist()
def get_audit_trail(
    doctype: str = "",
    user: str = "",
    from_date: str = "",
    to_date: str = "",
    limit: int = 200,
):
    """FEAT-003: Audit Trail global — filter theo doctype / user / khoảng thời gian.

    Trả về danh sách thay đổi (tabVersion) cộng dồn từ mọi DocType SC.
    Chỉ user có role SupplyCore Manager / Auditor / System Manager mới xem được.
    """
    roles = set(frappe.get_roles(frappe.session.user))
    if not (roles & {"System Manager", "SupplyCore Manager", "SupplyCore Auditor"}):
        frappe.throw(
            _("Chỉ Quản lý hoặc Kiểm toán mới xem được Audit Trail"),
            frappe.PermissionError,
        )

    filters = {}
    if doctype:
        filters["ref_doctype"] = doctype
    else:
        # Chỉ trả về các DocType bắt đầu SC * hoặc Framework Contract (in-scope)
        filters["ref_doctype"] = (
            "in",
            tuple(
                r.name for r in frappe.db.get_all(
                    "DocType",
                    filters={"module": ("in", ("Supplycore",
                                               "M1 Contract", "M2 Planning",
                                               "M3 Receiving", "M4 Wms",
                                               "M5 Fefo", "M6 Transfer",
                                               "M7 Dispensing", "M8 Accounting",
                                               "M9 Stocktake", "M10 Traceability",
                                               "M11 Dashboard"))},
                    pluck="name",
                )
            ) or ("__none__",),
        )
    if user:
        filters["owner"] = user
    if from_date:
        filters["creation"] = (">=", from_date)
    if to_date:
        existing = filters.get("creation")
        filters["creation"] = (
            ("between", [from_date or "1970-01-01", to_date])
            if existing else ("<=", to_date)
        )

    rows = frappe.db.get_all(
        "Version",
        filters=filters,
        fields=["name", "ref_doctype", "docname", "owner", "creation", "data"],
        order_by="creation desc",
        limit=int(limit) if limit else 200,
    )

    import json as _json
    out = []
    for r in rows:
        change_count = 0
        try:
            d = _json.loads(r.data or "{}")
            change_count = (
                len(d.get("changed") or [])
                + len(d.get("row_changed") or [])
                + len(d.get("added") or [])
                + len(d.get("removed") or [])
            )
        except Exception:
            pass
        out.append({
            "name": r.name,
            "doctype": r.ref_doctype,
            "docname": r.docname,
            "user": r.owner,
            "when": r.creation,
            "change_count": change_count,
        })
    return out


@frappe.whitelist()
def get_doc_versions(doctype, name, limit=50):
    """Trả lịch sử sửa từ tabVersion (track_changes=1) — diff field-level.

    Mỗi record là 1 lần save. data là JSON {changed: [[field, old, new], ...]}.
    Frontend hiển thị thành bảng "ai-sửa-gì-khi-nào".
    """
    if not frappe.has_permission(doctype, "read", doc=name):
        frappe.throw(_("Không có quyền đọc {0}").format(doctype), frappe.PermissionError)

    import json as _json
    meta = frappe.get_meta(doctype)

    def _lbl(f):  # UX-V11-07: tên trường tiếng Việt thay cho fieldname
        df = meta.get_field(f)
        return _(df.label) if df and df.label else f

    def _clbl(ctable, f):
        df = meta.get_field(ctable)
        if not (df and df.options):
            return f
        cdf = frappe.get_meta(df.options).get_field(f)
        return _(cdf.label) if cdf and cdf.label else f

    rows = frappe.db.get_all(
        "Version",
        filters={"ref_doctype": doctype, "docname": name},
        fields=["name", "owner", "creation", "data"] + (["impersonated_by"] if frappe.db.has_column("Version", "impersonated_by") else []),
        order_by="creation desc",
        limit=int(limit) if limit else 50,
    )
    out = []
    for r in rows:
        changed = []
        try:
            d = _json.loads(r.data or "{}")
            for entry in (d.get("changed") or []):
                if not entry or len(entry) < 3:
                    continue
                fld, old, new = entry[0], entry[1], entry[2]
                # Bỏ field hệ thống không cần show
                if fld in ("modified", "modified_by", "_user_tags", "_comments",
                           "_assign", "_liked_by"):
                    continue
                changed.append({"field": _lbl(fld), "old": old, "new": new})
            # row_changed = [[childtable, idx, name, [[field, old, new], ...]], ...]
            for entry in (d.get("row_changed") or []):
                if not entry or len(entry) < 4:
                    continue
                ctable, idx, _cname, diffs = entry[0], entry[1], entry[2], entry[3]
                for fdiff in (diffs or []):
                    if not fdiff or len(fdiff) < 3:
                        continue
                    f, o, n = fdiff[0], fdiff[1], fdiff[2]
                    if f in ("modified", "modified_by"):
                        continue
                    changed.append({
                        "field": f"{_lbl(ctable)} dòng {idx}: {_clbl(ctable, f)}",
                        "old": o, "new": n,
                    })
            for added in (d.get("added") or []):
                if not added or len(added) < 2:
                    continue
                changed.append({"field": f"+ {_lbl(added[0])}",
                                "old": None, "new": "(dòng mới)"})
            for removed in (d.get("removed") or []):
                if not removed or len(removed) < 2:
                    continue
                changed.append({"field": f"- {_lbl(removed[0])}",
                                "old": "(đã xoá)", "new": None})
        except Exception:
            continue
        if not changed:
            continue
        out.append({
            "name": r.name,
            # UX-V46-09: ghi rõ ai thao tác thay (chế độ thử)
            "owner": r.owner + (f" (do {r.impersonated_by} thao tác thay)" if r.get("impersonated_by") else ""),
            "creation": str(r.creation),
            "changed": changed,
        })
    # UX-V11-03: thao tác bấm từ "Hành động" (xác minh, tạm ngừng, mở lại, khóa kỳ…) ghi bằng Comment Info — gộp vào lịch sử
    for c in frappe.get_all("Comment", filters={"reference_doctype": doctype, "reference_name": name,
                                                 "comment_type": ["in", ["Info", "Workflow"]]},
                            fields=["name", "owner", "creation", "content"], order_by="creation desc",
                            limit=int(limit) if limit else 50):
        txt = frappe.utils.strip_html(c.content or "").strip()
        if txt:
            out.append({"name": c.name, "owner": c.owner, "creation": str(c.creation),
                        "changed": [{"field": _("Thao tác"), "old": None, "new": txt}]})
    out.sort(key=lambda r: r["creation"], reverse=True)
    return out


# DocType tìm được từ ô tìm kiếm chung trên thanh trên (giao diện Medcons).
# (doctype, trường hiển thị phụ, các trường so khớp ngoài name)
GLOBAL_SEARCH_DOCTYPES = [
    ("SC Item", "item_name", ["item_name", "bhyt_code"]),
    ("SC Supplier", "supplier_name", ["supplier_name", "tax_id"]),
    ("Framework Contract", "supplier_name", ["contract_number", "supplier", "supplier_name"]),
    ("SC Purchase Order", "supplier_name", ["supplier", "supplier_name"]),  # UX-V30-07: hiện tên NCC
    ("SC Material Request", "warehouse", []),
    ("SC Purchase Receipt", "supplier", ["supplier"]),
    ("SC Purchase Invoice", "supplier", ["supplier", "supplier_invoice_no"]),
    ("SC Batch", "item", ["batch_id", "supplier_batch_no", "item"]),
    ("SC Transfer Request", "to_warehouse", []),
    ("SC Stock Entry", "entry_type", []),
    ("SC Recall Notice", "item", ["item"]),
    ("SC Warehouse", "warehouse_name", ["warehouse_name"]),
    # UX-V30-07: tìm được biên bản kiểm nhập, đề nghị thanh toán, phiếu chi, yêu cầu cấp phát
    ("SC Receiving Inspection Record", "supplier_name", ["supplier", "supplier_name"]),
    ("SC Payment Request", "supplier_name", ["supplier", "supplier_name"]),
    ("SC Payment Entry", "supplier_name", ["supplier", "supplier_name", "reference_no"]),
    ("SC Dispensing Request", "department", ["department"]),
]


@frappe.whitelist()
def global_search(q, limit_per_doctype=5):
    """Tìm theo mã hoặc tên trên các DocType chính.

    Dùng frappe.get_list nên tự áp quyền đọc của người dùng (kể cả User Permission);
    DocType không có quyền thì bỏ qua, không báo lỗi.
    """
    q = (q or "").strip()
    if len(q) < 2:
        return []
    limit = min(int(limit_per_doctype or 5), 10)
    like = f"%{q}%"
    out = []
    for dt, label_field, fields in GLOBAL_SEARCH_DOCTYPES:
        if not frappe.has_permission(dt, "read"):
            continue
        meta = frappe.get_meta(dt)
        match_fields = ["name"] + [f for f in fields if meta.has_field(f)]
        show = label_field if meta.has_field(label_field) else "name"
        try:
            rows = frappe.get_list(
                dt,
                fields=["name", f"{show} as label"],
                or_filters=[[f, "like", like] for f in match_fields],
                limit_page_length=limit,
                order_by="modified desc",
            )
        except frappe.PermissionError:
            continue
        for r in rows:
            out.append({"doctype": dt, "name": r.name, "label": r.label if r.label != r.name else ""})
    # UX-V32-07: gõ tên loại chứng từ (kể cả tên quen gọi) → mở danh sách loại đó
    import unicodedata

    def _nd(x):
        return "".join(c for c in unicodedata.normalize("NFD", (x or "").lower()) if unicodedata.category(c) != "Mn").replace("đ", "d")
    nq = _nd(q)
    for dt, names in DOCTYPE_SEARCH_NAMES.items():
        if any(nq in _nd(n) for n in names) and frappe.has_permission(dt, "read"):
            out.insert(0, {"doctype": dt, "name": "", "label": names[0], "to": f"/list/{dt}"})
    return out


# UX-V32-07: tên loại chứng từ người dùng hay gõ khi tìm
DOCTYPE_SEARCH_NAMES = {
    "SC Payment Entry": ["Phiếu thanh toán", "Phiếu chi"],
    "SC Payment Request": ["Đề nghị thanh toán", "DNTT"],
    "SC Purchase Invoice": ["Hóa đơn mua", "Hóa đơn"],
    "SC Purchase Order": ["Đơn mua hàng", "Đơn đặt hàng", "PO"],
    "SC Purchase Receipt": ["Phiếu nhập", "Nhận hàng"],
    "SC Receiving Inspection Record": ["Biên bản kiểm nhập", "BBKN"],
    "SC Dispensing Request": ["Yêu cầu cấp phát", "Phiếu lĩnh"],
    "SC Transfer Request": ["Yêu cầu chuyển kho", "Chuyển kho"],
    "SC Stock Entry": ["Phiếu kho", "Phiếu xuất kho"],
    "SC Material Request": ["Yêu cầu vật tư"],
    "Framework Contract": ["Hợp đồng khung", "Hợp đồng"],
    "SC Inventory Count Sheet": ["Phiếu kiểm kê", "Kiểm kê"],
    "SC Disposal Request": ["Đề nghị hủy", "Hủy vật tư"],
}


# ---------------------------------------------------------------------------
# Schema form tự sinh từ metadata (doctype chưa có schema viết tay trong SPA)
# ---------------------------------------------------------------------------
_SKIP_FIELDS = {"amended_from", "section_approval", "approval_status", "current_step", "column_break_approval",
                "approval_rule", "step_started_at", "approval_steps", "approval_log"}
_TYPE_MAP = {"Text Editor": "Long Text", "Code": "Long Text", "Markdown Editor": "Long Text", "HTML Editor": "Long Text",
             "Attach Image": "Attach", "Dynamic Link": "Data", "Read Only": "Data", "Duration": "Int",
             "Rating": "Float", "Phone": "Data", "Autocomplete": "Data", "Barcode": "Data"}
_PLAIN = {"Data", "Small Text", "Text", "Long Text", "Int", "Float", "Currency", "Percent", "Date", "Datetime",
          "Time", "Check", "Select", "Link", "Attach"}


# UX-V25-02: giá trị Select kỹ thuật hiện tên tiếng Việt trên form tự sinh
_SELECT_LABELS = {"common_code": "Mã dùng chung", "bhyt_code": "Mã BHYT"}


def _field_schema(df):
    t = _TYPE_MAP.get(df.fieldtype, df.fieldtype)
    if t not in _PLAIN and t != "Table MultiSelect":
        return None
    out = {"name": df.fieldname, "label": _(df.label or df.fieldname), "type": t}
    if df.reqd:
        out["required"] = True
    if df.read_only or df.fetch_from:
        out["readonly"] = True
    if df.default not in (None, ""):
        d = df.default
        out["default"] = "today" if d == "Today" else (int(d) if t in ("Check", "Int") and str(d).lstrip("-").isdigit() else d)
    if df.description:
        out["hint"] = _(df.description)
    if df.depends_on:
        out["dependsOn"] = df.depends_on
    if t == "Select":
        out["options"] = [{"value": o, "label": _SELECT_LABELS.get(o) or (_(o) if o else "—")} for o in (df.options or "").split("\n")]
    elif t == "Link":
        out["linkTo"] = df.options
        try:  # link_filters của Frappe (chỉ phép "=") → filters cố định của ô Link
            lf = {f[1]: f[3] for f in json.loads(df.link_filters or "[]") if len(f) >= 4 and f[2] == "="}
        except Exception:
            lf = {}
        if lf:
            out["filters"] = lf
    elif t == "Table MultiSelect":
        child = frappe.get_meta(df.options)
        link = next((c for c in child.fields if c.fieldtype == "Link"), None)
        if not link:
            return None
        out.update({"type": "MultiLink", "linkTo": link.options, "childField": link.fieldname})
    if df.fieldtype in ("Small Text", "Text", "Long Text", "Text Editor", "Code"):
        out["wide"] = True
    return out


def _table_schema(df):
    child = frappe.get_meta(df.options)
    cols = []
    for c in child.fields:
        if c.hidden or c.fieldtype in ("Section Break", "Column Break", "Tab Break", "Table", "HTML", "Button"):
            continue
        s = _field_schema(c)
        if s and s["type"] != "MultiLink":
            s.pop("hint", None)  # mô tả dài không hợp ô bảng
            # UX-V24-03: chọn vật tư thì tự điền các ô fetch_from (tên) và ĐVT như form khai báo tay
            src = (c.fetch_from or "").split(".")
            if len(src) == 2 and child.get_field(src[0]) and child.get_field(src[0]).fieldtype == "Link":
                s["fetchFrom"] = {"source": src[0], "target_doctype": child.get_field(src[0]).options, "target_field": src[1]}
            elif c.fieldname == "uom" and c.fieldtype == "Link" and child.get_field("item") \
                    and child.get_field("item").options == "SC Item":
                s["fetchFrom"] = {"source": "item", "target_doctype": "SC Item", "target_field": "uom"}
                s["scope"] = {"itemField": "item"}
            cols.append(s)
    listed = [c for c in cols if child.get_field(c["name"]).in_list_view] or cols[:6]
    return {"field": df.fieldname, "label": _(df.label or df.fieldname), "columns": listed,
            "required": bool(df.reqd)}


@frappe.whitelist()
def form_schema(doctype):
    """Schema form cho SPA, sinh từ DocType meta: section theo Section/Tab Break, bảng con thứ nhất là
    items, các bảng con khác ở tables, Table MultiSelect thành MultiLink."""
    if not frappe.has_permission(doctype, "read"):
        frappe.throw(_("Không có quyền"), frappe.PermissionError)
    meta = frappe.get_meta(doctype)
    sections, tables = [], []
    cur = {"title": _("Thông tin chính"), "fields": []}
    for df in meta.fields:
        if df.fieldname in _SKIP_FIELDS or df.hidden:
            continue
        if df.fieldtype in ("Section Break", "Tab Break"):
            if cur["fields"]:
                sections.append(cur)
            cur = {"title": _(df.label) if df.label else (cur["title"] if not cur["fields"] else ""), "fields": []}
            if df.depends_on:
                cur["dependsOn"] = df.depends_on
            continue
        if df.fieldtype == "Table":
            tables.append(_table_schema(df))
            continue
        s = _field_schema(df)
        if s:
            cur["fields"].append(s)
    if cur["fields"]:
        sections.append(cur)
    for s in sections:
        s["title"] = s["title"] or _("Thông tin thêm")
    _patch_auto_schema(doctype, sections, tables[0] if tables else None)
    out = {"sections": sections, "auto": True}
    if tables:
        out["items"] = tables[0]
        out["tables"] = tables[1:]
    return out


def _patch_auto_schema(doctype, sections, items=None):
    """UX-R9-G1: lọc thêm cho ô Link của form tự sinh (Frappe link_filters chỉ cho phép "=")."""
    if doctype != "Procurement Plan":
        return
    from supplycore.m2_planning.reorder import PURCHASE_WH_TYPES
    if items is not None:
        # dòng thêm tay: chọn vật tư → tự tính Tồn hiện tại / SL đang đặt / tiêu hao TB theo kho của kế hoạch
        items["autoFetch"] = {"on": ["item_code"], "parent": ["warehouse"],
                              "api": "supplycore.api.frontend.pp_item_autofetch"}
    for sec in sections:
        for f in sec["fields"]:
            if f["name"] == "warehouse" and f.get("type") == "Link":
                # ô Kho chỉ liệt kê kho mua hàng (bỏ Biệt trữ / Chờ… / Đang chuyển / kho khoa / tủ trực / kho nhóm),
                # khớp kiểm tra purchase_warehouse_issue khi lưu
                f["filters"] = {"warehouse_type": ["in", list(PURCHASE_WH_TYPES)], "sc_warehouse_role": "Bình thường",
                                "sc_is_usable": 1, "sc_is_ward_cabinet": 0, "is_group": 0, "disabled": 0}


@frappe.whitelist()
def pp_item_autofetch(item_code=None, warehouse=None):
    """UX-R9-G1: dòng Kế hoạch mua sắm thêm tay — Tồn hiện tại + SL đang đặt (PO chưa nhận + yêu cầu vật tư mở) như khi Nạp."""
    if not item_code or not warehouse or not frappe.has_permission("Procurement Plan", "read"):
        return {}
    from supplycore.m2_planning.doctype.procurement_plan.procurement_plan import ProcurementPlan
    from supplycore.m2_planning.reorder import on_order_qty
    return {"current_stock": ProcurementPlan._get_current_stock(item_code, warehouse),
            "pending_po_qty": round(on_order_qty(item_code, warehouse), 2),
            "avg_monthly_consumption": round(ProcurementPlan._get_avg_monthly_consumption(item_code, warehouse), 2)}


def _dt_vi(doctype):
    """UX-V67-03: tên loại chứng từ tiếng Việt trong câu báo."""
    try:
        from supplycore.assistant.kb import ui_map
        return ui_map().get("doctypes", {}).get(doctype, {}).get("label") or doctype
    except Exception:
        return doctype


@frappe.whitelist()
def user_full_names(emails=None):
    """UX-R13-G4-05: họ tên hiển thị thay email người dùng (người được phân công, người nhận cảnh báo…).
    Vai nghiệp vụ không có quyền đọc User nên frappe.client.get_value(User) bị chặn → SPA chỉ hiện email.
    Chỉ trả họ tên (không trả trường nào khác), tối đa 100 email một lần; cần đăng nhập."""
    if frappe.session.user == "Guest":
        frappe.throw(_("Cần đăng nhập"), frappe.PermissionError)
    if isinstance(emails, str):
        try:
            emails = json.loads(emails)
        except Exception:
            emails = [e.strip() for e in emails.split(",")]
    emails = [str(e).strip() for e in (emails or []) if e and isinstance(e, str) and "@" in e][:100]
    if not emails:
        return {}
    rows = frappe.get_all("User", filters={"name": ["in", emails]}, fields=["name", "full_name"])
    return {r.name: (r.full_name or r.name) for r in rows}


def _alert_assignees():
    """UX-R13-G4-05: người có thể được giao cảnh báo (tài khoản đang bật, có vai xem cảnh báo) — nhãn "Họ tên (email)".
    Máy chủ vẫn kiểm lại khi giao (assign_alert)."""
    from supplycore.api.access import FEATURE_ROLES
    roles = [r for r in FEATURE_ROLES.get("alerts", []) if r != "System Manager"]
    users = frappe.get_all("Has Role", filters={"role": ["in", roles], "parenttype": "User"}, pluck="parent", distinct=True)
    if not users:
        return []
    rows = frappe.get_all("User", filters={"name": ["in", users], "enabled": 1, "user_type": "System User"},
                          fields=["name", "full_name"], order_by="full_name asc", limit=500)
    out = []
    for r in rows:
        if r.name in ("Administrator", "Guest"):
            continue
        if not frappe.has_permission("SC Alert", "read", user=r.name):
            continue
        out.append({"value": r.name, "label": f"{r.full_name} ({r.name})" if r.full_name and r.full_name != r.name else r.name})
    return out
