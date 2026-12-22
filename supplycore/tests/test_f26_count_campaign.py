"""F26 — Kiểm kê theo hội đồng. bench --site <site> run-tests --module supplycore.tests.test_f26_count_campaign"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from supplycore.utils import stock_count as sc


def _user(email, roles):
    if not frappe.db.exists("User", email):
        frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0,
                        "roles": [{"role": r} for r in roles]}).insert(ignore_permissions=True)
    return email


class TestF26CountCampaign(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.wh = frappe.db.sql("""SELECT warehouse FROM `tabSC Stock Ledger Entry` WHERE is_cancelled = 0
            GROUP BY warehouse, item, batch HAVING SUM(qty_change) >= 50 LIMIT 1""")[0][0]
        self.c1 = _user("f26count1@example.com", ["SupplyCore Storekeeper"])
        self.c2 = _user("f26count2@example.com", ["SupplyCore Storekeeper"])

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _campaign(self, **kw):
        c = frappe.get_doc(dict({"doctype": "SC Stock Count Campaign", "title": "_T F26", "campaign_type": "Định kỳ",
                                 "warehouses": [{"warehouse": self.wh}], "blind_count": 1, "freeze_transactions": 1,
                                 "recount_threshold_pct": 2}, **kw)).insert()
        c.start()
        return c

    def _rows(self, c):
        sh = frappe.get_doc("SC Inventory Count Sheet", c.sheets[0].sheet)
        return sh, {b.row: b for b in c.book_lines}

    def _count_all(self, c, user, skip=()):
        sh, book = self._rows(c)
        frappe.set_user(user)
        for r in sh.items:
            if r.name not in skip:
                sc.record_count(sh.name, r.name, book[r.name].book_qty)
        frappe.set_user("Administrator")

    def test_ac01_blind(self):
        c = self._campaign()
        frappe.set_user(self.c1)
        sh = frappe.get_doc("SC Inventory Count Sheet", c.sheets[0].sheet)
        self.assertTrue(all(flt(r.system_qty) == 0 for r in sh.items))
        self.assertTrue(sh.hide_system_qty)
        self.assertFalse(frappe.has_permission("SC Stock Count Campaign", "read", c.name))
        res = sc.record_count(sh.name, sh.items[0].name, 1)
        self.assertNotIn("difference", res)

    def test_ac02_recount_other_person(self):
        c = self._campaign()
        sh, book = self._rows(c)
        row = next(r for r in sh.items if book[r.name].book_qty >= 50)
        b = book[row.name].book_qty
        frappe.set_user(self.c1)
        res = sc.record_count(sh.name, row.name, b * 0.95)
        self.assertNotIn("needs_recount", res)  # UX-R3-G2-04: đếm mù — người đếm không thấy cờ Đếm lại
        self.assertEqual(frappe.db.get_value("SC ICS Item", row.name, "needs_recount"), 1)
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value("SC Stock Count Campaign", c.name, "status"), sc.RECOUNT)
        todo = frappe.get_all("ToDo", filters={"reference_name": sh.name}, pluck="allocated_to")
        self.assertNotIn(self.c1, todo)
        frappe.set_user(self.c1)
        with self.assertRaises(frappe.ValidationError):
            sc.record_count(sh.name, row.name, b, round=2)
        frappe.set_user(self.c2)
        sc.record_count(sh.name, row.name, b * 0.95, round=2)
        frappe.set_user("Administrator")

    def test_br03_close_requires_all(self):
        c = self._campaign()
        with self.assertRaises(frappe.ValidationError):
            c.close_counting()

    def test_freeze(self):
        c = self._campaign()
        with self.assertRaises(frappe.ValidationError):
            sc.check_freeze(frappe._dict(voucher_type="SC Stock Entry", warehouse=self.wh))
        sc.check_freeze(frappe._dict(voucher_type="SC Stock Reconciliation", warehouse=self.wh))

    def test_ac03_complete(self):
        c = self._campaign()
        sh, book = self._rows(c)
        row = next(r for r in sh.items if book[r.name].book_qty >= 50)
        b, rate = book[row.name].book_qty, flt(book[row.name].valuation_rate)
        self._count_all(c, self.c1, skip={row.name})
        frappe.set_user(self.c1)
        sc.record_count(sh.name, row.name, b - 5)
        frappe.set_user(self.c2)
        sc.record_count(sh.name, row.name, b - 5, round=2)
        frappe.set_user("Administrator")
        c.reload()
        c.close_counting()
        sh.reload()
        r = next(x for x in sh.items if x.name == row.name)
        self.assertEqual((flt(r.system_qty), flt(r.final_qty), flt(r.difference)), (b, b - 5, -5))
        with self.assertRaises(frappe.ValidationError):
            c.sign_minutes()  # chưa có nguyên nhân
        frappe.db.set_value("SC ICS Item", row.name, "reason", "Thất thoát")
        c.reload()
        c.sign_minutes()
        c.reload()
        c.submit()
        c.reload()
        self.assertEqual(c.status, sc.DONE)
        sr = frappe.get_doc("SC Stock Reconciliation", c.sheets[0].stock_reconciliation)
        self.assertEqual(sr.docstatus, 1)
        self.assertEqual(str(sr.posting_date), str(c.cutoff_time)[:10])
        self.assertAlmostEqual(sum(flt(i.difference) for i in sr.items), -5)
        if rate:
            gl = frappe.get_all("SC GL Entry", filters={"voucher_no": sr.name, "account": "1381"}, fields=["debit"])
            self.assertAlmostEqual(sum(flt(g.debit) for g in gl), 5 * rate, places=0)

    def test_e1_no_freeze(self):
        c = self._campaign(freeze_transactions=0)
        sc.check_freeze(frappe._dict(voucher_type="SC Stock Entry", warehouse=self.wh))  # không khóa

    def test_no_approval_before_sign(self):
        from supplycore.utils import approval
        c = self._campaign()
        with self.assertRaises(frappe.ValidationError):
            approval.start(c)
        sh = frappe.get_doc("SC Inventory Count Sheet", c.sheets[0].sheet)
        with self.assertRaises(frappe.ValidationError):
            sh.submit()  # phiếu thuộc đợt chỉ chốt qua đợt
