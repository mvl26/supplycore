"""F23 — Trạng thái lô và kho tạm (Chờ kiểm nhập, Biệt trữ, Chờ hủy, Đang chuyển).

Thiết kế: trạng thái theo VỊ TRÍ do kho tạm thể hiện (mỗi kho chính có 4 kho con, sc_is_usable = 0), trạng thái
KHÓA (Tạm khóa / Thu hồi / Chờ hủy / Đã hủy) đặt trên SC Batch và bật cờ `blocked` có sẵn — nhờ đó mọi truy vấn
tồn khả dụng, FEFO, cấp phát đang lọc `blocked` / `qc_status` tự loại trừ. Lô nằm ở nhiều kho (E1): phần ở kho
tạm không dùng được vì kho không khả dụng; SC Batch hiển thị trạng thái xấu nhất.
"""

import frappe
from supplycore.utils.labels import wh_label  # UX-RT-G3-06
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, now, nowdate

from supplycore.utils import settings

PENDING, AVAILABLE, QUARANTINE, LOCKED, RECALLED, TO_DESTROY, DESTROYED = (
    "Chờ kiểm nhập", "Khả dụng", "Biệt trữ", "Tạm khóa", "Thu hồi", "Chờ hủy", "Đã hủy")
NORMAL, IN_TRANSIT = "Bình thường", "Đang chuyển"
TEMP_ROLES = (PENDING, QUARANTINE, TO_DESTROY, IN_TRANSIT)
LOCK_STATUSES = (LOCKED, RECALLED, TO_DESTROY, DESTROYED)  # bật blocked
RANK = {AVAILABLE: 0, PENDING: 1, QUARANTINE: 2, LOCKED: 3, TO_DESTROY: 4, RECALLED: 5, DESTROYED: 6}
STORE_TYPES = ("Main", "Sub", "Transit")
# UX-R9-G2-01: tập trạng thái QC "dùng được" dùng chung cho FEFO / chọn lô / cấp phát / tự điền phiếu.
# "Conditional" = Đạt có điều kiện (BBKN đã duyệt) — dùng được như "Accepted"; rỗng = lô không qua QC.
USABLE_QC = ("", "Accepted", "Conditional")


def qc_usable(qc_status) -> bool:
    return (qc_status or "") in USABLE_QC


def usable_qc_sql(alias: str = "b") -> str:
    """Điều kiện SQL "QC dùng được" cho bảng SC Batch có bí danh `alias`."""
    return f"IFNULL({alias}.qc_status, '') IN ('', 'Accepted', 'Conditional')"


CHILD_TYPE = {PENDING: "Quarantine", QUARANTINE: "Quarantine", TO_DESTROY: "Quarantine", IN_TRANSIT: "Transit"}

# Chuyển đổi cho phép: (từ, sang) → (vai trò duyệt, vai trò kho đích hoặc None = không chuyển kho)
TRANSITIONS = {
    (PENDING, AVAILABLE): ({"QC Officer", "SupplyCore Manager"}, NORMAL),
    (PENDING, QUARANTINE): ({"QC Officer", "SupplyCore Manager"}, QUARANTINE),
    (AVAILABLE, QUARANTINE): ({"QC Officer", "SupplyCore Manager"}, QUARANTINE),
    (AVAILABLE, LOCKED): ({"QC Officer", "SupplyCore Manager"}, None),
    (QUARANTINE, AVAILABLE): ({"SupplyCore Manager"}, NORMAL),
    (LOCKED, AVAILABLE): ({"SupplyCore Manager"}, None),
    (QUARANTINE, TO_DESTROY): ({"SupplyCore Manager"}, TO_DESTROY),
    (RECALLED, TO_DESTROY): ({"SupplyCore Manager"}, TO_DESTROY),
    (LOCKED, TO_DESTROY): ({"SupplyCore Manager"}, TO_DESTROY),
}


# ---------------------------------------------------------------------------
# Kho tạm
# ---------------------------------------------------------------------------
def wh_role(warehouse):
    return (frappe.get_cached_value("SC Warehouse", warehouse, "sc_warehouse_role") or NORMAL) if warehouse else NORMAL


def is_usable(warehouse) -> bool:
    return wh_role(warehouse) == NORMAL


def main_store(warehouse):
    if not warehouse:
        return None
    if wh_role(warehouse) == NORMAL:
        return warehouse
    return frappe.get_cached_value("SC Warehouse", warehouse, "sc_parent_store")


