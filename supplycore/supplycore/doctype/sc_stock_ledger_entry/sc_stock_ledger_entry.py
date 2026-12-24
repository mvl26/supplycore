"""SC Stock Ledger Entry — immutable transaction log.

KHÔNG sửa/xóa trực tiếp. Chỉ tạo qua submit của SC Stock Entry / SC Purchase Receipt.
Cancel được thực hiện bằng cách chèn row đối ứng (qty_change đảo dấu) + set is_cancelled.
"""

import frappe
from frappe import _
from frappe.model.document import Document


class SCStockLedgerEntry(Document):

    def on_change(self):
        """Block sửa SLE — chỉ admin được phép qua flag.allow_sle_edit."""
        if not self.flags.allow_sle_edit and not self.is_new():
            frappe.throw(_("SC Stock Ledger Entry là immutable — không được sửa trực tiếp"))

    @staticmethod
    def post(item, warehouse, qty_change, voucher_type, voucher_no, *,
             batch=None, bin_location=None, valuation_rate=0,
             posting_date=None, posting_time=None, voucher_detail_no=None,
             remarks=None):
        """Helper: tạo SLE mới + tính balance_qty từ ledger trước đó."""
        from frappe.utils import flt, today, nowtime
        # UX-RT-G3 D7-04: dòng đối ứng khi hủy mang thời điểm của dòng gốc → phần cập nhật các dòng sau (bên dưới)
        # trừ lại đúng phần dòng gốc đã cộng vào số dư các dòng sau thời điểm đó (hủy phiếu ghi lùi ngày)
        if voucher_detail_no and str(voucher_detail_no).endswith("-CANCEL"):
            orig = frappe.db.get_value("SC Stock Ledger Entry", str(voucher_detail_no)[:-len("-CANCEL")],
                                       ["posting_date", "posting_time"], as_dict=True)
            if orig and orig.posting_date:
                posting_date, posting_time = orig.posting_date, orig.posting_time or "00:00:00"
        posting_date = posting_date or today()
        posting_time = _norm_time(posting_time or nowtime())  # UX-R7-G3-05
        _guard_loose_issue(item, qty_change, batch, voucher_type, voucher_detail_no)
        # UX-D7-04: số dư lũy kế tính theo thời điểm chứng từ (ngày, giờ), không theo thứ tự nhập máy
        previous = frappe.db.sql("""
            SELECT COALESCE(SUM(qty_change), 0)
            FROM `tabSC Stock Ledger Entry`
            WHERE item = %s AND warehouse = %s
              AND COALESCE(batch, '') = COALESCE(%s, '')
              AND is_cancelled = 0
              AND posting_date <= %s AND TIMESTAMP(posting_date, COALESCE(posting_time, '00:00:00')) <= %s
            FOR UPDATE
        """, (item, warehouse, batch, posting_date, _ts(posting_date, posting_time)))[0][0]  # UX-RT-G4-01: locking read
        # UX-R7-G3-05: so sánh theo kiểu thời điểm (TIMESTAMP), không so chuỗi — trước đây COALESCE(posting_time, '00:00:00')
        # thành chuỗi "hh:mm:ss.ffffff" so với tham số "hh:mm:ss" → các dòng CÙNG giây bị loại khỏi "số trước" nhưng lại bị cộng
        # ở bước cập nhật dòng sau → số dư lũy kế sai thứ tự. Thứ tự sổ: (ngày, giờ, lúc tạo, tên) — dòng mới tạo sau cùng nên
        # mọi dòng cùng thời điểm đã có đứng trước nó.
        new_balance = flt(previous) + flt(qty_change)

        sle = frappe.new_doc("SC Stock Ledger Entry")
        sle.posting_date = posting_date or today()
        sle.posting_time = posting_time or nowtime()
        sle.voucher_type = voucher_type
        sle.voucher_no = voucher_no
        sle.voucher_detail_no = voucher_detail_no
        sle.item = item
        sle.warehouse = warehouse
        sle.batch = batch
        sle.bin_location = bin_location
        sle.qty_change = flt(qty_change)
        sle.balance_qty = new_balance
        sle.valuation_rate = flt(valuation_rate)
        sle.stock_value = new_balance * flt(valuation_rate)
        sle.stock_value_difference = flt(qty_change) * flt(valuation_rate)
        # UX-V35-02: xuất hết tồn (SL về 0) thì giá trị về 0 — xuất nốt phần giá trị còn lại, không để SL 0 còn giá trị
        if flt(qty_change) < 0 and flt(previous) > 0 and abs(new_balance) < 1e-9:
            cur = frappe.db.sql("""SELECT COALESCE(SUM(stock_value_difference), 0) FROM `tabSC Stock Ledger Entry`
                WHERE item = %s AND warehouse = %s AND COALESCE(batch, '') = COALESCE(%s, '') AND is_cancelled = 0""",
                                (item, warehouse, batch))[0][0]
            sle.stock_value_difference = -flt(cur)
            sle.stock_value = 0
        sle.remarks = remarks
        sle.flags.allow_sle_edit = True
        sle.insert(ignore_permissions=True)
        # UX-D7-04: ghi lùi ngày → cộng phần thay đổi vào số dư các dòng sổ kho sau thời điểm này
        frappe.db.sql("""UPDATE `tabSC Stock Ledger Entry`
            SET balance_qty = balance_qty + %s, stock_value = (balance_qty) * valuation_rate
            WHERE item = %s AND warehouse = %s AND COALESCE(batch, '') = COALESCE(%s, '') AND is_cancelled = 0
              AND name != %s
              AND posting_date >= %s AND TIMESTAMP(posting_date, COALESCE(posting_time, '00:00:00')) > %s""",
                      (flt(qty_change), item, warehouse, batch, sle.name, posting_date, _ts(posting_date, posting_time)))  # UX-R7-G3-05
        if voucher_detail_no and str(voucher_detail_no).endswith("-CANCEL"):
            _queue_cancel_repost(item, warehouse, batch)  # UX-R9-G3-05
        # QAv3-BUG-BIN-05: update Bin Location.current_qty + status sau mỗi SLE
        if bin_location:
            _refresh_bin_status(bin_location)
        if bin_location and flt(qty_change) < 0:
            # UX-R12-G2-05: xuất ghi ô mà tồn ô thiếu (dữ liệu cũ / điều chỉnh) → diễn biến tồn ô trừ phần thiếu ở ô khác
            # của lô; làm mới sức chứa mọi ô đang giữ lô, không chỉ ô ghi trên dòng
            try:
                from supplycore.m4_wms.doctype.bin_location.bin_location import refresh_bins_for
                refresh_bins_for(item, warehouse, batch)
            except Exception:
                frappe.log_error(title="refresh_bins_for")
        elif not bin_location:  # UX-R7-G2-01: xuất / chuyển không ghi ô → ô đang chứa lô này giảm theo tồn còn lại
            try:
                from supplycore.m4_wms.doctype.bin_location.bin_location import refresh_bins_for
                refresh_bins_for(item, warehouse, batch)
            except Exception:
                frappe.log_error(title="refresh_bins_for")
        return sle.name

    @staticmethod
    def get_qty(item, warehouse, batch=None, for_update=False) -> float:
        """Query tồn kho TỔNG của item+warehouse (+ batch optional).

        TỔNG ở đây = mọi SLE (kể cả batch QC Pending). Dùng cho báo cáo
        kế toán / kiểm kê — cần đối chiếu vật lý. Để check "có cấp phát
        được không" → dùng get_available_qty() (loại trừ Pending/Rejected).
        """
        from frappe.utils import flt
        sql = """
            SELECT COALESCE(SUM(qty_change), 0)
            FROM `tabSC Stock Ledger Entry`
            WHERE item = %s AND warehouse = %s AND is_cancelled = 0
        """
        params = [item, warehouse]
        if batch is not None:
            sql += " AND batch = %s"
            params.append(batch)
        if for_update:  # UX-RT-G4-01
            sql += " FOR UPDATE"
        return flt(frappe.db.sql(sql, tuple(params))[0][0])

    @staticmethod
    def get_available_qty(item, warehouse, batch=None, for_update=False) -> float:
        """BUG-002: tồn kho KHẢ DỤNG — loại trừ batch QC Pending/Rejected.

        Dùng cho mọi nghiệp vụ xuất kho (Material Issue/Transfer, Dispensing).
        Lô chưa qua QC (Pending) hoặc fail QC (Rejected) KHÔNG được cấp phát.

        Logic: JOIN SC Batch on qc_status. SLE không có batch (item chưa
        track lô) coi như available luôn — vì chỉ batch-tracked item mới
        cần QC enforcement.
        """
        from frappe.utils import flt
        sql = """
            SELECT COALESCE(SUM(sle.qty_change), 0)
            FROM `tabSC Stock Ledger Entry` sle
            LEFT JOIN `tabSC Batch` b ON b.name = sle.batch
            WHERE sle.item = %s AND sle.warehouse = %s AND sle.is_cancelled = 0
              AND (sle.batch IS NULL OR sle.batch = ''
                   OR b.qc_status NOT IN ('Pending', 'Rejected'))
              AND (b.blocked IS NULL OR b.blocked = 0)
        """
        params = [item, warehouse]
        if batch is not None:
            sql += " AND sle.batch = %s"
            params.append(batch)
        if for_update:  # UX-RT-G4-01: đọc bản mới nhất sau khi chờ khóa (REPEATABLE-READ)
            sql += " FOR UPDATE"
        return flt(frappe.db.sql(sql, tuple(params))[0][0])


