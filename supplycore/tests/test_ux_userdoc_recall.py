"""Tài liệu test người dùng: thu hồi (D4-02, D4-03) và điều tra thất thoát (D4-15)."""

import inspect

import frappe
from frappe.tests.utils import FrappeTestCase


class TestUserDocRecall(FrappeTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_d4_02_03_holding_from_real_stock(self):
        from supplycore.utils.batch_status import stock_by_wh
        b = frappe.db.sql("""SELECT batch, item FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0 AND IFNULL(batch,'') != ''
            GROUP BY batch, item HAVING SUM(qty_change) > 1 LIMIT 1""", as_dict=True)
        if not b:
            self.skipTest("no stock")
        rn = frappe.new_doc("SC Recall Notice")
        rn.batch_no, rn.item = b[0].batch, b[0].item
        total = sum(s.qty for s in stock_by_wh(rn.batch_no))
        alloc = rn._holding(min(total, 1))
        self.assertTrue(alloc and abs(sum(q for _w, q in alloc) - min(total, 1)) < 1e-6)
        with self.assertRaises(frappe.ValidationError):
            rn._holding(total + 1000)

    def test_d4_03_return_uses_valuation(self):
        from supplycore.m10_traceability.doctype.sc_recall_notice import sc_recall_notice as m
        src = inspect.getsource(m.SCRecallNotice.create_return_to_supplier)
        self.assertIn("_valuation", src)
        self.assertNotIn('"rate": 0', src)

    def test_d4_15_new_rules(self):
        from supplycore.m10_traceability.api.investigation import _detect_stock_rules
        rows = _detect_stock_rules(None, None, None, None)
        self.assertIsInstance(rows, list)
        for r in rows:
            self.assertIn(r["finding_type"], ("Negative Balance", "Zero Qty", "Missing Batch"))
        opts = frappe.get_meta("SC Investigation Finding").get_field("finding_type").options
        self.assertIn("Negative Balance", opts)

    def test_d4_15_report_needs_conclusion_and_other_approver(self):
        d = frappe.new_doc("SC Investigation Report")
        d.owner = "Administrator"
        with self.assertRaises(frappe.ValidationError):
            d.before_submit()
        d.conclusion, d.recommendation = "Kết luận", "Khuyến nghị"
        u = "test.ward@sc.local"
        if frappe.db.exists("User", u):
            d.owner = "someone@x"
            frappe.set_user(u)
            with self.assertRaises(frappe.PermissionError):
                d.before_submit()
            frappe.set_user("Administrator")
        d.owner = u
        d.before_submit()  # Administrator vẫn kết thúc được