# Trạng thái theo vị trí của kho tạm (lô "Khả dụng" nằm trong kho Biệt trữ thực chất đang biệt trữ — UX-W01)
ROLE_STATUS = {PENDING: PENDING, QUARANTINE: QUARANTINE, TO_DESTROY: TO_DESTROY}


def status_at(batch, warehouse):
    """Trạng thái của phần lô nằm ở `warehouse`: trạng thái lô hoặc trạng thái theo kho tạm, lấy cái xấu hơn."""
    s = frappe.db.get_value("SC Batch", batch, "sc_batch_status") or computed_status(batch)
    loc = ROLE_STATUS.get(wh_role(warehouse))
    return loc if loc and RANK.get(loc, 0) > RANK.get(s, 0) else s


def lot_status_at(batch, warehouse, lot=None):
    """UX-V71: trạng thái DÙNG ĐƯỢC của phần lô ở `warehouse`.
    - Kho tạm (biệt trữ / chờ hủy / chờ kiểm nhập) → trạng thái theo kho.
    - Trạng thái khóa (tạm khóa, thu hồi, chờ hủy, đã hủy) → áp cả lô.
    - Lô Biệt trữ / Chờ kiểm nhập: nếu lô đang có hàng ở kho tạm cùng loại thì trạng thái đó là của phần ở kho tạm,
      phần ở kho thường vẫn Khả dụng (R-04); nếu không có hàng ở kho tạm thì cả lô bị biệt trữ (đổi trạng thái lô)."""
    lot = lot if lot is not None else (frappe.db.get_value("SC Batch", batch, "sc_batch_status") or "")
    loc = ROLE_STATUS.get(wh_role(warehouse))
    if loc:
        return loc if RANK.get(loc, 0) >= RANK.get(lot, 0) or lot not in LOCK_STATUSES else lot
    if lot in LOCK_STATUSES or not lot or lot == AVAILABLE:
        return lot or AVAILABLE
    temp_roles = {wh_role(s.warehouse) for s in stock_by_wh(batch) if not is_usable(s.warehouse)}
    if any(ROLE_STATUS.get(r) == lot for r in temp_roles):
        return AVAILABLE
    return lot


def resolve_store(warehouse, chosen=None):
    """Kho chính của `warehouse`; kho tạm dùng chung (vd Kho Cách ly QC) không thuộc kho chính nào → dùng kho chọn tay.
    None nếu không xác định được."""
    store = main_store(warehouse)
    if store:
        return store
    if chosen:
        if wh_role(chosen) != NORMAL:
            frappe.throw(_("Kho chính đích {0} phải là kho dùng được (Bình thường)").format(chosen))
        return chosen
    return None


def shared_store_msg(warehouse):
    return _("{0} là kho {1} dùng chung, không thuộc kho chính nào nên hệ thống không biết đưa hàng về đâu. "
             "Chọn \"Kho chính đích\" (kho dùng được sẽ nhận hàng hoặc có kho con Chờ hủy/Biệt trữ tương ứng) rồi lưu lại.").format(
        warehouse, wh_role(warehouse))


def temp_warehouse(store, role):
    """Kho con vai trò `role` của kho chính; kho dùng chung (không thuộc kho chính nào) nếu không có."""
    store = main_store(store)
    w = frappe.db.get_value("SC Warehouse", {"sc_parent_store": store, "sc_warehouse_role": role, "disabled": 0}) if store else None
    if w:
        return w
    shared = frappe.db.sql("""SELECT name FROM `tabSC Warehouse` WHERE sc_warehouse_role = %s AND disabled = 0
        AND IFNULL(sc_parent_store, '') = '' ORDER BY creation LIMIT 1""", role)
    return shared[0][0] if shared else None


def create_temp_children(doc, method=None, force=False):
    """F23-AC04: kho chính mới → 4 kho con. Kho con ngang cấp kho chính (không đổi kho chính thành nhóm).
    force=True: kho loại khác (vd kho khoa nhận hàng thẳng từ NCC — UX-B04) cũng được tạo kho con."""
    if doc.is_group or doc.get("sc_warehouse_role", NORMAL) != NORMAL or (doc.warehouse_type not in STORE_TYPES and not force):
        return
    for role in TEMP_ROLES:
        if frappe.db.exists("SC Warehouse", {"sc_parent_store": doc.name, "sc_warehouse_role": role}):
            continue
        frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": f"{doc.warehouse_name} - {role}",
                        "warehouse_type": CHILD_TYPE[role], "parent_warehouse": doc.parent_warehouse,
                        "sc_warehouse_role": role, "sc_parent_store": doc.name, "storage_condition": doc.get("storage_condition"),
                        "department": doc.department}).insert(ignore_permissions=True)


