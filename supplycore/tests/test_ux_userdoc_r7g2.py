"""Lượt test 7 — nhóm G2 (kho, kiểm kê, lô, thu hồi): R7-G2-01..06, R4-G2-07 / R6-G2-08."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry


def _batch_item():
    r = frappe.db.sql("""SELECT b.item, b.name FROM `tabSC Batch` b JOIN `tabSC Item` i ON i.name = b.item
        WHERE i.disabled = 0 AND i.has_batch_no = 1 AND IFNULL(i.sc_is_chemical, 0) = 0
          AND IFNULL(b.blocked, 0) = 0 LIMIT 1""")
    return r[0] if r else (None, None)


class TestUserDocR7G2(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _wh_bin(self, cap=200):
        tag = frappe.generate_hash(length=6)
        wh = frappe.get_doc({"doctype": "SC Warehouse", "warehouse_name": f"QA R7G2 {tag}"}).insert(ignore_permissions=True)
        b = frappe.get_doc({"doctype": "Bin Location", "warehouse": wh.name, "bin_code": f"QA-R7G2-{tag}",
                            "capacity_qty": cap, "enabled": 1}).insert(ignore_permissions=True)
        return wh.name, b.name

    # R7-G2-01: xếp kệ đúng SL quét, kiểm sức chứa theo SL xếp, ô giảm khi xuất
    def test_01_putaway_exact_qty_capacity_and_issue(self):
        from supplycore.api.wms import confirm_putaway
        from supplycore.m4_wms.doctype.bin_location.bin_location import bin_qty
        item, batch = _batch_item()
        if not item:
            self.skipTest("không có vật tư lô")
        wh, b = self._wh_bin(cap=200)
        SCStockLedgerEntry.post(item, wh, 300, "SC Stock Entry", "QA-R7G2-01", batch=batch, valuation_rate=1000)
        SCStockLedgerEntry.post(item, wh, -47, "SC Stock Entry", "QA-R7G2-01X", batch=batch, valuation_rate=1000)
        before = frappe.db.sql("""SELECT SUM(qty_change), SUM(stock_value_difference) FROM `tabSC Stock Ledger Entry`
            WHERE item=%s AND warehouse=%s AND batch=%s AND is_cancelled=0""", (item, wh, batch))[0]
        # (b) trước đây: "xếp thêm 300 sẽ vượt" dù chỉ xếp 5
        r = confirm_putaway(item, wh, 5, bin_location=b, batch_no=batch)
        self.assertEqual(flt(r["qty"]), 5)
        self.assertEqual(flt(bin_qty(b)), 5)
        self.assertEqual(flt(frappe.db.get_value("Bin Location", b, "current_qty")), 5)
        after = frappe.db.sql("""SELECT SUM(qty_change), SUM(stock_value_difference) FROM `tabSC Stock Ledger Entry`
            WHERE item=%s AND warehouse=%s AND batch=%s AND is_cancelled=0""", (item, wh, batch))[0]
        self.assertAlmostEqual(flt(before[0]), flt(after[0]))  # tách dòng không đổi tồn / giá trị
        self.assertAlmostEqual(flt(before[1]), flt(after[1]), places=2)
        # Sức chứa theo SL thực xếp: 5 + 196 > 200 → chặn
        self.assertRaisesRegex(frappe.ValidationError, "sức chứa", confirm_putaway, item, wh, 196, bin_location=b, batch_no=batch)
        # Không gán quá tồn còn lại của lô
        self.assertRaisesRegex(frappe.ValidationError, "chỉ xếp thêm tối đa 248", confirm_putaway, item, wh, 250,
                               bin_location=b, batch_no=batch)
        # Xuất (dòng không ghi ô) đến khi tồn < SL trên kệ → ô giảm theo tồn còn lại
        SCStockLedgerEntry.post(item, wh, -250, "SC Stock Entry", "QA-R7G2-01Y", batch=batch, valuation_rate=1000)
        self.assertEqual(flt(bin_qty(b)), 3)
        self.assertEqual(flt(frappe.db.get_value("Bin Location", b, "current_qty")), 3)
        SCStockLedgerEntry.post(item, wh, -3, "SC Stock Entry", "QA-R7G2-01Z", batch=batch, valuation_rate=1000)
        self.assertEqual(flt(frappe.db.get_value("Bin Location", b, "current_qty")), 0)
        self.assertEqual(frappe.db.get_value("Bin Location", b, "status"), "Empty")

    # R7-G2-02: số đếm quá lớn → câu báo tiếng Việt
    def test_02_count_qty_too_large(self):
        from supplycore.utils.stock_count import _parse_count_qty
        self.assertEqual(_parse_count_qty("12"), 12)
        self.assertRaisesRegex(frappe.ValidationError, "quá lớn", _parse_count_qty, "1e12")
        self.assertRaisesRegex(frappe.ValidationError, "quá lớn", _parse_count_qty, 8934567890123)
        sh = frappe.new_doc("SC Inventory Count Sheet")
        sh.append("items", {"actual_qty": 1e12})
        self.assertRaisesRegex(frappe.ValidationError, "quá lớn", sh._check_count_bounds)
        sh.items[0].actual_qty = "abc"
        self.assertRaisesRegex(frappe.ValidationError, "không hợp lệ", sh._check_count_bounds)
        sh.items[0].actual_qty = "7"
        sh._check_count_bounds()
        self.assertEqual(sh.items[0].actual_qty, 7)

    # R7-G2-03: đếm mù — người đếm lần 2 không thấy số lần 1
    def test_03_blind_hides_first_count_from_recounter(self):
        sh = frappe.new_doc("SC Inventory Count Sheet")
        sh.blind_active = 1
        sh.append("items", {"actual_qty": 20, "counted_by_1": "test.storekeeper@sc.local", "is_counted": 1})
        sh.items[0].name = "QA-ROW-1"
        frappe.set_user("test.warehouse@sc.local") if frappe.db.exists("User", "test.warehouse@sc.local") else None
        from supplycore.utils.stock_count import _is_manager
        if _is_manager():
            self.skipTest("người dùng thử là quản lý")
        d = sh.as_dict()
        self.assertIsNone(d["items"][0]["actual_qty"])
        self.assertEqual(d["items"][0]["actual_qty_hidden"], 1)
        frappe.set_user("Administrator")
        self.assertEqual(sh.as_dict()["items"][0]["actual_qty"], 20)

    # R7-G2-04: phiếu điều chỉnh tồn đã gửi duyệt bị khóa; rút lại thì sửa được
    def test_04_sr_locked_after_review(self):
        from supplycore.m9_stocktake.doctype.sc_stock_reconciliation import sc_stock_reconciliation as m
        self.assertIn("Review Requested", frappe.get_meta("SC Stock Reconciliation").get_field("status").options)
        sr = frappe.db.get_value("SC Stock Reconciliation", {"docstatus": 0, "status": "Draft"}, "name")
        if not sr:
            self.skipTest("không có phiếu nháp")
        doc = frappe.get_doc("SC Stock Reconciliation", sr)
        if not doc.items:
            self.skipTest("phiếu không có dòng")
        frappe.db.set_value("SC Stock Reconciliation", sr, "status", m.REVIEW_STATUS)
        doc = frappe.get_doc("SC Stock Reconciliation", sr)
        doc.items[0].actual_qty = flt(doc.items[0].actual_qty) + 1
        self.assertRaisesRegex(frappe.ValidationError, "đã gửi duyệt", doc.save, ignore_permissions=True)
        frappe.db.rollback()
        frappe.db.set_value("SC Stock Reconciliation", sr, "status", m.REVIEW_STATUS)
        doc = frappe.get_doc("SC Stock Reconciliation", sr)
        doc.investigation_notes = "QA ghi chú điều tra"  # người duyệt vẫn ghi chú điều tra được
        doc.save(ignore_permissions=True)
        self.assertEqual(frappe.db.get_value("SC Stock Reconciliation", sr, "status"), m.REVIEW_STATUS)
        frappe.set_user(doc.owner if frappe.db.exists("User", doc.owner) else "Administrator")
        doc = frappe.get_doc("SC Stock Reconciliation", sr)
        doc.withdraw_review()
        frappe.set_user("Administrator")
        doc = frappe.get_doc("SC Stock Reconciliation", sr)
        self.assertEqual(doc.status, "Draft")
        doc.items[0].actual_qty = flt(doc.items[0].actual_qty) + 1
        doc.save(ignore_permissions=True)

    # R7-G2-05: SC Item ô số nhận chữ → câu báo nhập liệu, không TypeError
    def test_05_item_numeric_text(self):
        it = frappe.db.get_value("SC Item", {"disabled": 0, "lead_time_days": [">", 0]}, "name")
        if not it:
            self.skipTest("không có vật tư")
        doc = frappe.get_doc("SC Item", it)
        doc.safety_stock = "abc"
        self.assertRaisesRegex(frappe.ValidationError, "phải là số", doc._coerce_numbers)
        doc = frappe.get_doc("SC Item", it)
        doc.lead_time_days = "0"
        self.assertRaisesRegex(frappe.ValidationError, "Lead time", doc.save, ignore_permissions=True)
        self.assertEqual(doc.lead_time_days, 0)
        doc = frappe.get_doc("SC Item", it)
        doc.safety_stock = "5"
        doc._coerce_numbers()
        self.assertEqual(doc.safety_stock, 5)

    # R7-G2-06: thông báo duyệt không ghi "0 đ"; giao việc đúng nghĩa; mục đích phiếu hủy tiếng Việt
    def test_06_wording(self):
        import inspect
        from supplycore.utils import approval
        src = inspect.getsource(approval.notify_step)
        self.assertIn("abs(amt) >= 0.5", src)
        self.assertEqual(approval._fmt_money(1600000), "1.600.000 ₫")
        from supplycore.m10_traceability.doctype.sc_recall_notice import sc_recall_notice
        self.assertNotIn('f"Write Off', inspect.getsource(sc_recall_notice))
        from frappe.translate import clear_cache, get_all_translations
        clear_cache()
        self.assertEqual(get_all_translations("vi").get("{0} assigned {1}: {2}"), "{0} giao cho {1}: {2}")
