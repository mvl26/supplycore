"""F26 — Kiểm kê theo hội đồng và xử lý chênh lệch (nâng cấp SC Inventory Count Sheet / SC Stock Reconciliation).

Lập kế hoạch → Đang đếm (khóa giao dịch kho nếu bật) → Đếm lại → Chờ ký biên bản → Chờ duyệt xử lý (F03) → Hoàn tất
(sinh SC Stock Reconciliation, ghi sổ kho + bút toán theo tài khoản cấu hình).

Ánh xạ trường spec → phiếu đếm sẵn có: count_1 = actual_qty, count_2 = recount_actual_qty, book_qty = system_qty,
diff_qty = difference, diff_value = variance_value, diff_reason = reason.

BR01 đếm mù: tồn sổ chụp tại thời điểm chốt chỉ lưu trên đợt (người đếm không có quyền đọc); dòng phiếu đếm để
system_qty = 0 đến khi chốt đếm.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, getdate, now, now_datetime

COUNTING, RECOUNT, TO_SIGN, TO_APPROVE, DONE = "Đang đếm", "Đếm lại", "Chờ ký biên bản", "Chờ duyệt xử lý", "Hoàn tất"
ACTIVE = (COUNTING, RECOUNT)
MANAGER_ROLES = {"SupplyCore Manager", "System Manager"}


def _is_manager():
    return frappe.session.user == "Administrator" or bool(MANAGER_ROLES & set(frappe.get_roles()))


# UX-R4-G2-04: đếm mù chỉ che tồn sổ với người đếm. KTT, kế toán, GĐ, kiểm soát nội bộ không đếm → vẫn xem tồn kho / sổ kho
# (đối soát cuối tháng giữa Tồn kho, Sổ kho, Báo cáo giá trị tồn không lệch trong lúc đếm) — trừ khi họ cũng mang vai đếm.
BOOK_VIEW_ROLES = {"SupplyCore Chief Accountant", "SupplyCore Accountant", "SupplyCore Executive", "SupplyCore Auditor"}
COUNTER_ROLES = {"SupplyCore Storekeeper", "SupplyCore Council Member"}


def sees_book_during_blind(user=None):
    user = user or frappe.session.user
    if user == "Administrator":
        return True
    roles = set(frappe.get_roles(user))
    return bool(MANAGER_ROLES & roles) or bool(BOOK_VIEW_ROLES & roles and not COUNTER_ROLES & roles)


BLIND_PRINT_DOCTYPES = ("SC Stock Count Campaign", "SC Inventory Count Sheet")


def mask_blind_for_print(doc):
    """UX-R12-G2-01: hàm che chung cho MỌI đường in (mẫu chuẩn PF-08, mẫu tự cấu hình nhanh / nâng cao, xem trước,
    Print Format bất kỳ) của đợt kiểm kê / phiếu đếm khi đang đếm mù — cùng quy tắc với as_dict của giao diện:
    đợt: che tồn sổ (book_lines.book_qty) với người đếm (sees_book_during_blind); phiếu đếm: before_print sẵn có
    (che tồn sổ, số đếm lần 1 của người khác, cờ / kết quả đếm lại của dòng mình). Chỉ sửa đối tượng trong bộ nhớ."""
    if not doc or doc.get("doctype") not in BLIND_PRINT_DOCTYPES or getattr(doc, "flags", None) is None:
        return doc
    if doc.flags.get("sc_blind_masked"):
        return doc
    doc.flags.sc_blind_masked = True
    if doc.doctype == "SC Stock Count Campaign":
        if hasattr(doc, "_mask_book") and doc._mask_book():
            for b in doc.get("book_lines") or []:
                b.book_qty = None
    elif doc.doctype == "SC Inventory Count Sheet" and doc.get("blind_active") and not _is_manager():
        if hasattr(doc, "_mask_print_rows"):
            doc._mask_print_rows()
    return doc


def blind_warehouses_for(user=None):
    """UX-D4-12: kho đang đếm mù (đợt Đang đếm / Đếm lại) — người đếm không xem tồn sổ của các kho này."""
    user = user or frappe.session.user
    if sees_book_during_blind(user):
        return []
    return frappe.db.sql("""SELECT DISTINCT w.warehouse FROM `tabSC User Scope Warehouse` w
        JOIN `tabSC Stock Count Campaign` c ON c.name = w.parent AND w.parenttype = 'SC Stock Count Campaign'
        WHERE c.blind_count = 1 AND c.docstatus < 2 AND c.status IN ('Đang đếm', 'Đếm lại')""", pluck=True)


def blind_condition(col="sle.warehouse", user=None):
    """UX-D4-12: điều kiện SQL ` AND col NOT IN (...)` loại kho đang đếm mù (rỗng nếu không có / là quản lý)."""
    blind = blind_warehouses_for(user)
    if not blind:
        return ""
    return " AND {0} NOT IN ({1})".format(col, ", ".join(frappe.db.escape(w) for w in blind))


def sle_query(user=None, doctype=None):
    """UX-R2-G2-04 / D4-12: danh sách sổ kho (get_list / màn danh sách) — phạm vi hết hạn không thấy gì (D6-01),
    kho đang đếm mù bị loại với người không phải quản lý."""
    from supplycore.utils.scope import expired_scope_query
    exp = expired_scope_query(user, doctype)
    if exp:
        return exp
    cond = blind_condition("`tabSC Stock Ledger Entry`.warehouse", user)
    return cond[len(" AND "):] if cond else ""


def ics_item_query(user=None, doctype=None):
    """UX-R6-G2-05 (R5-G2-03): get_list / get_value / reportview trên bảng con "SC ICS Item" không đi qua as_dict của
    phiếu đếm → lộ needs_recount / counted_by_2. Khi phiếu đang đếm mù, người không phải quản lý không truy vấn được
    các dòng mà mình là người đếm lần 1 (chưa phải người đếm lại). Đọc phiếu qua frappe.client.get vẫn được (đã che)."""
    user = user or frappe.session.user
    if user == "Administrator" or MANAGER_ROLES & set(frappe.get_roles(user)):
        return ""
    # UX-R8-G2-03 (R7-G2-03): mở rộng — dòng đã có số đếm lần 1 (của chính mình chưa đếm lại, hoặc của NGƯỜI KHÁC)
    # trong phiếu đang đếm mù → không đọc qua get_list / get_value / reportview (lộ actual_qty lần 1 cho người đếm lần 2).
    # Đọc phiếu qua frappe.client.get vẫn được — as_dict của phiếu đã che số lần 1 (actual_qty_hidden).
    return ("NOT (IFNULL(`tabSC ICS Item`.counted_by_1, '') != ''"
            " AND `tabSC ICS Item`.parent IN (SELECT s.name FROM `tabSC Inventory Count Sheet` s"
            " WHERE IFNULL(s.blind_active, 0) = 1 AND s.docstatus = 0))")


def lot_bin_codes(warehouse, items=None):
    """UX-R9-G2-08: vị trí kệ (mã ô) đang giữ từng (vật tư, lô) ở kho — cho cột "Vị trí" của phiếu đếm / bản in.
    Trả {(item, batch or ''): "A-02-01, B-01-01"} (ô nhiều hàng trước). Chỉ mã ô, không kèm số lượng (đếm mù vẫn dùng được)."""
    if not warehouse:
        return {}
    from supplycore.m4_wms.doctype.bin_location.bin_location import lot_bin_splits
    out = {}
    for (item, _wh, batch), g in (lot_bin_splits(items=items, warehouse=warehouse) or {}).items():
        bins = [b for b, q in sorted((g.get("bins") or {}).items(), key=lambda x: -flt(x[1])) if flt(q) > 1e-9]
        if bins:
            out[(item, batch or "")] = ", ".join(frappe.get_cached_value("Bin Location", b, "bin_code") or b for b in bins)
    return out


# UX-R13-G2-01: lớp chặn chung tầng quyền — frappe.client.get (theo tên) đi qua has_permission chứ không qua
# permission_query_conditions → SLE / cảnh báo hạn dùng của kho đang đếm mù vẫn trả balance_qty / current_qty cho người đếm.
# Người đếm (blind_warehouses_for khác rỗng) không đọc được bản ghi mang số dư của kho đang đếm; Quản lý / KTT / kế toán
# (sees_book_during_blind) không bị ảnh hưởng.
_BLIND_READ_PTYPES = {"read", "select", "print", "export", "report", "email", "share"}


def blind_wh_has_permission(doc, ptype=None, user=None, debug=False):
    if not doc or (ptype and ptype not in _BLIND_READ_PTYPES):
        return True
    try:
        if doc.is_new():
            return True
    except AttributeError:
        pass
    wh = doc.get("warehouse")
    if wh and wh in blind_warehouses_for(user):
        return False
    return True


def sle_has_permission(doc, ptype=None, user=None, debug=False):
    """UX-R13-G2-01: sổ kho — phạm vi hết hạn (D6-01) + kho đang đếm mù."""
    from supplycore.utils.scope import expired_scope_has_permission
    if not expired_scope_has_permission(doc, ptype, user):
        return False
    return blind_wh_has_permission(doc, ptype, user)


def blind_wh_query(user=None, doctype=None):
    """UX-R13-G2-01: danh sách / get_value của bản ghi mang số dư theo kho (vd Batch Expiry Alert) — loại kho đang đếm mù."""
    from supplycore.utils.scope import expired_scope_query
    exp = expired_scope_query(user, doctype) if doctype else ""
    if exp:
        return exp
    cond = blind_condition("`tab{0}`.warehouse".format(doctype or "Batch Expiry Alert"), user)
    return cond[len(" AND "):] if cond else ""


def assert_not_blind(warehouse, user=None):
    """UX-D4-12: chặn xem tồn sổ một kho đang đếm mù (người không phải quản lý)."""
    if warehouse and warehouse in blind_warehouses_for(user):
        frappe.throw(_("{0} đang kiểm kê đếm mù — chưa xem được tồn sổ cho đến khi đợt đếm xong").format(
            __import__("supplycore.utils.labels", fromlist=["wh_label"]).wh_label(warehouse)),  # UX-R3-G2-13
                     frappe.PermissionError)


def _whs(c):
    return [r.warehouse for r in c.warehouses]


def _sle_qty(item, warehouse, batch, upto=None):
    cond = " AND TIMESTAMP(posting_date, IFNULL(posting_time, '00:00:00')) <= %(t)s" if upto else ""
    return flt(frappe.db.sql(f"""SELECT COALESCE(SUM(qty_change), 0) FROM `tabSC Stock Ledger Entry`
        WHERE is_cancelled = 0 AND item = %(i)s AND warehouse = %(w)s AND IFNULL(batch, '') = %(b)s {cond}""",
                                 {"i": item, "w": warehouse, "b": batch or "", "t": upto})[0][0])


# ---------------------------------------------------------------------------
# Đợt
# ---------------------------------------------------------------------------
def validate_campaign(c):
    if not c.warehouses:
        frappe.throw(_("Chọn kho kiểm kê"))
    _freeze_opened(c)
    if flt(c.recount_threshold_pct) < 0:
        frappe.throw(_("Ngưỡng đếm lại không âm"))
    if c.campaign_type == "Cuối năm":
        _assert_year_end_council(c)  # HDND-D-09 (KK-09)
    if c.council:
        from supplycore.utils.council import assert_council_valid
        for wh in _whs(c):
            assert_council_valid(c.council, "Kiểm kê", wh, c.cutoff_time or now())
    if c.status == "Lập kế hoạch":
        _assert_no_open_campaign(c, action="save")  # UX-R4-G2-01: chặn cả lúc tạo mới (trước chỉ nhắc màu cam khi lưu lại nháp)
    _summary(c)


def _assert_year_end_council(c):
    """HDND-D-09 (KK-09, TT 22/2011 Điều 16 khoản 2): đợt kiểm kê Cuối năm phải chọn hội đồng kiểm kê cuối năm
    (đánh dấu "Cuối năm") có Chủ tịch là Giám đốc / Phó Giám đốc (vai trò Giám đốc)."""
    if not c.council:
        frappe.throw(_("Đợt kiểm kê Cuối năm phải chọn Hội đồng kiểm kê cuối năm (Chủ tịch là Giám đốc)."),
                     title=_("Thiếu hội đồng kiểm kê cuối năm"))
    v = frappe.db.get_value("SC Council", c.council, ["council_type", "is_year_end", "council_name"], as_dict=True) or {}
    chair = frappe.db.get_value("SC Council Member", {"parent": c.council, "parenttype": "SC Council", "council_role": "Chủ tịch"},
                                ["user", "full_name"], as_dict=True)
    if v.get("council_type") != "Kiểm kê" or not v.get("is_year_end"):
        frappe.throw(_("Đợt kiểm kê Cuối năm phải dùng hội đồng kiểm kê cuối năm — hội đồng {0} ({1}) không phải hội đồng "
                       "kiểm kê cuối năm. Chọn hội đồng có đánh dấu \"Cuối năm\" do Giám đốc làm Chủ tịch.").format(
            c.council, v.get("council_name") or ""), title=_("Sai loại hội đồng (TT 22/2011 Điều 16)"))
    if not chair or "SupplyCore Executive" not in frappe.get_roles(chair.user):
        frappe.throw(_("Đợt kiểm kê Cuối năm: Chủ tịch hội đồng {0} phải là Giám đốc / Phó Giám đốc ({1} không có vai trò "
                       "Giám đốc).").format(c.council, (chair and (chair.full_name or chair.user)) or "—"),
                     title=_("Sai Chủ tịch hội đồng (TT 22/2011 Điều 16)"))


# UX-R4-G2-01: đợt đã chụp tồn sổ mà chưa xong (chưa Hoàn tất / Đã hủy) — mở thêm đợt cùng kho sẽ điều chỉnh chênh lệch 2 lần
OPEN_STATUSES = (COUNTING, RECOUNT, TO_SIGN, TO_APPROVE)


def open_campaigns_on(warehouses, exclude=None, for_update=False):
    """[(đợt, kho, trạng thái)] của các đợt chưa xong trên các kho cho trước."""
    whs = [w for w in (warehouses or []) if w]
    if not whs:
        return []
    return frappe.db.sql("""SELECT c.name, w.warehouse, c.status FROM `tabSC Stock Count Campaign` c
        JOIN `tabSC User Scope Warehouse` w ON w.parent = c.name AND w.parenttype = 'SC Stock Count Campaign'
        WHERE c.docstatus < 2 AND c.status IN %(st)s AND c.name != %(me)s AND w.warehouse IN %(whs)s
        ORDER BY c.name {lock}""".format(lock="FOR UPDATE" if for_update else ""),
                         {"st": OPEN_STATUSES, "me": exclude or "", "whs": tuple(whs)})


def _assert_no_open_campaign(c, for_update=False, action="open"):
    busy = open_campaigns_on(_whs(c), exclude=c.name, for_update=for_update)
    if busy:
        from supplycore.utils.labels import wh_label
        # UX-R5-G2-06: lúc bấm Lưu nháp thì nói "Không lưu được", lúc bấm "Mở đợt" thì nói "Không mở được"
        head = _("Không lưu được đợt kiểm kê") if action == "save" else _("Không mở được đợt kiểm kê")
        busy_txt = "; ".join(_("{0} đang có đợt {1} ({2})").format(wh_label(w), n, _(st)) for n, w, st in busy)
        frappe.throw(_("{0}: {1}. Hoàn tất hoặc hủy đợt đang dở trước khi kiểm kê lại cùng kho "
                       "(tránh điều chỉnh chênh lệch hai lần).").format(head, busy_txt),
                     title=_("Kho đang có đợt kiểm kê chưa xong"))


def _freeze_opened(c):
    """UX-R3-G2-06: đợt đã mở (không còn Lập kế hoạch) — không đổi kho, đếm mù, khóa giao dịch, ngưỡng, nhóm hàng, thời điểm chốt
    (phiếu đếm và tồn sổ đã chụp theo các thiết lập này)."""
    if c.is_new():
        return
    before = c.get_doc_before_save()
    if not before or before.status == "Lập kế hoạch":
        return
    changed = [lbl for f, lbl in (("blind_count", _("Đếm mù")), ("freeze_transactions", _("Khóa giao dịch kho")),
                                  ("recount_threshold_pct", _("Ngưỡng đếm lại")), ("item_group", _("Nhóm hàng")),
                                  ("cutoff_time", _("Thời điểm chốt")))
               if str(c.get(f) or "") != str(before.get(f) or "") and not (f == "cutoff_time" and not before.get(f))]
    if sorted(_whs(c)) != sorted(_whs(before)):
        changed.append(_("Kho kiểm kê"))
    if changed:
        frappe.throw(_("Đợt kiểm kê đã mở — không đổi {0}. Cần thay đổi thì hủy đợt và lập đợt mới.").format(", ".join(changed)),
                     title=_("Đợt đã mở"))


def start(c):
    """(1)(2) Sinh phiếu đếm theo kho, chụp tồn sổ tại thời điểm chốt, khóa giao dịch nếu bật."""
    if not _is_manager():
        frappe.throw(_("Quản lý kho lập và mở đợt kiểm kê"), frappe.PermissionError)
    if c.docstatus != 0 or c.status != "Lập kế hoạch":
        frappe.throw(_("Đợt đã mở"))
    # UX-R4-G2-01: kiểm lại lúc mở đợt; khóa dòng kho để hai người mở 2 đợt cùng kho cùng lúc thì người sau phải chờ
    # và thấy đợt kia đã mở (REPEATABLE-READ → đọc khóa FOR UPDATE)
    if _whs(c):
        frappe.db.sql("SELECT name FROM `tabSC Warehouse` WHERE name IN %s ORDER BY name FOR UPDATE", (tuple(_whs(c)),))
    _assert_no_open_campaign(c, for_update=True)
    c.cutoff_time = now()
    c.set("sheets", [])
    c.set("book_lines", [])
    from supplycore.m9_stocktake.doctype.sc_inventory_count_sheet.sc_inventory_count_sheet import SCInventoryCountSheet as ICS
    for wh in _whs(c):
        params = {"wh": wh, "grp": c.item_group}
        rows = frappe.db.sql(f"""SELECT sle.item, i.item_name, i.uom, sle.batch, SUM(sle.qty_change) AS qty
            FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Item` i ON i.name = sle.item
            WHERE sle.warehouse = %(wh)s AND sle.is_cancelled = 0 {"AND i.item_group = %(grp)s" if c.item_group else ""}
            GROUP BY sle.item, sle.batch HAVING qty > 0 ORDER BY sle.item, sle.batch""", params, as_dict=True)
        sh = frappe.get_doc({"doctype": "SC Inventory Count Sheet", "count_date": getdate(c.cutoff_time), "warehouse": wh,
                             "planned_by": frappe.session.user, "count_scope": "By Item Group" if c.item_group else "All Items",
                             "item_group": c.item_group, "recount_threshold_pct": c.recount_threshold_pct,
                             "hide_system_qty": cint(c.blind_count), "blind_active": cint(c.blind_count), "campaign": c.name,
                             "council": c.council if frappe.get_meta("SC Inventory Count Sheet").has_field("council") else None,
                             "status": "In Progress",
                             "items": [{"item": r.item, "item_name": r.item_name, "uom": r.uom, "batch": r.batch,
                                        "system_qty": 0 if c.blind_count else flt(r.qty),
                                        "valuation_rate": ICS._get_last_valuation(r.item, wh, r.batch)} for r in rows]})
        sh.flags.ignore_permissions = True
        sh.insert()
        for row, r in zip(sh.items, rows):
            c.append("book_lines", {"sheet": sh.name, "row": row.name, "item": r.item, "batch": r.batch, "warehouse": wh,
                                    "book_qty": flt(r.qty), "valuation_rate": row.valuation_rate})
        c.append("sheets", {"sheet": sh.name, "warehouse": wh, "total_lines": len(sh.items)})
    c.status = COUNTING
    c.save()
    return [s.sheet for s in c.sheets]


def _book(c, row_name):
    return next((b for b in c.book_lines if b.row == row_name), None)


def _summary(c):
    tot = cnt = rec = diff = 0
    sur = sho = 0.0
    for s in c.sheets:
        rows = frappe.get_all("SC ICS Item", filters={"parent": s.sheet},
                              fields=["is_counted", "needs_recount", "recount_actual_qty", "counted_by_2", "final_qty", "difference",
                                      "variance_value"]) if s.sheet else []
        s.total_lines = len(rows)
        s.counted_lines = sum(1 for r in rows if cint(r.is_counted))
        s.recount_lines = sum(1 for r in rows if cint(r.needs_recount) and not r.counted_by_2)
        tot += s.total_lines
        cnt += s.counted_lines
        rec += s.recount_lines
        if c.status in (TO_SIGN, TO_APPROVE, DONE):
            diff += sum(1 for r in rows if abs(flt(r.difference)) > 1e-9)
            sur += sum(flt(r.variance_value) for r in rows if flt(r.variance_value) > 0)
            sho += sum(-flt(r.variance_value) for r in rows if flt(r.variance_value) < 0)
    c.total_lines, c.counted_lines, c.recount_lines, c.diff_lines = tot, cnt, rec, diff
    sur, sho = flt(sur, 0), flt(sho, 0)  # UX-R4-G2-06
    c.surplus_value, c.shortage_value, c.total_abs_diff_value = sur, sho, sur + sho


def refresh_status(c):
    _summary(c)
    if c.status in ACTIVE:
        c.status = RECOUNT if c.recount_lines else COUNTING
    c.db_update()
    for s in c.sheets:  # UX-V48-03: dòng phiếu đếm trong bảng của đợt cũng cập nhật
        if s.name:
            s.db_update()


# ---------------------------------------------------------------------------
# Đếm
# ---------------------------------------------------------------------------
def _sheet_and_campaign(sheet):
    sh = frappe.get_doc("SC Inventory Count Sheet", sheet)
    if not frappe.has_permission("SC Inventory Count Sheet", "write", sh):
        frappe.throw(_("Không có quyền nhập số đếm"), frappe.PermissionError)
    if sh.docstatus != 0:
        frappe.throw(_("Phiếu đếm đã chốt"))
    c = frappe.get_doc("SC Stock Count Campaign", sh.campaign) if sh.campaign else None
    if c and c.status not in ACTIVE:
        frappe.throw(_("Đợt kiểm kê {0} không ở giai đoạn đếm ({1})").format(c.name, c.status))
    return sh, c


def _parse_count_qty(qty):
    """UX-V31-D21-03: số đếm phải là số hợp lệ — không đổi "abc"/rỗng thành 0 (chênh lệch giả 100%)."""
    if isinstance(qty, bool) or qty is None or (isinstance(qty, str) and not qty.strip()):
        frappe.throw(_("Số đếm không hợp lệ: chưa nhập số"))
    if isinstance(qty, (int, float)):
        v = float(qty)
    else:
        try:
            v = float(str(qty).strip().replace(",", "."))
        except (TypeError, ValueError):
            frappe.throw(_("Số đếm không hợp lệ: {0}").format(frappe.utils.escape_html(str(qty))[:40]))
    import math
    if math.isnan(v) or math.isinf(v):
        frappe.throw(_("Số đếm không hợp lệ"))
    _check_count_max(v)
    return v


MAX_COUNT_QTY = 1e9  # UX-R7-G2-02: giới hạn trên của số đếm (mã vạch 13 số quét nhầm vào ô SL → 500 cột tràn)


def _check_count_max(v, label=None, title=None):
    """UX-R7-G2-02: số đếm quá lớn → câu báo tiếng Việt thay vì lỗi tràn cột (500)."""
    if abs(flt(v)) > MAX_COUNT_QTY:
        frappe.throw(_("{0} quá lớn ({1}) — tối đa 1.000.000.000. Kiểm tra lại, có thể đã quét nhầm mã vạch vào ô số lượng.").format(
            label or _("Số đếm"), _fmt_big(v)), title=title or _("Số đếm không hợp lệ"))


def _fmt_big(v):
    """UX-R11-G1-04: số quá lớn hiện dạng 10.000.000.000 (trước "10000000000" / "1e+20")."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return frappe.utils.escape_html(str(v))[:40]
    if f != f or f in (float("inf"), float("-inf")):
        return _("không xác định")
    if abs(f) >= 1e18:  # quá dài — giữ dạng khoa học nhưng dấu phẩy thập phân kiểu Việt
        return f"{f:.3e}".replace(".", ",")
    s = f"{f:,.0f}" if f == int(f) else f"{f:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def check_doc_qty_max(doc):
    """UX-R8-G2-03: SL quá lớn (quét nhầm mã vạch vào ô số lượng, nhập Excel sai) ở phiếu kho / điều chỉnh tồn / nhận hàng /
    yêu cầu / chuyển kho / PO → câu báo tiếng Việt (cùng giới hạn phiếu đếm), không lỗi tràn cột 500.
    Kiểm mọi ô số (Float) có "qty" trong tên ở phiếu và các bảng con."""
    def _check(d, prefix):
        for df in d.meta.get("fields", {"fieldtype": ["in", ("Float", "Int")]}):
            if "qty" not in df.fieldname:
                continue
            v = d.get(df.fieldname)
            if v in (None, ""):
                continue
            try:
                fv = float(v)
            except (TypeError, ValueError):
                continue
            if fv != fv or abs(fv) > MAX_COUNT_QTY:  # NaN / vô cực / quá lớn
                _check_count_max(fv if fv == fv else float("inf"), prefix + _(df.label or df.fieldname),
                                 title=_("Số lượng không hợp lệ"))
    _check(doc, "")
    for tf in doc.meta.get_table_fields():
        for r in doc.get(tf.fieldname) or []:
            _check(r, _("Dòng {0}: ").format(r.idx))


def check_qty_max_any(doc, method=None):
    """UX-R10-G2-05: hook validate chung ("*") — mọi chứng từ / danh mục của SupplyCore (định mức tủ trực, kế hoạch,
    hợp đồng, tủ trực…) có ô SL (Float/Int tên chứa "qty") đều chặn quá 1.000.000.000 bằng câu tiếng Việt,
    không để MySQL báo "Out of range value" (HTTP 500)."""
    meta = doc.meta
    if meta.istable or getattr(meta, "custom", 0):
        return
    try:
        app = frappe.local.module_app.get(frappe.scrub(meta.module or ""))
    except Exception:
        app = None
    if app != "supplycore":
        return
    check_doc_qty_max(doc)
    check_number_limits(doc)  # UX-R11-G2-02


# UX-R11-G2-02: giới hạn mọi ô số (Float/Int/Currency/Percent) ngoài ô SL — mức tồn / định mức 1e9, tiền / đơn giá 1e13,
# và không vượt độ rộng cột DB (decimal(21,9) → < 10^12; int(11) → 2.147.483.647) để không bao giờ ra DataError 500
_MONEY_RE = None
NUM_MAX = 1e9
MONEY_MAX = 1e13


def _col_max(fieldtype):
    try:
        t, size = (frappe.db.type_map.get(fieldtype) or (None, None))[:2]
    except Exception:
        t, size = None, None
    if t == "int":
        return 2147483647
    if t == "bigint":
        return 9223372036854775807
    if t == "decimal" and size and "," in str(size):
        p, sc = (int(x) for x in str(size).split(",")[:2])
        return 10 ** (p - sc) - 1
    return None


def _is_money(df):
    global _MONEY_RE
    if df.fieldtype == "Currency":
        return True
    if _MONEY_RE is None:
        import re
        _MONEY_RE = re.compile(r"rate|price|amount|cost|value|total|budget|fee|tax|vat|paid|outstanding|balance|"
                               r"debit|credit|discount|revenue|expense|payable|receivable")
    return bool(_MONEY_RE.search(df.fieldname))


def check_number_limits(doc):
    """UX-R11-G2-02: SC Item mức tái đặt / tồn tối đa 1e12, đơn giá 1e12… → câu báo tiếng Việt, không HTTP 500.

    Ô SL ("qty") đã do check_doc_qty_max xét. Ô người dùng nhập được: giới hạn nghiệp vụ (mức tồn 1.000.000.000,
    tiền 10.000.000.000.000) và độ rộng cột. Ô chỉ đọc / tính tự động: chỉ chặn vượt độ rộng cột (tránh DataError).
    """
    def _check(d, prefix):
        for df in d.meta.get("fields", {"fieldtype": ["in", ("Float", "Int", "Currency", "Percent")]}):
            if "qty" in df.fieldname:
                continue
            v = d.get(df.fieldname)
            if v in (None, ""):
                continue
            try:
                fv = float(v)
            except (TypeError, ValueError):
                continue
            col = _col_max(df.fieldtype)
            computed = bool(df.read_only or df.fetch_from or df.is_virtual)
            lim = col if computed else min(x for x in (MONEY_MAX if _is_money(df) else NUM_MAX, col) if x)
            if not lim:
                continue
            if fv != fv or abs(fv) > lim:
                label = prefix + _(df.label or df.fieldname)
                frappe.throw(_("{0} quá lớn ({1}) — tối đa {2}. Kiểm tra lại số đã nhập.").format(
                    label, _fmt_big(fv) if fv == fv else _("không xác định"), _fmt_big(lim)),
                    title=_("Giá trị không hợp lệ"))
    _check(doc, "")
    for tf in doc.meta.get_table_fields():
        for r in doc.get(tf.fieldname) or []:
            _check(r, _("Dòng {0}: ").format(r.idx))


@frappe.whitelist(methods=["POST"])
def record_count(sheet, row, qty, round=1, damaged_qty=None):
    """(3)(4) Ghi số đếm. Lần 1 chênh quá ngưỡng → Đếm lại, giao người khác (AC02); lần 2 phải người khác (BR02)."""
    sh, c = _sheet_and_campaign(sheet)
    r = next((x for x in sh.items if x.name == row), None)
    if not r:
        frappe.throw(_("Dòng không thuộc phiếu đếm"))
    q, user, rnd = _parse_count_qty(qty), frappe.session.user, cint(round) or 1
    if q < 0:
        frappe.throw(_("Số đếm không âm"))
    _assert_whole_count(r.item, q, _("Số đếm"))  # UX-R9-G2-07: ĐVT nguyên (Đôi, Cái…) không nhận 1,5
    upd = {}
    if rnd == 1:
        if r.counted_by_2:
            frappe.throw(_("Dòng đã đếm lại — không sửa lần 1"))
        if r.counted_by_1 and r.counted_by_1 != user and not _is_manager():
            frappe.throw(_("Lần đếm 1 do {0} nhập").format(r.counted_by_1))
        # UX-R3-G2-04: đếm mù — số đếm lần 1 đã ghi thì người đếm không sửa lại được (tránh dò tồn sổ qua cờ Đếm lại);
        # cần sửa thì nhờ quản lý
        if c and c.blind_count and r.counted_by_1 and not _is_manager():
            frappe.throw(_("Đếm mù: số đếm lần 1 của dòng này đã ghi — cần sửa thì báo Trưởng phòng / quản lý kho."),
                         title=_("Đã ghi số đếm"))
        book = flt(_book(c, r.name).book_qty) if c and _book(c, r.name) else flt(r.system_qty)
        thr = flt(c.recount_threshold_pct if c else sh.recount_threshold_pct or 5)
        var = abs(q - book) / book * 100 if book else (100 if q else 0)
        upd = {"actual_qty": q, "is_counted": 1, "counted_by_1": user, "needs_recount": 1 if var > thr + 1e-9 else 0}
        if not (c and c.blind_count):
            upd.update(difference=q - book, variance_pct=(var if q >= book else -var), variance_value=(q - book) * flt(r.valuation_rate))
    else:
        if not cint(r.needs_recount) and not _is_manager():
            frappe.throw(_("Dòng không cần đếm lại"))
        if not r.counted_by_1:
            frappe.throw(_("Chưa đếm lần 1"))
        if r.counted_by_1 == user:  # BR02
            frappe.throw(_("Lần đếm 2 phải do người khác người đếm lần 1 ({0})").format(r.counted_by_1), title=_("F26-BR02"))
        upd = {"recount_actual_qty": q, "counted_by_2": user}
    if damaged_qty not in (None, ""):
        upd["damaged_qty"] = _parse_count_qty(damaged_qty)  # UX-V31-D21-03
    r.db_set(upd, update_modified=False)
    if rnd == 1 and not sh.get("counted_by"):
        sh.db_set("counted_by", user, update_modified=False)  # UX-V34-15: "Thủ kho đếm" = người nhập lần đếm đầu tiên
    if c:
        if rnd == 1 and upd.get("needs_recount"):
            _assign_recount(c, sh, r, user)
        refresh_status(c)
    hidden = ("difference", "variance_pct", "variance_value")
    if c and c.blind_count and not _is_manager():
        hidden += ("needs_recount",)  # UX-R3-G2-04: người đếm không biết dòng có chênh quá ngưỡng hay không
    out = {k: v for k, v in upd.items() if k not in hidden} if c and c.blind_count else upd
    return out


def _assign_recount(c, sh, r, counter1):
    """AC02: giao đếm lại cho thành viên hội đồng / thủ kho khác người đếm lần 1."""
    users = []
    if c.council:
        users = [m.user for m in frappe.get_doc("SC Council", c.council).members if m.user]
    # HDND-D-15 (UX-R11-G4-HDND-D-15): không có hội đồng → thủ kho được cấu hình phạm vi (nếu có) nhận việc đếm lại
    from supplycore.utils.assign import role_recipients
    users = [u for u in users if u != counter1] or role_recipients("SupplyCore Storekeeper", exclude=counter1)
    if not users:
        return
    u = users[(r.idx or 0) % len(users)]
    if not frappe.db.exists("ToDo", {"reference_type": sh.doctype, "reference_name": sh.name, "allocated_to": u, "status": "Open"}):
        frappe.get_doc({"doctype": "ToDo", "allocated_to": u, "reference_type": sh.doctype, "reference_name": sh.name,
                        "description": _("Đếm lại dòng chênh lệch trên phiếu {0} (đợt {1})").format(sh.name, c.name)}
                       ).insert(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def add_line(sheet, item, qty, batch=None):
    """E2: lô / vật tư không có trên sổ → thêm dòng, tồn sổ = 0."""
    sh, c = _sheet_and_campaign(sheet)
    if any(x.item == item and (x.batch or "") == (batch or "") for x in sh.items):
        frappe.throw(_("Đã có dòng {0} {1}").format(item, batch or ""))
    from supplycore.m9_stocktake.doctype.sc_inventory_count_sheet.sc_inventory_count_sheet import SCInventoryCountSheet as ICS
    row = sh.append("items", {"item": item, "batch": batch, "uom": frappe.get_cached_value("SC Item", item, "uom"),
                              "system_qty": 0, "added_in_count": 1, "valuation_rate": ICS._get_last_valuation(item, sh.warehouse, batch)})
    sh.flags.ignore_permissions = True
    sh.save()
    row = sh.items[-1]
    if c:
        c.append("book_lines", {"sheet": sh.name, "row": row.name, "item": item, "batch": batch, "warehouse": sh.warehouse,
                                "book_qty": 0, "valuation_rate": row.valuation_rate})
        c.flags.ignore_permissions = True
        c.save()
    return record_count(sheet, row.name, qty, 1)


# ---------------------------------------------------------------------------
# Chốt đếm, ký biên bản, duyệt, hoàn tất
# ---------------------------------------------------------------------------
def close_counting(c):
    """(5) Chốt SL; mở tồn sổ (E1: không khóa → tồn sổ tính thêm giao dịch sau thời điểm chốt)."""
    if not _is_manager():
        frappe.throw(_("Quản lý kho chốt đếm"), frappe.PermissionError)
    if c.status not in ACTIVE:
        frappe.throw(_("Đợt không ở giai đoạn đếm"))
    for s in c.sheets:
        sh = frappe.get_doc("SC Inventory Count Sheet", s.sheet)
        miss = [r.idx for r in sh.items if not cint(r.is_counted)]
        rec = [r.idx for r in sh.items if cint(r.needs_recount) and not r.counted_by_2]
        if miss or rec:
            parts = []  # UX-V34-15: câu rõ ràng, không in danh sách thô
            if miss:
                parts.append(_("dòng chưa đếm: {0}").format(", ".join(map(str, miss[:10]))))
            if rec:
                parts.append(_("dòng chưa đếm lại: {0}").format(", ".join(map(str, rec[:10]))))
            frappe.throw(_("Phiếu {0} còn {1}.").format(sh.name, "; ".join(parts)), title=_("Chưa chốt đếm được"))
        for r in sh.items:
            b = _book(c, r.name)
            book = flt(b.book_qty) if b else flt(r.system_qty)
            if not cint(c.freeze_transactions):  # E1
                book = _sle_qty(r.item, sh.warehouse, r.batch)
            r.system_qty = book
            r.final_qty = flt(r.recount_actual_qty) if r.counted_by_2 else flt(r.actual_qty)
        sh.blind_active = 0
        sh.hide_system_qty = 0
        sh.flags.ignore_permissions = True
        sh.save()  # ICS tính difference / variance_value từ final
        for r in sh.items:
            r.db_set("final_qty", flt(r.recount_actual_qty) if r.counted_by_2 else flt(r.actual_qty), update_modified=False)
        sh.reload()
        sh.flags.ignore_permissions = True
        sh.flags.from_campaign = True
        sh.submit()
    c.status = TO_SIGN
    _summary(c)
    c.save()
    return c.status


# Giá trị tiếng Anh cũ của trường Select → nhãn tiếng Việt (giá trị trùng nghĩa với nhãn Việt sẵn có thì bỏ khỏi danh sách)
_REASON_VI = {"Theft": "Thất thoát", "Damage": "Hư hỏng", "System Error": "Lỗi hệ thống", "Counting Error": "Đếm sai",
              "Expired/Discarded": "Hết hạn / loại bỏ", "Receiving Error": "Sai khi nhận hàng", "Other": "Khác"}


def reason_labels(valid):
    """{nhãn tiếng Việt: giá trị lưu}, theo thứ tự, không trùng nhãn (UX-RT-G2-06)."""
    out = {}
    for v in valid:
        lab = _REASON_VI.get(v, v)
        if lab not in out:
            out[lab] = v
    return out


def _legacy_loose_writedown(r):
    from supplycore.m9_stocktake.doctype.sc_stock_reconciliation.sc_stock_reconciliation import _legacy_loose_writedown as f
    return f(r)


def sign_minutes(c, reason=None):
    """(6) Hội đồng ký biên bản (PF-08): dòng chênh phải có nguyên nhân (UX-V36-02: ghi được ngay khi ký)."""
    if c.status != TO_SIGN:
        frappe.throw(_("Chưa đến bước ký biên bản"))
    # UX-D4-08: nguyên nhân phải thuộc danh sách hợp lệ (trường Select) — gõ tay làm đợt kẹt khi ghi sổ
    valid = [o for o in (frappe.get_meta("SC ICS Item").get_field("reason").options or "").split("\n") if o]
    # UX-RT-G2-06: danh sách chỉ nhãn tiếng Việt, không trùng nghĩa; nhập nhãn Việt của giá trị cũ thì ghi giá trị cũ
    labels = reason_labels(valid)
    if reason and reason not in valid:
        reason = labels.get((reason or "").strip(), reason)
    if reason and reason not in valid:
        frappe.throw(_("Nguyên nhân \"{0}\" không hợp lệ — chọn một trong: {1}").format(reason, ", ".join(labels)))
    members = {m.user: m for m in frappe.get_doc("SC Council", c.council).members} if c.council else {}
    m = members.get(frappe.session.user)
    if not _is_manager() and not (m and "chủ tịch" in (m.council_role or "").lower()):
        frappe.throw(_("Chủ tịch hội đồng ký biên bản"), frappe.PermissionError)
    miss = []
    nobatch = []
    for s in c.sheets:
        for r in frappe.get_all("SC ICS Item", filters={"parent": s.sheet},
                                fields=["name", "idx", "item", "difference", "reason", "batch", "system_qty"]):
            # UX-RT-G1-05 / D3-06: dòng chênh của vật tư quản lý lô phải có lô (không sinh tồn âm không lô)
            # UX-R5-G2-02: trừ dòng ghi giảm tồn cũ chưa gắn lô (cùng ngoại lệ với phiếu đếm / phiếu điều chỉnh)
            if abs(flt(r.difference)) > 1e-9 and not r.batch and frappe.get_cached_value("SC Item", r.item, "has_batch_no") \
                    and not _legacy_loose_writedown(r):
                nobatch.append(_("phiếu {0} dòng {1} ({2})").format(s.sheet, r.idx, r.item))
            if abs(flt(r.difference)) > 1e-9 and not r.reason:
                if reason:
                    frappe.db.set_value("SC ICS Item", r.name, "reason", reason, update_modified=False)
                    continue
                miss.append(_("phiếu {0} dòng {1} ({2})").format(s.sheet, r.idx, r.item))
    if nobatch:
        frappe.throw(_("Dòng chênh lệch của vật tư quản lý theo lô chưa có lô: {0} — mở phiếu đếm, chọn lô cho dòng rồi ký lại.").format(
            "; ".join(nobatch[:10])), title=_("Thiếu lô"))
    if miss:
        frappe.throw(_("Chưa ghi nguyên nhân chênh lệch cho {0} — chọn nguyên nhân trong hộp ký.").format("; ".join(miss[:10])),
                     title=_("Thiếu nguyên nhân"))
    c.signed_by, c.signed_on, c.status = frappe.session.user, now(), TO_APPROVE
    c.save()
    return c.status


def before_submit_campaign(c):
    if c.status != TO_APPROVE:
        frappe.throw(_("Biên bản chưa được ký — chưa xử lý chênh lệch"))
    for s in c.sheets:  # BR03
        if frappe.db.exists("SC ICS Item", {"parent": s.sheet, "is_counted": 0}):
            frappe.throw(_("Phiếu {0} còn dòng chưa có SL chốt").format(s.sheet), title=_("F26-BR03"))
    from supplycore.utils import period_lock
    for wh in _whs(c):  # BR04
        period_lock.check(getdate(c.cutoff_time), wh)


def on_submit_campaign(c):
    """(8) AC03: SC Stock Reconciliation theo từng phiếu, ngày ghi sổ = ngày chốt; E3 hàng hỏng → Biệt trữ (nháp)."""
    cut = get_datetime(c.cutoff_time)
    for s in c.sheets:
        sh = frappe.get_doc("SC Inventory Count Sheet", s.sheet)
        diff = [r for r in sh.items if abs(flt(r.difference)) > 1e-9]
        # UX-V36-03: phiếu đếm đã có phiếu điều chỉnh đang hiệu lực (dữ liệu cũ) — không điều chỉnh lần hai
        old_sr = sh.get("stock_reconciliation")
        if old_sr and frappe.db.get_value("SC Stock Reconciliation", old_sr, "docstatus") == 1:
            diff = []
        if diff:
            sr = frappe.new_doc("SC Stock Reconciliation")
            sr.update({"posting_date": cut.date(), "posting_time": cut.strftime("%H:%M:%S"), "warehouse": sh.warehouse,
                       "count_sheet": sh.name, "remarks": _("Đợt kiểm kê {0}").format(c.name),
                       "investigation_notes": _("Biên bản đợt {0} — hội đồng ký {1}").format(c.name, frappe.utils.format_datetime(c.signed_on, "dd/MM/yyyy HH:mm") if c.signed_on else "")})  # UX-V37-07
            for r in diff:
                now_qty = _sle_qty(r.item, sh.warehouse, r.batch)
                sr.append("items", {"item": r.item, "uom": r.uom, "batch": r.batch, "bin_location": r.bin_location,
                                    "actual_qty": now_qty + flt(r.difference), "valuation_rate": flt(r.valuation_rate),
                                    "reason": r.reason, "remarks": r.responsible_party or r.remarks})
            sr.flags.ignore_permissions = True
            sr.flags.from_campaign = True
            sr.flags.sc_skip_backdate = True  # UX-RT-G3-01: chứng từ hệ thống sinh, ngày ghi sổ = thời điểm chốt (có thể > 3 ngày)
            sr.insert()
            sr.submit()
            s.db_set("stock_reconciliation", sr.name, update_modified=False)
            sh.db_set("stock_reconciliation", sr.name, update_modified=False)
        for r in sh.items:  # E3
            if flt(r.damaged_qty) > 0 and r.batch:
                ch = frappe.get_doc({"doctype": "SC Batch Status Change", "batch": r.batch, "item": r.item, "to_status": "Biệt trữ",
                                     "warehouse": sh.warehouse, "qty": flt(r.damaged_qty),
                                     "reason": _("Hỏng / hết hạn phát hiện khi kiểm kê {0} — đề xuất chuyển Chờ hủy").format(c.name)})
                ch.flags.ignore_permissions = True
                # HDND-D-06: frappe.db.savepoint() không phải context manager (v15 / v16) — savepoint / rollback tường minh;
                # lỗi không nuốt im lặng: ghi Error Log và báo người dùng
                frappe.db.savepoint("f26_e3")
                try:
                    ch.insert()
                except Exception as e:
                    frappe.db.rollback(save_point="f26_e3")
                    frappe.log_error(title="F26 E3", message=frappe.get_traceback())
                    frappe.msgprint(_("Không lập được phiếu chuyển Biệt trữ cho lô {0} ({1}, SL hỏng {2}): {3} — lập tay phiếu "
                                      "đổi trạng thái lô.").format(r.batch, r.item, f"{flt(r.damaged_qty):g}",
                                                                   frappe.utils.strip_html(str(e))[:200]),
                                    title=_("Chưa chuyển Biệt trữ"), indicator="orange")
    c.db_set("status", DONE)


def cancel_campaign(c, reason=None):
    if c.docstatus != 0 or c.status in (DONE,):
        frappe.throw(_("Không hủy được"))
    if not _is_manager():
        frappe.throw(_("Quản lý kho hủy đợt"), frappe.PermissionError)
    reason = (reason or "").strip()
    if not reason:  # HDND-D-14: server cũng bắt buộc lý do (không chỉ giao diện)
        frappe.throw(_("Nhập lý do hủy đợt kiểm kê"), title=_("Thiếu lý do hủy"))
    for s in c.sheets:
        ds = frappe.db.get_value("SC Inventory Count Sheet", s.sheet, "docstatus")
        if ds == 0:
            frappe.db.set_value("SC Inventory Count Sheet", s.sheet, "status", "Cancelled")
        elif ds == 1:
            # UX-V57-05: phiếu đếm đã ghi sổ khi chốt đếm (chưa có điều chỉnh tồn) → hủy theo đợt
            sh = frappe.get_doc("SC Inventory Count Sheet", s.sheet)
            sh.flags.ignore_permissions = True
            sh.flags.ignore_links = True
            sh.flags.sc_campaign_cancel = True
            sh.cancel()
    # UX-V57-05 / V58-01: ghi thẳng trạng thái — không lưu lại cả đợt (bảng phiếu đếm trỏ tới phiếu vừa hủy sẽ bị
    # kiểm tra liên kết chặn; số liệu tổng kết giữ nguyên làm hồ sơ)
    c.db_set({"status": "Đã hủy",
              "remarks": "\n".join(filter(None, [c.remarks, _("Hủy: {0}").format(reason)]))})
    return "Đã hủy"


# ---------------------------------------------------------------------------
# Khóa giao dịch kho khi đang đếm (hook SLE before_insert)
# ---------------------------------------------------------------------------
def check_freeze(doc, method=None):
    if doc.voucher_type == "SC Stock Reconciliation" or frappe.flags.in_install or frappe.flags.in_migrate:
        return
    hit = frappe.db.sql("""SELECT c.name FROM `tabSC Stock Count Campaign` c JOIN `tabSC User Scope Warehouse` w
        ON w.parent = c.name AND w.parenttype = 'SC Stock Count Campaign'
        WHERE c.status IN ('Đang đếm', 'Đếm lại') AND c.freeze_transactions = 1 AND w.warehouse = %s LIMIT 1""", doc.warehouse)
    if hit:
        frappe.throw(_("{0} đang kiểm kê (đợt {1}) — giao dịch kho bị khóa đến khi chốt đếm").format(  # UX-V57-08: tên kho đã có chữ "Kho"
            doc.warehouse if str(doc.warehouse).lower().startswith("kho") else _("Kho {0}").format(doc.warehouse), hit[0][0]),
                     title=_("Đang kiểm kê"))


@frappe.whitelist()
def progress(campaign):
    """Bảng tiến độ: không có tồn sổ (dùng được cho người đếm)."""
    c = frappe.get_doc("SC Stock Count Campaign", campaign)
    _summary(c)
    return {"status": c.status, "blind": c.blind_count, "total": c.total_lines, "counted": c.counted_lines,
            "recount": c.recount_lines, "diff": c.diff_lines, "surplus": c.surplus_value, "shortage": c.shortage_value,
            "sheets": [{"sheet": s.sheet, "warehouse": s.warehouse, "total": s.total_lines, "counted": s.counted_lines,
                        "recount": s.recount_lines, "stock_reconciliation": s.stock_reconciliation} for s in c.sheets]}


def _assert_whole_count(item, qty, label):
    """UX-R9-G2-07: ĐVT của vật tư là số nguyên (must_be_whole_number) → chặn số lẻ, câu báo tiếng Việt."""
    from supplycore.m4_wms.doctype.bin_location.bin_location import assert_whole_qty
    assert_whole_qty(item, qty, label)


@frappe.whitelist(methods=["POST"])
def set_damaged(sheet, row, damaged_qty):
    """UX-V57-03: SL hỏng / hết hạn phát hiện khi đếm (không đổi SL đếm, không đổi người đếm)."""
    sh, c = _sheet_and_campaign(sheet)
    if sh.docstatus != 0:
        frappe.throw(_("Phiếu đếm đã ghi sổ"))
    r = next((x for x in sh.items if x.name == row), None)
    if not r:
        frappe.throw(_("Dòng không thuộc phiếu đếm"))
    if not cint(r.is_counted):
        frappe.throw(_("Nhập SL đếm trước"))
    d = _parse_count_qty(damaged_qty)
    counted = flt(r.recount_actual_qty) if r.counted_by_2 else flt(r.actual_qty)
    # UX-R9-G2-02 (R7-G2-03): đếm mù — số so sánh là số đếm của NGƯỜI KHÁC (người đếm lần 2 chưa đếm lại, hoặc người
    # đếm lần 1 sau khi người khác đếm lại) → không nêu số, và không cho dò số đó qua câu báo (phải tự đếm trước)
    owner = r.counted_by_2 if r.counted_by_2 else r.counted_by_1
    blind_other = bool(sh.get("blind_active")) and not _is_manager() and owner != frappe.session.user
    if blind_other:
        frappe.throw(_("Đếm mù: SL hỏng / hết hạn do người có số đếm cuối của dòng này nhập (hoặc Trưởng phòng / quản lý kho). "
                       "Nếu anh/chị được giao đếm lại, nhập SL đếm lại trước."), title=_("Không nhập được"))
    if d < 0:
        frappe.throw(_("SL hỏng / hết hạn không âm"))
    if d > counted + 1e-9:
        from supplycore.utils.printing import fmt_qty
        frappe.throw(_("SL hỏng phải từ 0 đến SL đếm ({0})").format(fmt_qty(counted)))  # UX-R8-G2-07: 1,5
    _assert_whole_count(r.item, d, _("SL hỏng / hết hạn"))  # UX-R9-G2-07
    r.db_set("damaged_qty", d, update_modified=False)
    return {"damaged_qty": d}