def validate_warehouse(doc, method=None):
    doc.sc_warehouse_role = doc.sc_warehouse_role or NORMAL
    doc.sc_is_usable = 1 if doc.sc_warehouse_role == NORMAL else 0
    if doc.sc_warehouse_role == NORMAL:
        doc.sc_parent_store = None


# ---------------------------------------------------------------------------
# Trạng thái lô
# ---------------------------------------------------------------------------
def stock_by_wh(batch):
    return frappe.db.sql("""SELECT warehouse, SUM(qty_change) qty FROM `tabSC Stock Ledger Entry`
        WHERE batch = %s AND is_cancelled = 0 GROUP BY warehouse HAVING qty > 0.0000001""", batch, as_dict=True)


def _set_partial(batch, reason=None):
    """UX-V53-02: lô một phần ở kho tạm (Chờ hủy / Biệt trữ…) — trạng thái lô theo phần còn dùng được,
    ghi chú phần đang ở kho tạm (R-04 / thẻ kho hiện theo từng kho)."""
    parts = {}
    for s in stock_by_wh(batch):
        role = wh_role(s.warehouse)
        if role != NORMAL:
            parts[role] = parts.get(role, 0) + flt(s.qty)
    note = "; ".join(f"{_fq(q)} ở kho {r}" for r, q in parts.items())
    frappe.db.set_value("SC Batch", batch, {
        "sc_batch_status": AVAILABLE, "sc_status_since": now(), "blocked": 0, "block_reason": None,
        "sc_status_reason": ((_("Một phần: {0}").format(note) if note else "") + (f" — {reason}" if reason else ""))[:500]})


def _fq(v):
    return f"{flt(v):,.3f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")


def usable_qty(batch):
    """Tồn của lô ở các kho dùng được (không phải kho tạm)."""
    return sum(flt(s.qty) for s in stock_by_wh(batch) if is_usable(s.warehouse))


def computed_status(batch):
    b = frappe.db.get_value("SC Batch", batch, ["sc_batch_status", "qc_status"], as_dict=True)
    if b and b.sc_batch_status in LOCK_STATUSES:
        return b.sc_batch_status
    worst = AVAILABLE
    for s in stock_by_wh(batch):
        role = wh_role(s.warehouse)
        st = {PENDING: PENDING, QUARANTINE: QUARANTINE, TO_DESTROY: TO_DESTROY}.get(role, AVAILABLE)
        if RANK[st] > RANK[worst]:
            worst = st
    if worst == AVAILABLE and b and b.qc_status == "Pending":
        worst = PENDING
    return worst


def set_status(batch, status, reason=None):
    """Đặt trạng thái lô (chỉ gọi từ chứng từ nguồn — BR02). Trạng thái khóa bật blocked."""
    upd = {"sc_batch_status": status, "sc_status_since": now(), "sc_status_reason": (reason or "")[:500]}
    if status in LOCK_STATUSES:
        upd.update({"blocked": 1, "block_reason": (reason or status)[:500], "blocked_by": frappe.session.user, "blocked_at": now()})
    else:
        prev = frappe.db.get_value("SC Batch", batch, "sc_batch_status")
        if prev in LOCK_STATUSES:
            upd.update({"blocked": 0, "block_reason": None})
    frappe.db.set_value("SC Batch", batch, upd)


def refresh(batch, reason=None):
    """Trạng thái theo vị trí (không ghi đè trạng thái khóa)."""
    cur = frappe.db.get_value("SC Batch", batch, "sc_batch_status")
    if cur in LOCK_STATUSES:
        return cur
    st = computed_status(batch)
    if st != cur:
        if st in LOCK_STATUSES and usable_qty(batch) > 1e-9:
            # UX-V52-04: trạng thái theo vị trí (một phần ở kho Chờ hủy) — không khóa phần còn dùng được
            _set_partial(batch, reason)
        else:
            set_status(batch, st, reason)
    return st


QC_BLOCK_PREFIXES = ("QC Rejected by ", "QI ")  # cờ khóa do phiếu KCS đặt (_handle_rejected / Request Replacement)


