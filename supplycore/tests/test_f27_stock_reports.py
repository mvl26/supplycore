"""F27 — Thẻ kho, nhập xuất tồn, khóa kỳ. bench --site <site> run-tests --module supplycore.tests.test_f27_stock_reports"""

import frappe

from supplycore.tests._pr_source import last_pr_source
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from supplycore.utils import stock_reports as sr
from supplycore.utils import period_lock as pl


class TestF27StockReports(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        pl.clear_cache()

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        pl.clear_cache()

    # Kỳ thử ở năm cũ: không trùng kỳ người dùng khóa trên site thử (vd tester khóa/mở lại tháng 11/2026)
    def _close(self, f="2019-11-01", t="2019-11-30"):
        c = frappe.get_doc({"doctype": "SC Period Closing", "period_type": "Tháng", "from_date": f, "to_date": t}).insert()
        c.submit()
        return c

    def test_ac01_locked_period_blocks_receipt(self):
        c = self._close()
        self.assertEqual(frappe.db.get_value("SC Period Closing", c.name, "status"), pl.LOCKED)
        src = last_pr_source()
        pr = frappe.copy_doc(src)
        pr.docstatus, pr.posting_date = 0, "2019-11-30"
        pr.items = pr.items[:1]
        pr.items[0].batch_no = None
        pr.items[0].manufacturing_date = None  # NSX của phiếu mẫu có thể sau 30/11/2019 (kiểm M23-07)
        with self.assertRaises(frappe.ValidationError) as cm:
            pr.insert()
        self.assertIn("khóa", str(cm.exception))
        with self.assertRaises(frappe.ValidationError):  # BR04: sổ cái
            from supplycore.supplycore.doctype.sc_gl_entry.sc_gl_entry import SCGLEntry
            SCGLEntry.post("642", debit=1, voucher_type="Manual", voucher_no="X", posting_date="2019-11-20")
        # E1: mở lại có lý do
        with self.assertRaises(frappe.ValidationError):
            c.reopen("")
        c.reopen("Sai đơn giá phiếu nhập")
        self.assertIsNone(pl.locked_by("2019-11-30"))

    def test_ac02_closing_equals_next_opening(self):
        nov = {(r.item, r.warehouse): r for r in sr.stock_movement("2026-11-01", "2026-11-30")}
        dec = {(r.item, r.warehouse): r for r in sr.stock_movement("2026-12-01", "2026-12-31")}
        self.assertTrue(nov or dec)
        for k in set(nov) | set(dec):
            a = flt(nov[k].closing_qty) if k in nov else 0
            b = flt(dec[k].opening_qty) if k in dec else 0
            self.assertAlmostEqual(a, b, places=6, msg=str(k))
            if k in dec:
                r = dec[k]
                self.assertAlmostEqual(flt(r.opening_qty) + r.in_qty - r.out_qty, flt(r.closing_qty), places=6)

    def test_ac03_stock_card_balances_batch(self):
        from supplycore.supplycore.doctype.sc_stock_ledger_entry.sc_stock_ledger_entry import SCStockLedgerEntry as SLE
        b = frappe.db.sql("""SELECT batch, item FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0 AND IFNULL(batch, '') != ''
            GROUP BY batch, item HAVING COUNT(*) > 1 LIMIT 1""", as_dict=True)[0]
        card = sr.stock_card(b.item, batch=b.batch, from_date="2020-01-01", to_date="2099-12-31")
        whs = frappe.db.sql("SELECT DISTINCT warehouse FROM `tabSC Stock Ledger Entry` WHERE batch = %s", b.batch, pluck=True)
        current = sum(SLE.get_qty(b.item, w, b.batch) for w in whs)
        self.assertAlmostEqual(card["in_qty"] - card["out_qty"], current, places=6)
        self.assertAlmostEqual(card["closing_qty"], current, places=6)

    def test_purchase_classified_and_print(self):
        rows = sr.stock_movement("2026-11-01", "2026-12-31")
        self.assertTrue(any(r.in_purchase_qty > 0 for r in rows))
        html = sr.print_html("stock_movement", from_date="2026-11-01", to_date="2026-12-31")
        self.assertIn("Báo cáo nhập xuất tồn", html)
        it = rows[0].item
        self.assertIn("Thẻ kho", sr.print_html("stock_card", item=it, from_date="2026-11-01", to_date="2026-12-31"))
        sr.export_xlsx("stock_movement", from_date="2026-11-01", to_date="2026-12-31")
        self.assertTrue(frappe.response.get("filecontent"))
        self.assertTrue(isinstance(sr.stock_by_expiry(3650), list))
        self.assertTrue(isinstance(sr.department_usage("2026-11-01", "2026-12-31"), list))