# UX-V31-Q13: chứng từ tự kiểm lô theo luật riêng — kiểm kê/điều chỉnh tồn cho ghi giảm tồn cũ không lô (_legacy_loose_writedown)
_LOOSE_OK_VOUCHERS = {"SC Stock Reconciliation", "SC Stock Count Campaign"}


def _guard_loose_issue(item, qty_change, batch, voucher_type, voucher_detail_no):
    """UX-V31-Q13 (BUG-D7-02, BA 22/12): vật tư quản lý theo lô không xuất / chuyển / cấp phát / tiêu hao "không lô".
    Dòng đối ứng khi hủy chứng từ và điều chỉnh tồn (kiểm kê) không bị chặn. Tồn cũ không lô: Trưởng phòng gán lô bằng
    supplycore.utils.loose_stock.make_assign_batch_adjustment rồi mới xuất."""
    from frappe.utils import flt
    if batch or flt(qty_change) >= 0 or voucher_type in _LOOSE_OK_VOUCHERS or frappe.flags.get("sc_allow_loose_issue"):
        return
    if voucher_detail_no and str(voucher_detail_no).endswith("-CANCEL"):
        return
    if not frappe.get_cached_value("SC Item", item, "has_batch_no"):
        return
    frappe.throw(_("{0} quản lý theo lô — chọn lô khi xuất (không xuất \"không lô\"). Tồn cũ chưa gắn lô: "
                   "Trưởng phòng VT gán lô bằng phiếu điều chỉnh tồn trước khi xuất.").format(item),
                 title=_("Thiếu lô"))