def clear_qc_block(batch, reason=None):
    """HDND-C-02: hội đồng kiểm nhập kết luận Đạt / Đạt có điều kiện → gỡ cờ blocked do KCS "Không đạt" đặt trước đó.
    Không gỡ khóa của trạng thái khóa (Tạm khóa / Thu hồi / Chờ hủy / Đã hủy) hay khóa từ nguồn khác."""
    b = frappe.db.get_value("SC Batch", batch, ["blocked", "block_reason", "sc_batch_status"], as_dict=True) if batch else None
    if not b or not cint(b.blocked) or b.sc_batch_status in LOCK_STATUSES:
        return False
    if not (b.block_reason or "").startswith(QC_BLOCK_PREFIXES):
        return False
    frappe.db.set_value("SC Batch", batch, {"blocked": 0, "block_reason": None, "blocked_by": None, "blocked_at": None})
    return True


def _move_rows(doc):
    """[(lô, {kho})] các dòng của chứng từ kho (phiếu kho / phiếu trả NCC)."""
    out = []
    for r in doc.get("items") or []:
        b = r.get("batch") or r.get("batch_no")
        if b:
            out.append((b, {r.get("s_warehouse"), r.get("t_warehouse"), r.get("warehouse"),
                            doc.get("from_warehouse"), doc.get("to_warehouse")} - {None, ""}))
    return out


def refresh_after_move(doc, method=None):
    """HDND-C-01: chứng từ xuất / nhập có chạm kho tạm (Biệt trữ, Chờ hủy, Chờ kiểm nhập) — vd phiếu trả NCC hết phần
    không đạt ở kho Biệt trữ, phiếu xuất hủy, hủy phiếu — tính lại trạng thái lô theo vị trí: kho tạm hết hàng thì lô
    về trạng thái theo QC (Khả dụng), không còn bị loại khỏi FEFO. Chứng từ đổi trạng thái (flag sc_status_change)
    tự đặt trạng thái nên bỏ qua; trạng thái khóa không bị ghi đè (refresh)."""
    if doc.flags.get("sc_status_change"):
        return
    if doc.doctype == "SC Purchase Receipt" and not doc.get("is_return"):
        return
    reason = _("{0} {1}").format(_("Hủy") if method == "on_cancel" else _("Theo"), doc.name)
    for b in {b for b, whs in _move_rows(doc) if any(not is_usable(w) for w in whs)}:
        try:
            refresh(b, reason)
        except Exception:
            frappe.log_error(frappe.get_traceback(), "HDND-C-01 refresh_after_move")


def quarantine_plan(batch):
    """HDND-C-05: [(kho đang giữ, SL, kho Biệt trữ của chính kho đó)] cho mọi kho dùng được đang có lô (kho chính,
    kho khoa, tủ trực). Kho chưa có kho con Biệt trữ được tạo khi cần (ensure_temp_warehouse) — không rơi về kho
    tạm của kho khác."""
    out = []
    for s in sorted(stock_by_wh(batch), key=lambda x: -flt(x.qty)):
        if not is_usable(s.warehouse):
            continue
        q = ensure_temp_warehouse(s.warehouse, QUARANTINE)
        if q and q != s.warehouse and main_store(q) == (main_store(s.warehouse) or s.warehouse):
            out.append((s.warehouse, flt(s.qty), q))
        else:
            out.append((s.warehouse, flt(s.qty), None))
    return out


def guard_batch_fields(doc, method=None):
    """F23-BR02 / AC05: không sửa tay trạng thái lô."""
    if doc.is_new() or doc.flags.sc_status_change:
        if doc.is_new() and not doc.sc_batch_status:
            doc.sc_batch_status = PENDING if _pending_mode() else AVAILABLE
            doc.sc_status_since = now()
        return
    before = doc.get_doc_before_save()
    if before and (before.sc_batch_status or "") != (doc.sc_batch_status or ""):
        frappe.throw(_("Trạng thái lô chỉ đổi qua Phiếu đổi trạng thái lô, biên bản kiểm nhập, thu hồi hoặc hủy"),
                     title=_("F23-BR02"))


def _pending_mode():
    return (settings.get("receiving_mode") or "") == "Nhập kho Chờ kiểm nhập"


