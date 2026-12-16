"""UX-P04 (ghi chú hóa đơn đã đề nghị đủ), P-05 (câu báo vượt còn nợ dùng số HĐ NCC, số không đuôi ,00), P-06 (lỗi phạm vi)."""
import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.tests import test_f34_payment_request as f34
from supplycore.utils import payment_request as pr


class TestUxP04P06(FrappeTestCase):
    setUp = f34.TestF34PaymentRequest.setUp
    tearDown = f34.TestF34PaymentRequest.tearDown
    _pi = f34.TestF34PaymentRequest._pi
    _req = f34.TestF34PaymentRequest._req

    def test_p04_schedule_names_open_request(self):
        pi = self._pi(10_000_000, no="INV-P04")
        req = self._req([(pi, 10_000_000, 0)])
        row = next(r for r in pr.schedule(supplier=self.sup) if r.name == pi)
        self.assertEqual(row.available, 0)
        self.assertEqual(row.open_requests, [req.name])

    def test_p05_message_uses_supplier_invoice_no(self):
        pi = self._pi(4_125_000, no="INV-P05")
        with self.assertRaises(frappe.ValidationError) as cm:
            self._req([(pi, 5_000_000, 0)])
        msg = str(cm.exception)
        self.assertIn("INV-P05", msg)
        self.assertNotIn(pi, msg)
        self.assertNotIn(",00", msg)
        self.assertIn("4.125.000", msg)

    def test_p06_scope_message(self):
        from supplycore.api.frontend import get_doc
        with self.assertRaises(frappe.DoesNotExistError) as cm:
            get_doc("SC Transfer Request", "SC-TR-KHONG-CO")
        self.assertNotIn("SC Transfer Request", str(cm.exception))
