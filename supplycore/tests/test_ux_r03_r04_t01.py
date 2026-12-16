"""UX-R03 (báo đơn giá theo nguồn), UX-R04 (trạng thái theo lô-kho), UX-T01 (Chủ tịch ký sau cùng, nêu người còn thiếu)."""
import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.api.frontend import stock_balance
from supplycore.tests import test_f17_po_source as f17
from supplycore.tests import test_f21_inspection_record as f21
from supplycore.tests import test_f28_transfer_receipt as f28
from supplycore.utils import batch_status as bs
from supplycore.utils import inspection_record as ir
from supplycore.utils import transfer_receipt as trr


class TestUxR03PriceNotice(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_typed_rate_reset_is_announced(self):
        cls = next(v for v in vars(f17).values() if isinstance(v, type) and issubclass(v, FrappeTestCase) and v is not FrappeTestCase)
        cls.setUp(self)
        frappe.message_log = []
        po = cls._po(self, 5, rate=999999)
        self.assertNotEqual(po.items[0].rate, 999999)
        msgs = " ".join(str(m) for m in frappe.message_log)
        self.assertIn("đơn giá lấy theo hợp đồng", msgs)


class TestUxR04LotWarehouseStatus(FrappeTestCase):
    setUp = f28.TestF28TransferReceipt.setUp
    _send = f28.TestF28TransferReceipt._send

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_damage_marks_only_quarantine_row(self):
        tr, se = self._send()
        rc = frappe.get_doc("SC Transfer Receipt", trr.make_receipt(tr.name))
        rc.items[0].qty_received, rc.items[0].qty_damaged = 48, 2
        rc.save()
        rc.submit()
        rows = {r.warehouse: r for r in stock_balance(batch=self.batch)}
        q = bs.temp_warehouse(self.dept, bs.QUARANTINE)
        self.assertEqual(frappe.db.get_value("SC Warehouse", q, "sc_parent_store"), self.dept)  # V-07: Biệt trữ của kho nhận
        self.assertEqual(rows[q].sc_batch_status, bs.QUARANTINE)
        self.assertEqual(rows[self.dept].sc_batch_status, bs.AVAILABLE)  # trước đây cũng hiện "Biệt trữ"
        self.assertEqual(rows[self.dept].lot_status, bs.QUARANTINE)
        # R-07: gõ một phần mã lô cũng ra
        self.assertTrue(stock_balance(batch=self.batch[:-3]))


class TestUxT01ChairLast(FrappeTestCase):
    setUp = f21.TestF21InspectionRecord.setUp
    _pr = f21.TestF21InspectionRecord._pr
    _record = f21.TestF21InspectionRecord._record

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_chair_told_who_is_missing(self):
        doc = self._record(self._pr())
        ir.send_for_confirmation(doc.name)
        frappe.set_user(f21.TK)
        ir.confirm(doc.name)
        frappe.set_user(f21.MS)
        with self.assertRaises(frappe.ValidationError) as cm:
            ir.confirm(doc.name)
        msg = str(cm.exception)
        self.assertIn("Chủ tịch hội đồng xác nhận sau cùng", msg)
        dd = frappe.db.get_value("User", f21.DD, "full_name") or f21.DD
        self.assertIn(dd, msg)
        frappe.set_user("Administrator")
        self.assertFalse(frappe.db.get_value("SC Inspection Record Member", {"parent": doc.name, "member": f21.MS}, "confirmed"))