# ---------------------------------------------------------------------------
# Chuyển kho có kiểm soát
# ---------------------------------------------------------------------------
def transfer(batch, from_wh, to_wh, qty=None, reason=None, posting_date=None):
    """Sinh SC Stock Entry Material Transfer cho lô giữa hai kho (bỏ qua kiểm tra kho tạm — BR01)."""
    if from_wh == to_wh:
        return None
    avail = next((flt(s.qty) for s in stock_by_wh(batch) if s.warehouse == from_wh), 0)
    qty = min(flt(qty) or avail, avail)
    if qty <= 0:
        return None
    item = frappe.db.get_value("SC Batch", batch, "item")
    uom = frappe.db.get_value("SC Item", item, "uom")
    se = frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Transfer", "posting_date": posting_date or nowdate(),
                         "from_warehouse": from_wh, "to_warehouse": to_wh, "purpose": (reason or _("Đổi trạng thái lô"))[:140],  # UX-V10: diễn giải thẻ kho theo nghiệp vụ thật
                         "remarks": (reason or "")[:500],
                         "items": [{"item": item, "uom": uom, "qty": qty, "batch": batch}]})
    se.flags.sc_status_change = True
    se.flags.ignore_permissions = True
    se.insert()
    se.submit()
    return se.name


def check_source_warehouse(doc, method=None):
    """F23-BR01: không xuất, cấp phát, chuyển đi từ kho tạm — trừ sang kho tạm khác, trả NCC, chứng từ đổi trạng thái."""
    if doc.flags.sc_status_change or doc.docstatus == 2:
        return
    src = doc.get("from_warehouse") or doc.get("source_warehouse")
    if not src or is_usable(src):
        return
    dst = doc.get("to_warehouse")
    if doc.doctype == "SC Stock Entry" and doc.get("entry_type") == "Material Transfer" and dst and not is_usable(dst):
        return
    frappe.throw(_("{0} là kho {1}: hàng chưa được phép dùng. Đổi trạng thái lô bằng Phiếu đổi trạng thái lô "
                   "hoặc biên bản kiểm nhập.").format(src, wh_role(src)), title=_("Xuất từ kho tạm (F23-BR01)"))


def receiving_warehouse(pr, row):
    """Phiếu nhận: nhập vào kho Chờ kiểm nhập của kho đích khi cấu hình bật và phiếu cần kiểm nhập."""
    wh = row.get("warehouse") or pr.to_warehouse
    if pr.get("is_return") or not cint(pr.get("qc_required")) or not _pending_mode() or not is_usable(wh):
        return wh
    return ensure_pending_warehouse(wh)


def ensure_temp_warehouse(wh, role):
    """Kho con `role` của chính kho `wh`; kho không phải kho chính (vd kho khoa loại Department) được tạo
    kho con khi cần lần đầu — không rơi về kho dùng chung (UX-B04, UX-V07)."""
    store = main_store(wh) or wh
    own = frappe.db.get_value("SC Warehouse", {"sc_parent_store": store, "sc_warehouse_role": role, "disabled": 0})
    if own:
        return own
    doc = frappe.get_doc("SC Warehouse", store)
    if not doc.is_group:
        create_temp_children(doc, force=True)
        frappe.clear_cache(doctype="SC Warehouse")
    return temp_warehouse(store, role)


def ensure_pending_warehouse(wh):
    """UX-B04: kho nhận không phải kho chính (vd Kho Khoa Dược loại Department) trước đây không có kho con
    Chờ kiểm nhập → hàng vào thẳng kho dùng được. Nay tạo kho con khi nhận hàng lần đầu."""
    return ensure_temp_warehouse(wh, PENDING) or wh


def after_pr_submit(doc, method=None):
    if doc.get("is_return"):
        return
    for b in {r.batch_no for r in doc.items if r.batch_no}:
        refresh(b, _("Nhận theo {0}").format(doc.name))


def release_after_inspection(batch, accepted, reason=None, qty=None):
    """Kiểm nhập xong (QI / biên bản kiểm nhập F21): Chờ kiểm nhập → kho chính (Khả dụng) hoặc → Biệt trữ."""
    entries = []
    for s in stock_by_wh(batch):
        if wh_role(s.warehouse) != PENDING:
            continue
        store = main_store(s.warehouse)
        to = store if accepted else (temp_warehouse(store, QUARANTINE) or s.warehouse)
        se = transfer(batch, s.warehouse, to, qty=qty, reason=reason)
        if se:
            entries.append(se)
    if accepted:
        refresh(batch, reason)
    else:
        set_status(batch, QUARANTINE, reason)
    return entries


