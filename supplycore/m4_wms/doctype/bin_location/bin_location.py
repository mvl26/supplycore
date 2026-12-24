"""Bin Location — vị trí vật lý chi tiết trong Warehouse (M4 / UC-12)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now


class BinLocation(Document):

    def validate(self):
        self._ensure_barcode()
        # UX-D5-14: kho "Đang chuyển" là kho ảo (hàng trên đường) — không có vị trí kệ
        if self.warehouse:
            # UX-RT-G2-01: chỉ kho ảo vai "Đang chuyển"; "Kho Trung chuyển" (loại Transit nhưng là kho chính có tồn) vẫn có bin
            role = frappe.db.get_value("SC Warehouse", self.warehouse, "sc_warehouse_role")
            if role == "Đang chuyển":
                # UX-RT-G2-07: tên kho đã có chữ "Kho" — không lặp
                frappe.throw(_("{0} là kho hàng đang chuyển — không tạo vị trí (bin) trong kho này").format(self.warehouse))
        if self.temperature_controlled:
            if self.min_temperature is not None and self.max_temperature is not None:
                if self.max_temperature <= self.min_temperature:
                    frappe.throw(_("Nhiệt độ max phải lớn hơn min"))

    def as_dict(self, *args, **kwargs):
        # UX-R9-G2-03: kho đang kiểm kê đếm mù — người đếm không đọc SL đang ở ô qua frappe.client.get / REST
        d = super().as_dict(*args, **kwargs)
        if self.warehouse and frappe.session.user != "Administrator":
            from supplycore.utils.stock_count import blind_warehouses_for
            if self.warehouse in blind_warehouses_for():
                d.update({"current_qty": None, "occupancy_pct": None, "status": None})
        return d

    def _ensure_barcode(self):
        """Tự sinh barcode = bin_code khi tạo vị trí (nếu chưa có).

        User vẫn có thể đè bằng mã GS1 riêng.
        """
        if not self.barcode and self.bin_code:
            self.barcode = self.bin_code

    def on_trash(self):
        """UC-12 ngoại lệ: không cho xóa bin đang có hàng."""
        qty = bin_qty(self.name)  # UX-R7-G2-01
        if qty > 0.001:
            frappe.throw(_(
                "Bin {0} đang có {1} đơn vị — chuyển hàng trước khi xóa (Mã: SC-E-BIN-NOT-EMPTY)"
            ).format(self.bin_code, qty))

    @frappe.whitelist()
    def recompute_occupancy(self):
        """UC-12 bước 5: tính current_qty + occupancy_pct + status."""
        qty = bin_qty(self.name)  # UX-R7-G2-01: trừ phần đã xuất / chuyển khỏi kho
        cap = flt(self.capacity_qty)
        pct = (qty / cap * 100) if cap > 0 else 0
        if qty <= 0.001:
            st = "Empty"
        elif cap > 0 and pct >= 95:
            st = "Full"
        else:
            st = "In Use"
        self.db_set("current_qty", qty)
        self.db_set("occupancy_pct", pct)
        self.db_set("status", st)
        self.db_set("last_recomputed_at", now())
        from supplycore.utils.guards import stock_hidden  # UX-R10-G2-02: người đếm mù / ngoài phạm vi / tích hợp
        if frappe.session.user != "Administrator" and stock_hidden(self.warehouse):
            return {"current_qty": None, "occupancy_pct": None, "status": None, "hidden": 1}
        return {"current_qty": qty, "occupancy_pct": pct, "status": st}

    @frappe.whitelist()
    def get_barcode_label_data(self):
        """UC-12 bước 6: trả data để in nhãn barcode qua Frappe Print Format."""
        return {
            "barcode": self.barcode or self.name,
            "bin_code": self.bin_code,
            "warehouse": self.warehouse,
            "zone": self.zone,
            "rack": self.rack,
            "shelf": self.shelf,
            "level": self.level,
            "capacity_qty": self.capacity_qty,
            "capacity_uom": self.capacity_uom,
            "url": f"/app/bin-location/{self.name}",
        }

    @frappe.whitelist()
    def get_current_inventory(self):
        """Trả về items hiện ở bin này — UX-R8-G2-01: cùng cách tính tồn ô (bin_group_qty), không cộng thô sổ kho."""
        from supplycore.utils.guards import stock_hidden  # UX-R10-G2-02: gọi qua run_doc_method cũng qua hàng rào chung
        if frappe.session.user != "Administrator" and stock_hidden(self.warehouse):
            return []
        out = []
        for (item, batch), q in sorted(bin_group_qty(self.name).items()):
            out.append(frappe._dict(item=item, item_name=frappe.get_cached_value("SC Item", item, "item_name"),
                                    batch=batch or None, net_qty=q))
        return out


# ---------------------------------------------------------------------------
# UX-R7-G2-01: SL đang nằm ở ô kệ
# ---------------------------------------------------------------------------
def _whole_uom(item: str) -> bool:
    """UX-R8-G2-01: ĐVT của vật tư phải là số nguyên (Cái, Đôi, Chai…)."""
    uom = frappe.get_cached_value("SC Item", item, "uom") if item else None
    return bool(uom and frappe.get_cached_value("SC UOM", uom, "must_be_whole_number"))


def assert_whole_qty(item: str, qty, label=None):
    """UX-R9-G2-07: ĐVT nguyên (must_be_whole_number) → chặn số lẻ ở xếp kệ / nhập đếm (câu báo tiếng Việt)."""
    q = flt(qty)
    if abs(q - round(q)) > 1e-9 and _whole_uom(item):
        from supplycore.utils.printing import fmt_qty
        uom = frappe.get_cached_value("SC Item", item, "uom")
        frappe.throw(_("{0} {1} không hợp lệ: đơn vị tính \"{2}\" của vật tư {3} chỉ nhận số nguyên.").format(
            label or _("Số lượng"), fmt_qty(q), uom, item), title=_("Số lượng phải là số nguyên"))


def _split_lot(stock: float, placed: dict, whole: bool) -> dict:
    """UX-R8-G2-01: chia tồn còn lại `stock` của một (vật tư, kho, lô) cho các ô {bin: SL đã xếp}.

    Tổng các ô không vượt tồn lô. Hàng chưa xếp kệ coi như được lấy trước; tổng đã xếp vượt tồn thì
    chia tồn theo tỷ lệ SL đã xếp — ĐVT nguyên thì làm tròn số nguyên (phần dư lớn nhất), không ra 2,414.
    """
    placed = {b: flt(q) for b, q in placed.items() if flt(q) > 1e-9}
    stock = max(flt(stock), 0.0)
    total = sum(placed.values())
    if not placed or stock <= 1e-9:
        return {}
    if total <= stock + 1e-9:
        return {b: flt(q, 3) for b, q in placed.items()}
    shares = {b: q * stock / total for b, q in placed.items()}
    if not whole:
        return {b: flt(v, 3) for b, v in shares.items() if flt(v, 3) > 0}
    import math
    units = int(math.floor(stock + 1e-9))
    base = {b: min(int(math.floor(v + 1e-9)), int(math.floor(placed[b] + 1e-9))) for b, v in shares.items()}
    left = units - sum(base.values())
    for b in sorted(shares, key=lambda k: (-(shares[k] - base[k]), k)):
        if left <= 0:
            break
        if base[b] + 1 <= placed[b] + 1e-9:
            base[b] += 1
            left -= 1
    return {b: float(v) for b, v in base.items() if v > 0}


def bin_pick_key(bin_location: str):
    """UX-R11-G2-01: thứ tự lấy hàng giữa các ô của cùng một lô — theo mã ô (bin_code), rồi tên ô.

    Nguồn quy tắc DUY NHẤT cho hướng dẫn FEFO (fefo_pick_guide), phân bổ ô khi ghi sổ phiếu xuất / chuyển
    (pick_plan) và diễn biến tồn ô khi dòng xuất không ghi ô (_replay_bins).
    """
    return ((frappe.get_cached_value("Bin Location", bin_location, "bin_code") or bin_location or ""), bin_location or "")


def ordered_bins(bins: dict) -> list:
    """UX-R11-G2-01: [(ô, SL)] theo thứ tự lấy hàng (bin_pick_key)."""
    return sorted(((b, q) for b, q in (bins or {}).items()), key=lambda kv: bin_pick_key(kv[0]))


def pick_plan(unplaced, bins: dict, qty) -> list:
    """UX-R11-G2-01: chia `qty` cần lấy của một lô ở kho → [(ô hoặc '' = chưa xếp ô, SL)].

    Hàng chưa xếp ô lấy trước, rồi tới từng ô theo ordered_bins. Phần vượt tồn (nếu có) trả ở dòng '' cuối.
    """
    need, out = flt(qty), []
    places = ([("", flt(unplaced))] if flt(unplaced) > 1e-9 else []) + [(b, flt(q)) for b, q in ordered_bins(bins) if flt(q) > 1e-9]
    for b, avail in places:
        if need <= 1e-9:
            break
        take = min(avail, need)
        out.append((b, flt(take, 6)))
        need -= take
    if need > 1e-9:
        if out and out[0][0] == "":
            out[0] = ("", flt(out[0][1] + need, 6))
        else:
            out.append(("", flt(need, 6)))
    return out


def lot_bin_splits(items=None, warehouse=None, batch=None, bin_location=None, as_of=None) -> dict:
    """UX-R8-G2-01: nguồn chung cho mọi màn theo ô kệ (tồn ô, FEFO, Tồn kho, tra cứu nhanh).

    Trả {(item, warehouse, batch): {"stock": tồn lô ở kho, "bins": {bin_location: SL đang ở ô},
    "unplaced": phần chưa xếp ô (≥ 0)}} — batch '' cho dòng không lô.
    """
    conds, params = ["sle.is_cancelled = 0"], {}
    if items is not None:
        items = [i for i in ([items] if isinstance(items, str) else items) if i]
        if not items:
            return {}
        conds.append("sle.item IN %(items)s"); params["items"] = tuple(items)
    if warehouse:
        conds.append("sle.warehouse = %(wh)s"); params["wh"] = warehouse
    if batch is not None:
        conds.append("IFNULL(sle.batch, '') = %(bt)s"); params["bt"] = batch or ""
    if bin_location:  # chỉ các (vật tư, kho, lô) từng xếp vào ô này
        conds.append("""(sle.item, sle.warehouse, IFNULL(sle.batch, '')) IN (SELECT x.item, x.warehouse, IFNULL(x.batch, '')
            FROM `tabSC Stock Ledger Entry` x WHERE x.bin_location = %(bin)s AND x.is_cancelled = 0)""")
        params["bin"] = bin_location
    if as_of:
        conds.append("sle.posting_date <= %(asof)s"); params["asof"] = as_of
    rows = frappe.db.sql(f"""SELECT sle.item, sle.warehouse, IFNULL(sle.batch, '') AS batch,
            IFNULL(sle.bin_location, '') AS bin, SUM(sle.qty_change) AS q
        FROM `tabSC Stock Ledger Entry` sle WHERE {' AND '.join(conds)}
        GROUP BY sle.item, sle.warehouse, IFNULL(sle.batch, ''), IFNULL(sle.bin_location, '')""", params, as_dict=True)
    groups = {}
    for r in rows:
        g = groups.setdefault((r.item, r.warehouse, r.batch), {"stock": 0.0, "placed": {}})
        g["stock"] += flt(r.q)
        if r.bin:
            g["placed"][r.bin] = flt(r.q)
    # UX-R10-G2-01: ô còn hàng tính theo diễn biến sổ kho theo thời gian, không cộng dồn mọi lần xếp
    live = _replay_bins([k for k, g in groups.items() if g["placed"]], conds, params)
    out = {}
    for key, g in groups.items():
        placed = live.get(key, g["placed"]) if g["placed"] else {}
        bins = _split_lot(g["stock"], placed, _whole_uom(key[0]))
        out[key] = {"stock": flt(g["stock"], 6), "bins": bins, "raw": g["placed"],
                    "unplaced": max(flt(g["stock"] - sum(bins.values()), 6), 0.0)}
    return out


def _replay_bins(keys, conds, params) -> dict:
    """UX-R10-G2-01: SL còn ở từng ô của mỗi (vật tư, kho, lô) theo thứ tự sổ kho.

    Lô nhập lại sau khi tồn cũ đã xuất hết: các dòng nhập cũ vẫn mang ô cũ (A-02-01 8, B-01-01 4) trong khi
    dòng xuất không ghi ô → cộng thô theo ô rồi chia tỷ lệ sẽ dẫn người lấy hàng tới ô đã trống.
    Duyệt sổ theo thời gian: nhập có ô → thêm vào ô; xuất ghi ô → trừ ô đó; xuất không ghi ô → trừ phần chưa
    xếp ô trước, rồi trừ theo thứ tự ô của hướng dẫn lấy hàng (bin_pick_key — UX-R11-G2-01, trước đây FIFO theo lần
    xếp nên lệch với hướng dẫn FEFO). Ô về 0 thì bỏ. Trả {key: {bin: SL > 0}}.
    """
    if not keys:
        return {}
    keyset = set(keys)
    c = list(conds) + ["sle.item IN %(_rb_items)s", "sle.warehouse IN %(_rb_whs)s"]
    p = dict(params, _rb_items=tuple({k[0] for k in keys}), _rb_whs=tuple({k[1] for k in keys}))
    rows = frappe.db.sql(f"""SELECT sle.item, sle.warehouse, IFNULL(sle.batch, '') AS batch,
            IFNULL(sle.bin_location, '') AS bin, sle.qty_change AS q
        FROM `tabSC Stock Ledger Entry` sle WHERE {' AND '.join(c)}
        ORDER BY sle.posting_date, sle.posting_time, sle.creation, sle.name""", p, as_dict=True)
    state = {}  # key -> {"unplaced": float, "layers": [[bin, qty], ...] theo thứ tự nhập}
    for r in rows:
        key = (r.item, r.warehouse, r.batch)
        if key not in keyset:
            continue
        st = state.setdefault(key, {"unplaced": 0.0, "layers": []})
        q = flt(r.q)
        if q > 0:
            if r.bin:
                st["layers"].append([r.bin, q])
            else:
                st["unplaced"] += q
            continue
        need = -q
        if r.bin:  # xuất / điều chỉnh ghi đúng ô → trừ ô đó (lần xếp cũ trước)
            for lay in st["layers"]:
                if need <= 1e-9:
                    break
                if lay[0] == r.bin and lay[1] > 1e-9:
                    take = min(lay[1], need); lay[1] -= take; need -= take
        else:  # xuất không ghi ô → hàng chưa xếp kệ trước, rồi từng ô theo thứ tự lấy hàng (UX-R11-G2-01)
            take = min(max(st["unplaced"], 0.0), need)
            st["unplaced"] -= take; need -= take
            for b in sorted({lay[0] for lay in st["layers"] if lay[1] > 1e-9}, key=bin_pick_key):
                for lay in st["layers"]:
                    if need <= 1e-9:
                        break
                    if lay[0] == b and lay[1] > 1e-9:
                        take = min(lay[1], need); lay[1] -= take; need -= take
        for lay in st["layers"]:  # còn thiếu (ô ghi trên dòng xuất không đủ) → trừ các lần xếp cũ nhất
            if need <= 1e-9:
                break
            if lay[1] > 1e-9:
                take = min(lay[1], need); lay[1] -= take; need -= take
        if need > 1e-9:
            st["unplaced"] -= need  # xuất vượt tồn → âm ở phần chưa xếp ô
    out = {}
    for key, st in state.items():
        bins = {}
        for b, q in st["layers"]:
            if q > 1e-9:
                bins[b] = bins.get(b, 0.0) + q
        out[key] = {b: flt(q, 6) for b, q in bins.items()}
    return out


def expand_lot_rows(rows, splits, bin_location=None, include_unplaced=True):
    """UX-R8-G2-01: tách các dòng tồn theo (item, warehouse, batch) thành dòng theo ô kệ đúng tồn ô.

    Mỗi dòng ra có bin_location / bin_code / qty (và value chia theo tỷ lệ SL nếu dòng có value).
    Phần chưa xếp ô → dòng bin_location None; tồn âm giữ nguyên ở dòng chưa xếp ô.
    """
    out = []
    for r in rows:
        stock = flt(r.get("qty"))
        g = splits.get((r.get("item"), r.get("warehouse"), r.get("batch") or "")) or {"bins": {}, "unplaced": max(stock, 0.0)}
        parts = ordered_bins(g["bins"])  # UX-R11-G2-01: cùng thứ tự với hướng dẫn lấy hàng
        unplaced = g["unplaced"] if stock > 1e-9 else stock
        if include_unplaced and abs(unplaced) > 1e-9:
            # tồn âm (xuất ghi ô vượt tồn) → hiện ở ô bị xuất âm nhiều nhất, không có thì dòng chưa xếp ô
            neg_bin = None
            if unplaced < 0:
                raw = {b: q for b, q in (g.get("raw") or {}).items() if q < -1e-9}
                neg_bin = min(raw, key=raw.get) if raw else None
            parts = [(neg_bin, unplaced)] + parts
        for b, q in parts:
            if bin_location and b != bin_location:
                continue
            x = dict(r)
            x["bin_location"] = b
            x["bin_code"] = (frappe.get_cached_value("Bin Location", b, "bin_code") or b) if b else ""
            x["qty"] = flt(q, 6)
            if "value" in r:
                x["value"] = flt(r.get("value")) * flt(q) / stock if abs(stock) > 1e-9 else flt(r.get("value"))
            if "is_negative" in r:
                x["is_negative"] = 1 if flt(q) < 0 else 0
            out.append(frappe._dict(x))
    return out


def bin_group_qty(bin_location: str) -> dict:
    """SL của từng (vật tư, lô) đang ở ô kệ — {(item, batch): qty}.

    Dòng sổ kho xuất / chuyển thường không ghi ô kệ (xuất theo lô, FEFO) nên Σ qty_change tại ô
    không giảm khi xuất. Quy tắc: tổng SL đã xếp ở các ô của một (vật tư, lô) trong kho không
    vượt tồn còn lại của (vật tư, lô) đó ở kho — vượt thì chia lại tồn còn lại theo tỷ lệ SL đã xếp
    (hàng chưa xếp kệ coi như được lấy trước, rồi tới hàng trên kệ). UX-R8-G2-01: ĐVT nguyên → số nguyên.
    """
    wh = frappe.db.get_value("Bin Location", bin_location, "warehouse")
    if not wh:
        return {}
    out = {}
    for (it, _wh, bt), g in lot_bin_splits(warehouse=wh, bin_location=bin_location).items():
        q = g["bins"].get(bin_location)
        if q and q > 1e-9:
            out[(it, bt)] = q
    return out


def bin_qty(bin_location: str) -> float:
    """UX-R7-G2-01: tổng SL đang ở ô kệ (đã trừ phần xuất / chuyển khỏi kho)."""
    return flt(sum(bin_group_qty(bin_location).values()), 3)


def refresh_bins_for(item: str, warehouse: str, batch=None):
    """UX-R7-G2-01: sau khi xuất / chuyển (dòng sổ kho không ghi ô) → tính lại các ô đang chứa (vật tư, lô)."""
    bins = frappe.db.sql("""SELECT DISTINCT bin_location FROM `tabSC Stock Ledger Entry`
        WHERE item = %s AND warehouse = %s AND IFNULL(batch, '') = %s AND is_cancelled = 0
          AND IFNULL(bin_location, '') != ''""", (item, warehouse, batch or ""), pluck=True)
    from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import _refresh_bin_status
    for b in bins:
        _refresh_bin_status(b)


def bin_location_query(user=None, doctype=None):
    """UX-R9-G2-03: danh sách vị trí kệ — phạm vi hết hạn không thấy gì (D6-01); vị trí của kho đang kiểm kê đếm mù
    không hiện với người đếm (cột current_qty là tồn sổ của ô)."""
    from supplycore.utils.scope import expired_scope_query
    exp = expired_scope_query(user, doctype)
    if exp:
        return exp
    from supplycore.utils.stock_count import blind_condition
    cond = blind_condition("`tabBin Location`.warehouse", user)
    return cond[len(" AND "):] if cond else ""