def _norm_time(t):
    """UX-R7-G3-05: giờ chứng từ (chuỗi "h:m:s[.f]", timedelta, time) → chuỗi chuẩn "HH:MM:SS.ffffff"."""
    import datetime
    from frappe.utils import to_timedelta
    if isinstance(t, datetime.datetime):
        t = t.time()
    if isinstance(t, datetime.time):
        return t.strftime("%H:%M:%S.%f")
    td = to_timedelta(t) if not isinstance(t, datetime.timedelta) else t
    if not isinstance(td, datetime.timedelta):  # chuỗi không đọc được — giữ nguyên
        return str(t)
    secs = int(td.total_seconds()) % 86400
    return "%02d:%02d:%02d.%06d" % (secs // 3600, secs // 60 % 60, secs % 60, td.microseconds)


def _ts(d, t):
    """UX-R7-G3-05: thời điểm (ngày + giờ) dạng datetime để so sánh kiểu TIMESTAMP trong SQL."""
    from frappe.utils import get_datetime, getdate
    return get_datetime(f"{getdate(d)} {_norm_time(t)}")


@frappe.whitelist(methods=["POST"])
def repost_balances(item=None, warehouse=None):
    """UX-D7-04: tính lại số dư lũy kế (balance_qty, stock_value) theo thứ tự (ngày, giờ, lúc tạo) — chỉ quản trị."""
    frappe.only_for("System Manager")
    return _repost_balances(item, warehouse)


def _repost_balances(item=None, warehouse=None, batch=None):
    """UX-R8-G3-04: phần tính lại không kiểm quyền — gọi nội bộ (vd. sau khi tách dòng xếp kệ), giới hạn theo
    vật tư / kho / lô (batch="" = dòng không lô)."""
    from frappe.utils import flt
    cond, params = "", []
    if item:
        cond += " AND item = %s"
        params.append(item)
    if warehouse:
        cond += " AND warehouse = %s"
        params.append(warehouse)
    if batch is not None:
        cond += " AND COALESCE(batch, '') = %s"
        params.append(batch or "")
    rows = frappe.db.sql(f"""SELECT name, item, warehouse, COALESCE(batch, '') b, qty_change, valuation_rate, balance_qty
        FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0 {cond}
        ORDER BY item, warehouse, b, posting_date, posting_time, creation, name""", tuple(params), as_dict=True)  # UX-R7-G3-05
    run, key, changed = 0.0, None, 0
    for r in rows:
        k = (r.item, r.warehouse, r.b)
        if k != key:
            key, run = k, 0.0
        run += flt(r.qty_change)
        if abs(flt(r.balance_qty) - run) > 1e-9:
            frappe.db.sql("UPDATE `tabSC Stock Ledger Entry` SET balance_qty = %s, stock_value = %s WHERE name = %s",
                          (run, run * flt(r.valuation_rate), r.name))
            changed += 1
    return {"rows": len(rows), "changed": changed}


def _queue_cancel_repost(item, warehouse, batch):
    """UX-R9-G3-05: hủy chứng từ → dòng đối ứng cùng thời điểm dòng gốc; phần cập nhật "dòng sau" chỉ áp cho thời điểm lớn
    hơn nên dòng khác CÙNG thời điểm (đứng sau dòng gốc) bị lệch lũy kế. Ghi nhận nhóm (vật tư, kho, lô) và tính lại lũy kế
    của nhóm trước khi commit — lúc đó các bên gọi đã đánh dấu cặp gốc / đối ứng is_cancelled."""
    groups = getattr(frappe.local, "sc_sle_cancel_groups", None)
    if groups is None:
        groups = frappe.local.sc_sle_cancel_groups = set()
    groups.add((item, warehouse, batch or ""))
    cb = getattr(frappe.db, "before_commit", None)
    # rollback xóa hàng đợi callback (nhóm cũ còn lại thì tính lại thừa cũng vô hại) → kiểm lại mỗi lần
    if cb is not None and flush_cancel_reposts not in (getattr(cb, "_functions", None) or ()):
        cb.add(flush_cancel_reposts)


def flush_cancel_reposts():
    """UX-R9-G3-05: tính lại lũy kế (balance_qty, stock_value) cho các nhóm vừa có dòng hủy / đảo."""
    groups = getattr(frappe.local, "sc_sle_cancel_groups", None) or set()
    frappe.local.sc_sle_cancel_groups = set()
    for item, warehouse, batch in sorted(groups):
        _repost_balances(item, warehouse, batch)
    return len(groups)


def _refresh_bin_status(bin_location: str):
    """QAv3-BUG-BIN-05: tính lại current_qty + status của Bin Location.

    Gọi sau mỗi SLE post. current_qty = Σ qty_change của SLE tại bin này.
    status:
      - Empty:   current_qty <= 0
      - Full:    current_qty >= capacity_qty (nếu có capacity)
      - In Use:  > 0 và < capacity (hoặc capacity không set)
    """
    from frappe.utils import flt
    if not bin_location or not frappe.db.exists("Bin Location", bin_location):
        return
    from supplycore.m4_wms.doctype.bin_location.bin_location import bin_qty
    current = bin_qty(bin_location)  # UX-R7-G2-01: trừ phần đã xuất / chuyển khỏi kho
    capacity = flt(frappe.db.get_value("Bin Location", bin_location, "capacity_qty"))
    if current <= 0:
        status = "Empty"
    elif capacity > 0 and current >= capacity:
        status = "Full"
    else:
        status = "In Use"
    occupancy_pct = (current / capacity * 100) if capacity > 0 else 0
    frappe.db.set_value("Bin Location", bin_location, {
        "current_qty": current,
        "status": status,
        "occupancy_pct": occupancy_pct,
    }, update_modified=False)