def on_qi_update(doc, method=None):
    from supplycore.supplycore.doctype.sc_quality_inspection.sc_quality_inspection import FINALIZED_STATUSES
    if not doc.batch or doc.overall_status not in FINALIZED_STATUSES or doc.flags.sc_released:
        return
    # F21: kiểm nhập theo hội đồng → chỉ biên bản kiểm nhập mới chuyển hàng sang kho chính; phiếu KCS là checklist (BR05)
    from supplycore.utils.inspection_record import active_record_for, council_mode
    if council_mode() or (doc.purchase_receipt and active_record_for(doc.purchase_receipt)):
        return
    if not any(wh_role(s.warehouse) == PENDING for s in stock_by_wh(doc.batch)):
        return
    doc.flags.sc_released = True
    release_after_inspection(doc.batch, doc.overall_status == "Accepted", _("Kết quả kiểm nhập {0}").format(doc.name))


# ---------------------------------------------------------------------------
# Phiếu đổi trạng thái lô
# ---------------------------------------------------------------------------
def validate_change(doc):
    doc.from_status = status_at(doc.batch, doc.warehouse) if doc.warehouse else \
        (frappe.db.get_value("SC Batch", doc.batch, "sc_batch_status") or computed_status(doc.batch))
    key = (doc.from_status, doc.to_status)
    if doc.to_status in (RECALLED, DESTROYED):
        frappe.throw(_("{0} chỉ đặt từ lệnh thu hồi / biên bản hủy").format(doc.to_status))
    if key not in TRANSITIONS:
        # UX-V52-07: chỉ cách làm — các trạng thái được chuyển từ trạng thái hiện tại
        allowed = [t for (f, t) in TRANSITIONS if f == doc.from_status]
        hint = (_("Từ {0} chỉ chuyển được sang: {1}.").format(doc.from_status, ", ".join(allowed)) if allowed
                else _("Lô đang {0} — không chuyển trạng thái bằng phiếu này.").format(doc.from_status))
        if doc.to_status == TO_DESTROY:
            hint += " " + _("Muốn hủy hàng còn dùng được: chuyển sang Biệt trữ (hoặc Tạm khóa) trước, hoặc dùng Kho → \"Hủy vật tư\" → Lập đề nghị hủy.")
        frappe.throw(_("Không được chuyển {0} → {1}. {2}").format(doc.from_status, doc.to_status, hint),
                     title=_("Chuyển trạng thái không hợp lệ"))
    have = next((flt(s.qty) for s in stock_by_wh(doc.batch) if s.warehouse == doc.warehouse), 0)
    if have <= 0 and TRANSITIONS[key][1]:
        frappe.throw(_("Lô {0} không có tồn tại {1}").format(doc.batch, doc.warehouse))
    if flt(doc.qty) > have + 1e-9:
        frappe.throw(_("Số lượng vượt tồn của lô tại kho ({0:g})").format(have))
    if not flt(doc.qty) and have > 0:  # UX-W03: để trống = chuyển cả lô tại kho; ghi rõ số lượng thay vì hiện 0
        doc.qty = have
    target_role = TRANSITIONS[key][1]
    doc.target_warehouse = None
    if target_role:
        store = resolve_store(doc.warehouse, doc.get("target_store"))
        if not store:
            frappe.throw(shared_store_msg(doc.warehouse), title=_("Cần chọn kho chính đích"))
        doc.target_warehouse = store if target_role == NORMAL else temp_warehouse(store, target_role)
        if not doc.target_warehouse:
            frappe.throw(_("{0} chưa có kho con {1} — tạo kho con trong Danh mục kho rồi thử lại").format(wh_label(store), target_role))


def check_change_approver(doc):
    roles, _t = TRANSITIONS[(doc.from_status, doc.to_status)]
    if frappe.session.user != "Administrator" and not (roles | {"System Manager"}) & set(frappe.get_roles()):
        frappe.throw(_("Chuyển {0} → {1} cần {2} duyệt").format(doc.from_status, doc.to_status, ", ".join(sorted(roles))),
                     frappe.PermissionError)


