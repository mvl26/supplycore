"""F38 — Phân tích ABC, ABC-VEN. bench --site <site> run-tests --module supplycore.tests.test_f38_abc_analysis"""

import time

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate

from supplycore.utils import abc_analysis as abc


class TestF38ABC(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _new(self, **kw):
        return frappe.get_doc(dict({"doctype": "SC ABC Analysis", "from_date": "2026-01-01", "to_date": nowdate(),
                                    "basis": abc.BASIS_PURCHASE}, **kw)).insert()

    def test_ac01_classes_match_hand_table(self):
        vals = [("I01", 500), ("I02", 200), ("I03", 100), ("I04", 60), ("I05", 50), ("I06", 40), ("I07", 20), ("I08", 15),
                ("I09", 10), ("I10", 5)]
        rows, total = abc.classify(vals, 80, 95)
        self.assertEqual(total, 1000)
        # tay: lũy kế 50, 70, 80 | 86, 91, 95 | 97, 98.5, 99.5, 100
        self.assertEqual([r[5] for r in rows], list("AAABBBCCCC"))
        self.assertEqual([r[4] for r in rows], [50, 70, 80, 86, 91, 95, 97, 98.5, 99.5, 100])
        rows2, _t = abc.classify([("X", 10), ("Y", 10)], 80, 95)  # hòa giá trị → thứ tự ổn định theo mã
        self.assertEqual([r[1] for r in rows2], ["X", "Y"])

    def test_br01_thresholds(self):
        with self.assertRaises(frappe.ValidationError):
            self._new(threshold_a=95, threshold_b=80)
        with self.assertRaises(frappe.ValidationError):
            self._new(threshold_a=80, threshold_b=100)

    def test_purchase_basis_totals_and_unused(self):
        d = self._new()
        exp = frappe.db.sql("""SELECT SUM(IF(pr.is_return, -1, 1) * pri.amount) FROM `tabSC Purchase Receipt Item` pri
            JOIN `tabSC Purchase Receipt` pr ON pr.name = pri.parent WHERE pr.docstatus = 1 AND pr.posting_date BETWEEN %s AND %s""",
                            ("2026-01-01", nowdate()))[0][0]
        self.assertAlmostEqual(d.total_value, flt(exp), delta=1)
        self.assertAlmostEqual(d.lines[-1].cum_pct, 100, delta=0.01)
        self.assertEqual(d.count_a + d.count_b + d.count_c, d.item_count)
        used = {l.item for l in d.lines}
        self.assertFalse(used & {u.item for u in d.unused_items})
        self.assertEqual(d.unused_count, frappe.db.count("SC Item", {"disabled": 0, "is_stock_item": 1}) - len(used & set(
            frappe.get_all("SC Item", filters={"disabled": 0, "is_stock_item": 1}, pluck="name"))))

    def test_ac02_matrix_cell_items(self):
        d = self._new()
        m = abc.r14(d.name)["matrix"]
        self.assertEqual(len(m["cells"]), 12)
        self.assertEqual(sum(c["count"] for c in m["cells"]), d.item_count)
        for cls in "ABC":
            for ven in abc.VEN_ORDER:
                items = abc.r14(d.name, cls, ven).get("items") or []
                self.assertEqual({i["item"] for i in items}, {l.item for l in d.lines if l.abc_class == cls and l.ven_class == ven})
                self.assertTrue(all(i["abc_class"] == cls and i["ven_class"] == ven for i in items))

    def test_submit_updates_items_br02_and_cancel(self):
        prev = frappe.get_all("SC ABC Analysis", filters={"docstatus": 1}, pluck="name", order_by="to_date desc, creation desc", limit=1)
        d = self._new()
        d.submit()
        top = d.lines[0].item
        self.assertEqual(frappe.db.get_value("SC Item", top, "sc_abc_class"), d.lines[0].abc_class)
        if d.unused_items:
            self.assertEqual(frappe.db.get_value("SC Item", d.unused_items[0].item, "sc_abc_class"), abc.UNUSED)
        with self.assertRaises(frappe.ValidationError):
            abc.compute(d)  # BR02
        d.cancel()
        back = frappe.db.get_value("SC Item", top, "sc_abc_analysis")
        if prev and frappe.db.exists("SC ABC Analysis Line", {"parent": prev[0], "item": top}):
            self.assertEqual(back, prev[0])  # trả về phân tích đã chốt trước
        else:
            self.assertIsNone(back)

    def test_r13_r15_and_card(self):
        # UX-R7-TEST: thẻ lấy phân tích đã chốt có kỳ đến ngày muộn nhất → dùng kỳ không sớm hơn mọi phân tích có sẵn trên site
        last_to = frappe.db.sql("SELECT MAX(to_date) FROM `tabSC ABC Analysis` WHERE docstatus = 1")[0][0]
        to_date = max(str(last_to or nowdate()), nowdate())
        a = self._new(threshold_a=70, threshold_b=90, to_date=to_date)
        b = self._new(to_date=to_date)
        b.submit()
        r = abc.r13(a.name)
        self.assertEqual(len(r["curve"]), a.item_count)
        self.assertAlmostEqual(r["curve"][-1]["x"], 100, delta=0.01)
        cmp = abc.r15(a.name, b.name)
        diff = [l.item for l in a.lines if l.abc_class != next(x.abc_class for x in b.lines if x.item == l.item)]
        self.assertEqual(sorted(r["item"] for r in cmp["rows"]), sorted(diff))
        card = abc.dashboard_card()
        self.assertEqual(card["name"], b.name)

    def test_his_basis_uses_actual_cost(self):
        d = self._new(basis=abc.BASIS_HIS)
        exp = frappe.db.sql("""SELECT -SUM(stock_value_difference) FROM `tabSC Stock Ledger Entry` WHERE voucher_type = 'SC Consumption Record'
            AND is_cancelled = 0 AND posting_date BETWEEN %s AND %s""", ("2026-01-01", nowdate()))[0][0]
        self.assertAlmostEqual(d.total_value, flt(exp), delta=1)

    def test_ac03_performance_3000_items(self):
        vals = [(f"I{i:05d}", (i * 7919) % 100000 + 1) for i in range(3000)]
        t = time.time()
        rows, _total = abc.classify(vals, 80, 95)
        self.assertEqual(len(rows), 3000)
        t0 = time.time()
        d = self._new(basis=abc.BASIS_ISSUE, from_date="2025-12-16")
        self.assertLess(time.time() - t, 30)
        self.assertLess(time.time() - t0, 30)
        self.assertEqual(d.basis, abc.BASIS_ISSUE)
