"""F18 — Dự trù khoa và tổng hợp. bench --site <site> run-tests --module supplycore.tests.test_f18_dept_forecast"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.m2_planning.reorder import purchase_warehouses
from supplycore.utils import dept_forecast as df
from supplycore.utils.stock_reports import usage_rows


class TestF18DeptForecast(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.year = 2031
        self.cons = frappe.get_doc({"doctype": "SC Forecast Consolidation", "title": "_T Dự trù 2031", "period_type": "Năm",
                                    "fiscal_year": self.year, "period": "Cả năm", "deadline": add_days(today(), 10),
                                    # HDND-XS-06/07: đợt dự trù phải có kho mua hàng (trừ tồn theo kho này)
                                    "warehouse": (purchase_warehouses() or [None])[0]}).insert()

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_ac01_open_round(self):
        created = self.cons.open_round()
        depts = frappe.get_all("SC Department", filters={"disabled": 0}, pluck="name")
        self.assertEqual(len(created), len(depts))
        f, t = df.ref_window("Năm")
        ref = {(r.department, r.item): flt(r.consumed_qty) for r in usage_rows(f, t, scoped=False)}
        checked = 0
        for n in created:
            d = frappe.get_doc("SC Department Forecast", n)
            self.assertEqual(d.status, "Nháp")
            for r in d.items:
                self.assertEqual(flt(r.used_last_period), ref.get((d.department, r.item), 0))
                checked += 1
        self.assertTrue(checked > 0 or not ref)

    def _forecast(self, used=100, req=140, just=None, period_type="Năm"):
        item = frappe.db.get_value("SC Item", {"disabled": 0, "name": ["not like", "TEST-UX%"], "item_group": ["is", "set"]})
        d = frappe.get_doc({"doctype": "SC Department Forecast", "department": frappe.db.get_value("SC Department", {"disabled": 0}),
                            "period_type": period_type, "fiscal_year": self.year, "consolidation": self.cons.name,
                            "items": [{"item": item, "used_last_period": used, "requested_qty": req, "justification": just}]}).insert()
        return d

    def test_ac02_variance_needs_justification(self):
        d = self._forecast(req=140)
        with self.assertRaises(frappe.ValidationError):
            d.head_approve()
        d.reload()
        d.items[0].justification = "Tăng giường bệnh"
        d.save()
        d.head_approve()
        self.assertEqual(d.status, df.SENT)

    def test_br01_one_year_forecast(self):
        self._forecast(req=100)
        with self.assertRaises(frappe.ValidationError):
            self._forecast(req=100)

    def test_ac03_procurement_plan(self):
        d = self._forecast(req=110)
        d.head_approve()
        d.items[0].approved_qty = 90
        d.items[0].adjust_reason = "Tồn còn nhiều"
        d.save()
        d.mark_adjusted()
        cons = frappe.get_doc("SC Forecast Consolidation", self.cons.name)
        cons.consolidate()
        line = cons.lines[0]
        self.assertEqual(line.approved_total, 90)
        self.assertEqual(line.proposed_qty, max(0, 90 - line.main_stock + line.safety_stock))
        cons.submit()  # Administrator
        self.assertEqual(frappe.db.get_value("SC Department Forecast", d.name, "status"), df.APPROVED)
        pp = frappe.get_doc("Procurement Plan", cons.make_procurement_plan())
        self.assertEqual(pp.forecast_consolidation, cons.name)
        if line.proposed_qty:
            self.assertEqual(pp.items[0].planned_qty, line.proposed_qty)
        self.assertEqual(frappe.db.get_value("SC Forecast Consolidation", cons.name, "status"), "Đã tạo kế hoạch")

    def test_reduce_needs_reason(self):
        d = self._forecast(req=100)
        d.head_approve()
        d.items[0].approved_qty = 50
        d.save()
        with self.assertRaises(frappe.ValidationError):
            d.mark_adjusted()

    def test_e1_autofill_and_reminder(self):
        d = self._forecast(used=80, req=0)
        frappe.db.set_value("SC Department Forecast", d.name, "deadline", add_days(today(), -1))
        df.daily_check()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "forecast_overdue", "reference_name": d.name}))
        d.reload()
        d.autofill()
        self.assertEqual(d.items[0].requested_qty, 80)

    def test_e3_supplement(self):
        d = self._forecast(req=10, period_type="Bổ sung", used=10)
        d.head_approve()
        d.approve_supplement()
        self.assertEqual((d.status, d.docstatus, d.items[0].approved_qty), (df.APPROVED, 1, 10))