def apply_change(doc):
    reason = _("{0}: {1}").format(doc.name, doc.reason)
    if doc.target_warehouse:
        se = transfer(doc.batch, doc.warehouse, doc.target_warehouse, doc.qty, reason)
        doc.db_set("stock_entry", se)
    if doc.to_status == TO_DESTROY and doc.target_warehouse and usable_qty(doc.batch) > 1e-9:
        # UX-V52-04: chỉ một phần lô sang kho Chờ hủy — phần còn ở kho dùng được không bị khóa
        # (phần đã chuyển nằm ở kho Chờ hủy, kho không khả dụng nên tự loại khỏi tồn khả dụng)
        _set_partial(doc.batch, reason)
    elif doc.to_status in LOCK_STATUSES:
        set_status(doc.batch, doc.to_status, reason)
    else:
        if frappe.db.get_value("SC Batch", doc.batch, "sc_batch_status") in LOCK_STATUSES:
            set_status(doc.batch, doc.to_status, reason)
        refresh(doc.batch, reason)
        if doc.to_status == AVAILABLE and frappe.db.get_value("SC Batch", doc.batch, "qc_status") == "Pending":
            frappe.db.set_value("SC Batch", doc.batch, "qc_status", "Accepted")
            refresh(doc.batch, reason)


# ---------------------------------------------------------------------------
# Thu hồi, hết hạn, quá hạn kiểm nhập
# ---------------------------------------------------------------------------
def on_recall_submit(doc, method=None):
    if not doc.batch_no:
        return
    reason = _("Lệnh thu hồi {0}").format(doc.name)
    for s in stock_by_wh(doc.batch_no):
        if is_usable(s.warehouse):
            q = temp_warehouse(s.warehouse, QUARANTINE)
            if q and q != s.warehouse:
                try:
                    transfer(doc.batch_no, s.warehouse, q, reason=reason)
                except Exception:
                    frappe.log_error(frappe.get_traceback(), "F23 recall transfer")
    set_status(doc.batch_no, RECALLED, reason)


def on_recall_cancel(doc, method=None):
    from supplycore.m10_traceability.doctype.sc_recall_notice.sc_recall_notice import other_active_recall
    if doc.batch_no and other_active_recall(doc.batch_no, doc.name):  # UX-D4-01: lô vẫn đang bị thu hồi theo lệnh khác
        return
    if doc.batch_no:
        _reverse_recall_transfers(doc)  # UX-R4-G2-03
    prev = doc.get("prev_batch_status")
    if doc.batch_no and prev in LOCK_STATUSES and prev != RECALLED \
            and frappe.db.get_value("SC Batch", doc.batch_no, "sc_batch_status") == RECALLED:
        # UX-D4-01: lô đã khóa trước khi thu hồi (vd. Tạm khóa "QC không đạt") → khôi phục trạng thái và lý do cũ
        set_status(doc.batch_no, prev, doc.get("prev_block_reason") or prev)
        return
    if doc.batch_no and frappe.db.get_value("SC Batch", doc.batch_no, "sc_batch_status") == RECALLED:
        set_status(doc.batch_no, QUARANTINE, _("Hủy lệnh thu hồi {0}").format(doc.name))
        frappe.db.set_value("SC Batch", doc.batch_no, "sc_batch_status", AVAILABLE)
        refresh(doc.batch_no)


def _reverse_recall_transfers(doc):
    """UX-R4-G2-03 / D4-01: hủy lệnh thu hồi (không còn lệnh khác) → chuyển trả phần hàng còn nằm ở kho Biệt trữ về kho gốc
    theo đúng các phiếu chuyển lúc ban hành (đảo chiều). Phần đã hủy / trả NCC từ Biệt trữ thì không còn để chuyển.
    UX-R5-G2-01: hàng có thể do lệnh khác (đã hủy trước) chuyển sang Biệt trữ — gom phiếu chuyển của MỌI lệnh thu hồi
    trên lô, trừ phần đã đảo khi hủy các lệnh đó, rồi mới chuyển trả (không vượt SL đang ở Biệt trữ)."""
    names = frappe.get_all("SC Recall Notice", filters={"batch_no": doc.batch_no}, pluck="name") or []
    if doc.name not in names:
        names.append(doc.name)
    fwd_reasons = [_("Lệnh thu hồi {0}").format(n) for n in names]
    back_reasons = [_("Hủy lệnh thu hồi {0} — trả hàng từ Biệt trữ về kho").format(n) for n in names]

    def _sum(reasons):
        return frappe.db.sql("""SELECT se.from_warehouse, se.to_warehouse, SUM(i.qty) qty
            FROM `tabSC Stock Entry` se JOIN `tabSC Stock Entry Item` i ON i.parent = se.name
            WHERE se.docstatus = 1 AND se.entry_type = 'Material Transfer' AND se.remarks IN %s AND i.batch = %s
            GROUP BY se.from_warehouse, se.to_warehouse""", (tuple(reasons), doc.batch_no), as_dict=True)

    moves = _sum(fwd_reasons)
    if not moves:
        return
    done = {(r.from_warehouse, r.to_warehouse): flt(r.qty) for r in _sum(back_reasons)}
    here = {s.warehouse: flt(s.qty) for s in stock_by_wh(doc.batch_no)}
    back = _("Hủy lệnh thu hồi {0} — trả hàng từ Biệt trữ về kho").format(doc.name)
    for m in moves:
        if not m.from_warehouse or not m.to_warehouse:
            continue
        # phần đã chuyển trả trước đó (đảo chiều: từ Biệt trữ → kho gốc)
        left = flt(m.qty) - done.pop((m.to_warehouse, m.from_warehouse), 0)
        qty = min(left, here.get(m.to_warehouse, 0))
        if qty <= 0:
            continue
        transfer(doc.batch_no, m.to_warehouse, m.from_warehouse, qty=qty, reason=back)
        here[m.to_warehouse] = here.get(m.to_warehouse, 0) - qty


