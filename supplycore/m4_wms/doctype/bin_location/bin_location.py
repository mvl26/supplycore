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
                "SC-E-BIN-NOT-EMPTY: Bin {0} đang có {1} đơn vị — chuyển hàng trước khi xóa"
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
        """Trả về items hiện ở bin này từ SC SLE (recompute kèm)."""
        return frappe.db.sql("""
            SELECT sle.item, i.item_name, sle.batch,
                   SUM(sle.qty_change) AS net_qty
            FROM `tabSC Stock Ledger Entry` sle
            JOIN `tabSC Item` i ON i.name = sle.item
            WHERE sle.bin_location = %s AND sle.is_cancelled = 0
            GROUP BY sle.item, sle.batch
            HAVING net_qty > 0
            ORDER BY sle.item
        """, self.name, as_dict=True)


# ---------------------------------------------------------------------------
# UX-R7-G2-01: SL đang nằm ở ô kệ
# ---------------------------------------------------------------------------
def bin_group_qty(bin_location: str) -> dict:
    """SL của từng (vật tư, lô) đang ở ô kệ — {(item, batch): qty}.

    Dòng sổ kho xuất / chuyển thường không ghi ô kệ (xuất theo lô, FEFO) nên Σ qty_change tại ô
    không giảm khi xuất. Quy tắc: tổng SL đã xếp ở các ô của một (vật tư, lô) trong kho không
    vượt tồn còn lại của (vật tư, lô) đó ở kho — vượt thì chia lại tồn còn lại theo tỷ lệ SL đã xếp
    (hàng chưa xếp kệ coi như được lấy trước, rồi tới hàng trên kệ).
    """
    wh = frappe.db.get_value("Bin Location", bin_location, "warehouse")
    if not wh:
        return {}
    here = frappe.db.sql("""SELECT item, IFNULL(batch, '') AS batch, SUM(qty_change) AS q
        FROM `tabSC Stock Ledger Entry` WHERE bin_location = %s AND is_cancelled = 0
        GROUP BY item, IFNULL(batch, '')""", bin_location, as_dict=True)
    out = {}
    for g in here:
        placed = flt(g.q)
        if placed <= 1e-9:
            continue
        stock, placed_all = frappe.db.sql("""SELECT COALESCE(SUM(qty_change), 0),
                COALESCE(SUM(CASE WHEN IFNULL(bin_location, '') != '' THEN qty_change ELSE 0 END), 0)
            FROM `tabSC Stock Ledger Entry`
            WHERE item = %s AND warehouse = %s AND IFNULL(batch, '') = %s AND is_cancelled = 0""",
            (g.item, wh, g.batch))[0]
        stock, placed_all = max(flt(stock), 0.0), flt(placed_all)
        q = placed if placed_all <= stock + 1e-9 else (placed * stock / placed_all if placed_all > 1e-9 else 0.0)
        if q > 1e-9:
            out[(g.item, g.batch)] = flt(q, 3)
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
