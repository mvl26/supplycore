"""UX vòng 13 — tồn kho khớp sổ kho, chân bảng R-02, cảnh báo ngân sách, KTT ký đối chiếu, rà soát BHYT thiếu mã.
bench --site <site> run-tests --module supplycore.tests.test_ux_v13"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from supplycore.utils.stock_reports import net_loose


class TestUxV13(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_net_loose_fefo(self):
        rows = [{"item": "X", "warehouse": "W", "batch": "B2", "qty": 100, "value": 1000, "expiry_date": "2028-01-01"},
                {"item": "X", "warehouse": "W", "batch": "B1", "qty": 30, "value": 300, "expiry_date": "2027-01-01"},
                {"item": "X", "warehouse": "W", "batch": None, "qty": -50, "value": -520}]
        out = net_loose(rows)
        by = {r["batch"]: r for r in out}
        self.assertNotIn("B1", by)  # lô hết hạn sớm bị trừ hết trước
        self.assertEqual(by["B2"]["qty"], 80)
        self.assertAlmostEqual(sum(flt(r["qty"]) for r in out), 80)
        self.assertAlmostEqual(sum(flt(r["value"]) for r in out), 780)  # tổng giá trị = sổ kho
        self.assertEqual(by[None]["qty"], 0)  # phần chênh giá trị giữ lại một dòng không lô

    def test_reports_match_ledger(self):
        from supplycore.api.frontend import stock_balance
        from supplycore.m8_accounting.api.financial_reports import inventory_value_report
        q, v = frappe.db.sql("SELECT SUM(qty_change), SUM(stock_value_difference) FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0")[0]
        inv = inventory_value_report(limit=100000)
        self.assertAlmostEqual(inv["total_qty"], flt(q), places=3)
        # UX-V35-02: dòng SL 0 còn giá trị tách riêng (residual_value) — tồn + chênh lệch = sổ kho
        self.assertAlmostEqual(inv["total_value"] + inv["residual_value"] - inv.get("estimated_adjustment", 0), flt(v), delta=1)  # UX-D5-13
        bal = stock_balance()
        if len(bal) < 500:
            self.assertAlmostEqual(sum(flt(r["qty"]) for r in bal), flt(q), places=3)

    def test_r02_footer_identity(self):
        from supplycore.utils.stock_reports import stock_movement
        rows = stock_movement(from_date="2026-12-01", to_date="2026-12-31", merge_temp=1)
        lo = sum(flt(r.ledger_opening_value) for r in rows)
        lc = sum(flt(r.ledger_closing_value) for r in rows)
        self.assertAlmostEqual(lo + sum(flt(r.in_value) for r in rows) - sum(flt(r.out_value) for r in rows), lc, delta=1)

    def test_recon_signed_by_chief_accountant(self):
        rule = frappe.get_doc("SC Approval Rule", "Đối chiếu công nợ NCC")
        self.assertEqual(rule.steps[0].role, "SupplyCore Chief Accountant")

    def test_review_has_bhyt_group(self):
        from supplycore.utils.item_master import review
        self.assertIn("missing_bhyt", review())