def daily_check():
    """BR04: lô hết hạn → Tạm khóa. E2: quá hạn kiểm nhập → pending_inspection."""
    n = 0
    for b in frappe.db.sql("""SELECT name FROM `tabSC Batch` WHERE expiry_date < CURDATE()
            AND IFNULL(sc_batch_status, '') NOT IN %s""", (LOCK_STATUSES,), pluck=True):
        if stock_by_wh(b):
            set_status(b, LOCKED, _("Hết hạn dùng"))
            n += 1
    days = cint(settings.get("inspection_deadline_days")) or 7
    cutoff = add_days(nowdate(), -days)
    rows = frappe.db.sql("""SELECT sle.batch, sle.warehouse, MIN(sle.posting_date) since, SUM(sle.qty_change) qty
        FROM `tabSC Stock Ledger Entry` sle JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        WHERE sle.is_cancelled = 0 AND w.sc_warehouse_role = 'Chờ kiểm nhập' AND IFNULL(sle.batch, '') != ''
        GROUP BY sle.batch, sle.warehouse HAVING qty > 0 AND since <= %s""", cutoff, as_dict=True)
    for r in rows:
        if frappe.db.exists("SC Alert", {"alert_type": "pending_inspection", "resolved": 0, "reference_name": r.batch}):
            continue
        for u in managers_of(r.warehouse):  # HDND-C-04: Quản lý phụ trách kho (phạm vi kho), không lấy 5 người đầu
            frappe.get_doc({"doctype": "SC Alert", "alert_type": "pending_inspection", "severity": "Warning", "alert_date": now(),
                            "reference_doctype": "SC Batch", "reference_name": r.batch, "assigned_to": u,
                            "title": _("Lô {0} chờ kiểm nhập quá {1} ngày").format(r.batch, days),
                            "message": _("Tại {0} từ {1}, {2:g} đơn vị. TT 22/2011: kiểm nhập trong 1 tuần.").format(
                                r.warehouse, getdate(r.since).strftime("%d/%m/%Y"), flt(r.qty))}).insert(ignore_permissions=True)
            n += 1
    return n


def managers_of(*warehouses, scoped_first=False):
    """HDND-C-04: Quản lý (SupplyCore Manager) phụ trách các kho (theo phạm vi kho — utils/scope, xét cả kho chính của
    kho tạm); không ai có phạm vi thì mọi Quản lý. Không còn ai → [None] (cảnh báo chưa giao).

    HDND-D-15 (UX-R10-G2-07): scoped_first=True → có Quản lý được GIAO phạm vi chứa kho này thì chỉ gửi những người đó
    (không gửi cả Quản lý chưa gán phạm vi kho — quyền "mọi kho"); không ai được giao thì như trên."""
    from supplycore.utils.scope import allowed_warehouses
    from supplycore.utils.urgent_request import MANAGER_ROLES, _users_with_roles
    cands = set()
    for w in warehouses:
        if w:
            cands |= {w, main_store(w)} - {None}
    users = _users_with_roles(MANAGER_ROLES)
    out, scoped = [], []
    for u in users:
        try:
            allowed = allowed_warehouses(u)
        except Exception:
            allowed = None
        if allowed is None or not cands or cands & set(allowed):
            out.append(u)
            if allowed is not None and cands and cands & set(allowed):
                scoped.append(u)
    if scoped_first and scoped:
        return scoped[:30]
    return (out or users)[:30] or [None]
