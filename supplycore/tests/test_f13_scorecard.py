"""F13 — Đánh giá NCC. bench --site <site> run-tests --module supplycore.tests.test_f13_scorecard"""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.utils import scorecard as sc


class TestF13Scorecard(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.sup = frappe.db.get_value("SC Supplier", {"disabled": 0}, "name")
        # bản chấm kỳ mới hơn (dữ liệu khác) chặn cập nhật NCC — test chỉ kiểm logic của kỳ đang chấm (rollback sau test)
        frappe.db.set_value("SC Supplier", self.sup, "sc_scorecard_on", None, update_modified=False)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _card(self, manual="3", **kw):
        d = frappe.get_doc(dict({"doctype": "SC Supplier Scorecard", "supplier": self.sup, "period_from": "2026-01-01",
                                 "period_to": "2026-06-30"}, **kw)).insert()
        for r in d.lines:
            if r.source == "Tay":
                r.manual_rating = manual
        d.save()
        return d

    def test_ac01_on_time_80(self):
        lines = [frappe._dict(name=f"x{i}", parent="PO", qty=10, closed=0, received=10, due="2026-03-10",
                              last="2026-03-09" if i < 8 else "2026-03-15") for i in range(10)]
        d = frappe._dict(supplier=self.sup, exclusions=[])
        score, raw = sc.metric(d, "on_time", {"lines": lines})
        self.assertEqual(score, 80)
        self.assertIn("8/10", raw)

    def test_grades(self):
        self.assertEqual([sc.grade_of(x) for x in (85, 84.9, 70, 69, 50, 49.9)], ["A", "B", "B", "C", "C", "D"])

    def test_e1_insufficient_data(self):
        with patch.object(sc, "_receipts", return_value=["a", "b"]), patch.object(sc, "metric", return_value=(100, "x")):
            d = self._card()
        self.assertEqual((d.grade, d.insufficient_data, d.recommendation), ("Không đủ dữ liệu", 1, "Không xếp hạng"))

    def test_ac02_grade_d_proposes_suspension(self):
        with patch.object(sc, "_receipts", return_value=["a", "b", "c"]), patch.object(sc, "metric", return_value=(40, "x")):
            d = self._card(manual="1")
            self.assertEqual(d.grade, "D")
            self.assertEqual(d.recommendation, "Đề xuất tạm ngừng")
            d.submit()
        s = frappe.db.get_value("SC Supplier", self.sup, ["sc_scorecard_grade", "sc_suspension_proposed", "rating", "sc_last_scorecard"],
                                as_dict=True)
        self.assertEqual((s.sc_scorecard_grade, s.sc_suspension_proposed, s.sc_last_scorecard), ("D", 1, d.name))
        self.assertAlmostEqual(s.rating, round(d.total_score / 20, 2))
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "supplier_suspend_proposed", "reference_name": self.sup}))

    def test_weighted_total(self):
        with patch.object(sc, "_receipts", return_value=["a", "b", "c"]), patch.object(sc, "metric", return_value=(80, "x")):
            d = self._card(manual="5")  # 85% × 80 + 15% × 100 = 83
        self.assertEqual((d.total_score, d.grade), (83, "B"))

    def test_manual_required_before_submit(self):
        with patch.object(sc, "_receipts", return_value=["a", "b", "c"]), patch.object(sc, "metric", return_value=(80, "x")):
            d = self._card(manual=None)
            with self.assertRaises(frappe.ValidationError):
                d.submit()

    def test_template_weights(self):
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({"doctype": "SC Supplier Scorecard Template", "template_name": "Sai trọng số",
                            "criteria": [{"criterion": "A", "source": "Tay", "weight": 50}]}).insert()

    def test_e2_exclusion(self):
        po = frappe.db.get_value("SC Purchase Order", {"docstatus": 1}, ["name", "supplier", "schedule_date"], as_dict=True)
        if not po or not po.schedule_date:
            self.skipTest("không có PO")
        d = frappe._dict(supplier=po.supplier, period_from="2000-01-01", period_to="2099-12-31", exclusions=[])
        n = len(sc._po_lines(d))
        d.exclusions = [frappe._dict(purchase_order=po.name, purchase_receipt=None)]
        self.assertLess(len(sc._po_lines(d)), n)

    def test_generate(self):
        out = sc.generate("2026-01-01", "2026-12-31")
        self.assertTrue(out["created"])
        again = sc.generate("2026-01-01", "2026-12-31")
        self.assertFalse(again["created"])
