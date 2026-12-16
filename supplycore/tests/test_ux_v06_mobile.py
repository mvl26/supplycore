"""UX-V06 (mục 0.3 điểm 7): nhận chuyển kho và ghi nhiệt độ trên app di động — cùng kiểm tra như bản web."""
import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE
from supplycore.tests import test_f25_env_monitor as f25
from supplycore.tests import test_f28_transfer_receipt as f28
from supplycore.utils import batch_status as bs
from supplycore.utils import env_monitor, transfer_receipt as trr


class TestUxV06TransferIn(FrappeTestCase):
    setUp = f28.TestF28TransferReceipt.setUp
    _send = f28.TestF28TransferReceipt._send

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_confirm_on_mobile_with_damage(self):
        tr, se = self._send()
        self.assertIn(tr.name, [r.name for r in trr.waiting_list()])
        res = trr.confirm_on_mobile(tr.name, [{"idx": 1, "qty_received": 47, "qty_damaged": 3, "note": "vỡ 3 chai"}])
        self.assertEqual(frappe.db.get_value("SC Transfer Receipt", res["name"], "docstatus"), 1)
        self.assertEqual(SLE.get_qty(self.item, self.dept, self.batch), 47)
        self.assertEqual(SLE.get_qty(self.item, bs.temp_warehouse(self.dept, bs.QUARANTINE), self.batch), 3)

    def test_over_sent_blocked(self):  # F28-BR01 giữ nguyên trên di động
        tr, se = self._send()
        with self.assertRaises(frappe.ValidationError):
            trr.confirm_on_mobile(tr.name, [{"idx": 1, "qty_received": 50, "qty_damaged": 2}])


class TestUxV06Temperature(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_record_reading_and_out_of_range_needs_action(self):
        cls = next(v for v in vars(f25).values() if isinstance(v, type) and issubclass(v, FrappeTestCase) and v is not FrappeTestCase)
        cls.setUp(self)
        ok = env_monitor.record_reading(self.p.name, temperature=5)
        self.assertEqual(ok["out_of_range"], 0)
        with self.assertRaises(frappe.ValidationError):
            env_monitor.record_reading(self.p.name, temperature=12)  # F25-AC01: ngoài ngưỡng phải ghi hành động
        bad = env_monitor.record_reading(self.p.name, temperature=12, action_taken="Chuyển hàng sang tủ dự phòng")
        self.assertEqual(bad["out_of_range"], 1)
