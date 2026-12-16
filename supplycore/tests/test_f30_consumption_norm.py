"""F30 — Định mức tiêu hao theo dịch vụ. bench --site <site> run-tests --module supplycore.tests.test_f30_consumption_norm"""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.utils import consumption_norm as cn


class TestF30ConsumptionNorm(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.dept = frappe.db.get_value("SC Department", {"disabled": 0})
        self.item = frappe.db.get_value("SC Item", {"disabled": 0, "name": ["not like", "TEST-UX%"], "item_group": ["is", "set"]}, ["name", "item_group", "uom"], as_dict=True)
        self.svc = frappe.get_doc({"doctype": "SC Medical Service", "service_code": "_T-PT-001", "service_name": "_T Đặt catheter",
                                   "department": self.dept}).insert().name

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _norm(self, eff, qty=2, submit=True, group=False):
        line = {"item_group": self.item.item_group} if group else {"item": self.item.name}
        d = frappe.get_doc({"doctype": "SC Consumption Norm", "service": self.svc, "effective_from": eff,
                            "items": [dict(line, qty_per_service=qty)]}).insert()
        if submit:
            d.submit()
        return d

    def test_br01_versions(self):
        v1 = self._norm("2026-01-01")
        v2 = self._norm("2026-06-01", qty=3)
        self.assertEqual((v1.version, v2.version), (1, 2))
        self.assertEqual(str(frappe.db.get_value("SC Consumption Norm", v1.name, "effective_to")), "2026-05-31")
        self.assertEqual(cn.norm_at(self.svc, "2026-03-01"), v1.name)
        self.assertEqual(cn.norm_at(self.svc, "2026-07-01"), v2.name)
        self.assertEqual(frappe.db.get_value("SC Consumption Norm", v1.name, "status"), "Hết hiệu lực")
        with self.assertRaises(frappe.ValidationError):
            self._norm("2026-05-01")
        with self.assertRaises(frappe.ValidationError):  # còn phiên bản sau
            frappe.get_doc("SC Consumption Norm", v1.name).cancel()

    def test_line_needs_item_or_group(self):
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({"doctype": "SC Consumption Norm", "service": self.svc, "effective_from": "2026-01-01",
                            "items": [{"item": self.item.name, "item_group": self.item.item_group, "qty_per_service": 1}]}).insert()

    def _actuals(self, cases, per_case, item=None):
        return [frappe._dict(encounter_id=f"E{i}", service=self.svc, department=self.dept, item=item or self.item.name,
                             item_group=self.item.item_group, qty=per_case) for i in range(cases)]

    def test_ac01_r10_and_alert(self):
        self._norm("2026-01-01")
        rows = self._actuals(100, 2.3)
        with patch.object(cn, "_actuals", return_value=rows):
            r = [x for x in cn.r10("2026-11")["rows"] if x.service == self.svc][0]
            self.assertEqual((r.cases, r.actual, r.expected, r.diff_pct, r.exceeded), (100, 230, 200, 15.0, 1))
            self.assertEqual(cn.monthly_norm_check("2026-12-01"), 1)
            self.assertEqual(cn.monthly_norm_check("2026-12-01"), 0)  # gộp theo tháng
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "norm_exceeded", "reference_name": self.dept}))

    def test_br02_group_line(self):
        self._norm("2026-01-01", group=True)
        with patch.object(cn, "_actuals", return_value=self._actuals(10, 2)):
            r = [x for x in cn.r10("2026-11")["rows"] if x.service == self.svc][0]
        self.assertEqual((r.actual, r.expected, r.exceeded), (20, 20, 0))

    def test_ac02_forecast_norm_qty(self):
        self._norm(add_days(today(), -10))
        cons = frappe.get_doc({"doctype": "SC Forecast Consolidation", "title": "_T Dự trù 2032", "period_type": "Năm",
                               "fiscal_year": 2032, "period": "Cả năm", "deadline": add_days(today(), 10)}).insert()
        d = frappe.get_doc({"doctype": "SC Department Forecast", "department": self.dept, "period_type": "Năm", "fiscal_year": 2032,
                            "consolidation": cons.name, "items": [],
                            "service_cases": [{"service": self.svc, "expected_cases": 100}]}).insert()
        row = next(r for r in d.items if r.item == self.item.name)
        self.assertEqual(flt(row.norm_qty), 200)

    def test_suggest_median(self):
        n = self._norm("2026-01-01", submit=False)
        rows = self._actuals(3, 1) + self._actuals(2, 5)  # E0,E1 có 1+5, E2 có 1 → [6, 6, 1] trung vị 6
        with patch.object(cn, "_actuals", return_value=rows):
            n.suggest_from_actual()
        n.reload()
        self.assertEqual(flt(n.items[0].suggested_qty), 6)
