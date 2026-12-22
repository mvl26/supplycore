"""Tài liệu test người dùng (Đợt 3, 7, 12–14, M2–M3): kiểm tra kho khi ghi sổ.

bench --site <site> run-tests --module supplycore.tests.test_ux_userdoc_stock
"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today


def _stock_row():
    """(item, warehouse, batch, qty) có tồn khả dụng, lô còn hạn, kho dùng được."""
    rows = frappe.db.sql("""
        SELECT sle.item, sle.warehouse, sle.batch, SUM(sle.qty_change) AS q
        FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Batch` b ON b.name = sle.batch
        JOIN `tabSC Warehouse` w ON w.name = sle.warehouse
        WHERE sle.is_cancelled = 0 AND COALESCE(b.blocked, 0) = 0 AND b.disabled = 0
          AND (b.qc_status IS NULL OR b.qc_status IN ('', 'Accepted'))
          AND b.expiry_date > DATE_ADD(CURDATE(), INTERVAL 30 DAY)
          AND COALESCE(w.sc_is_usable, 1) = 1 AND w.is_group = 0
        GROUP BY sle.item, sle.warehouse, sle.batch
        HAVING q >= 2
        ORDER BY b.expiry_date ASC LIMIT 50""", as_dict=True)
    from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE
    for r in rows:
        if SLE.get_available_qty(r.item, r.warehouse, r.batch) >= 2:
            return r
    return None


def _issue(r, qty, batch=True):
    return frappe.get_doc({"doctype": "SC Stock Entry", "entry_type": "Material Issue", "posting_date": today(),
                           "from_warehouse": r.warehouse, "purpose": "_T userdoc",
                           "items": [{"item": r.item, "qty": qty, "uom": frappe.db.get_value("SC Item", r.item, "uom"),
                                      "batch": r.batch if batch else None, "fefo_override": 1,
                                      "fefo_override_reason": "_T"}]})


class TestUxUserdocStock(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_d13_01_no_negative_on_submit(self):
        r = _stock_row()
        if not r:
            self.skipTest("no stock")
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE
        avail = SLE.get_available_qty(r.item, r.warehouse, r.batch)
        a = _issue(r, avail).insert()
        b = _issue(r, avail).insert()  # nháp thứ hai lưu được (tồn chưa trừ)
        a.submit()
        with self.assertRaises(frappe.ValidationError):
            b.submit()

    def test_d14_01_expired_batch_on_submit(self):
        r = _stock_row()
        if not r:
            self.skipTest("no stock")
        se = _issue(r, 1).insert()
        frappe.db.set_value("SC Batch", r.batch, "expiry_date", add_days(today(), -1), update_modified=False)
        with self.assertRaises(frappe.ValidationError):
            se.submit()

    def test_d3_07_qty_positive(self):
        r = _stock_row()
        if not r:
            self.skipTest("no stock")
        with self.assertRaises(frappe.ValidationError):
            _issue(r, 0).insert()

    def test_d7_02_batch_required(self):
        r = _stock_row()
        if not r or not frappe.db.get_value("SC Item", r.item, "has_batch_no"):
            self.skipTest("no batched stock")
        from supplycore.m6_transfer.doctype.sc_transfer_request.sc_transfer_request import _batchless_stock
        if _batchless_stock(r.item, r.warehouse) > 0:
            self.skipTest("legacy unbatched stock")
        with self.assertRaises(frappe.ValidationError):
            _issue(r, 1, batch=False).insert()

    def test_d13_02_dr_single_issue(self):
        dr = frappe.db.get_value("SC Dispensing Request", {"status": "Issued", "stock_entry": ["is", "set"]}, "name")
        if not dr:
            self.skipTest("no issued DR")
        se = frappe.new_doc("SC Stock Entry")
        se.purpose = f"Dispensing Request {dr}"
        with self.assertRaises(frappe.ValidationError):
            se._guard_single_issue()

    def test_d3_02_posted_batch_locked(self):
        r = _stock_row()
        if not r:
            self.skipTest("no stock")
        b = frappe.get_doc("SC Batch", r.batch)
        b.expiry_date = add_days(b.expiry_date, 10)
        with self.assertRaises(frappe.ValidationError):
            b.save()

    def test_m23_07_future_mfg(self):
        r = _stock_row()
        if not r:
            self.skipTest("no stock")
        b = frappe.get_doc({"doctype": "SC Batch", "item": r.item, "batch_id": "_T" + frappe.generate_hash(length=6),
                            "manufacturing_date": add_days(today(), 5), "expiry_date": add_days(today(), 800)})
        with self.assertRaises(frappe.ValidationError):
            b.insert()

    def test_d12_02_po_qty_from_server(self):
        poi = frappe.db.get_value("SC Purchase Order Item", {"docstatus": 1, "qty": [">", 0]}, ["name", "parent", "item", "qty"],
                                  as_dict=True)
        if not poi:
            self.skipTest("no PO")
        pr = frappe.new_doc("SC Purchase Receipt")
        pr.purchase_order = poi.parent
        pr.append("items", {"item": poi.item, "qty": 1, "po_item_ref": poi.name, "po_qty": 999999})
        pr._server_po_qty()
        self.assertLessEqual(flt(pr.items[0].po_qty), flt(poi.qty))

    def test_d3_05_bhyt_ceiling_negative(self):
        item = frappe.db.get_value("SC Item", {}, "name")
        d = frappe.get_doc({"doctype": "SC BHYT Code Config", "bhyt_code": "_T", "item": item, "payment_rate": 80,
                            "ceiling_price": -1, "effective_from": today(), "is_active": 0})
        with self.assertRaises(frappe.ValidationError):
            d.insert()

    def test_w05_disposal_permission_first(self):
        u = frappe.db.get_value("User", {"name": ["like", "test.ward%"]}, "name")
        r = _stock_row()
        if not u or not r:
            self.skipTest("no user")
        from supplycore.utils.disposal import make_request
        frappe.set_user(u)
        with self.assertRaises(frappe.PermissionError):
            make_request([{"item": r.item, "warehouse": r.warehouse, "batch_no": r.batch, "qty": 1}])
