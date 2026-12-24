"""F25 — Theo dõi nhiệt độ, độ ẩm. bench --site <site> run-tests --module supplycore.tests.test_f25_env_monitor"""

from datetime import datetime, timedelta

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_to_date, now_datetime

from supplycore.utils import env_monitor as em


class TestF25Env(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.wh = frappe.db.get_value("SC Warehouse", {"disabled": 0, "is_group": 0, "sc_warehouse_role": "Bình thường"})
        self.p = frappe.get_doc({"doctype": "SC Monitoring Point", "point_name": "_T F25 Tủ lạnh", "warehouse": self.wh,
                                 "point_type": "Tủ lạnh 2–8 °C", "reading_times": "08:00, 15:00", "sensor_id": "_T-SENSOR-1",
                                 "responsible_user": "Administrator"}).insert()

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _read(self, t, h=None, action=None, at=None, source="Tay"):
        return frappe.get_doc({"doctype": "SC Environment Reading", "point": self.p.name, "temperature": t, "humidity": h,
                               "action_taken": action, "source": source, "reading_time": at or now_datetime()}).insert()

    def test_defaults(self):
        self.assertEqual((self.p.temp_min, self.p.temp_max, self.p.readings_per_day), (2, 8, 2))

    def test_ac01_out_of_range(self):
        with self.assertRaises(frappe.ValidationError):
            self._read(9.5)
        r = self._read(9.5, action="Kiểm tra cửa tủ, chuyển hàng sang tủ dự phòng")
        self.assertTrue(r.out_of_range)
        self.assertEqual(r.deviation, 1.5)
        self.assertTrue(r.incident)
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "env_out_of_range", "reference_name": r.incident}))

    def test_e2_merge_incident_and_close(self):
        a = self._read(9.0, action="x", at=add_to_date(now_datetime(), minutes=-30))
        b = self._read(10.0, action="y", at=add_to_date(now_datetime(), minutes=-20))
        self.assertEqual(a.incident, b.incident)
        inc = frappe.get_doc("SC Environment Incident", a.incident)
        self.assertEqual((inc.reading_count, inc.max_temperature, inc.max_deviation), (2, 10.0, 2.0))
        self.assertEqual(frappe.db.count("SC Alert", {"alert_type": "env_out_of_range", "reference_name": a.incident}) > 0, True)
        self._read(5.0)
        self.assertTrue(frappe.db.get_value("SC Environment Incident", a.incident, "end_time"))

    def test_br02_future(self):
        with self.assertRaises(frappe.ValidationError):
            self._read(5, at=add_to_date(now_datetime(), hours=2))

    def test_br01_no_edit_after_24h(self):
        r = self._read(5)
        frappe.db.set_value("SC Environment Reading", r.name, "creation", add_to_date(now_datetime(), hours=-30))
        r.reload()
        r.temperature = 6
        with self.assertRaises(frappe.ValidationError):
            r.save()
        r.reload()
        r.remarks = "Ghi chú bổ sung"
        r.save()

    def test_ac02_missed_reading(self):
        today = now_datetime().date()
        at = datetime.combine(today, datetime.min.time()).replace(hour=10)
        frappe.db.delete("SC Environment Reading", {"point": self.p.name})
        em.hourly_check(at)
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "env_missed_reading", "reference_name": self.p.name}))
        n = frappe.db.count("SC Alert", {"alert_type": "env_missed_reading", "reference_name": self.p.name})
        em.hourly_check(at)  # không trùng
        self.assertEqual(frappe.db.count("SC Alert", {"alert_type": "env_missed_reading", "reference_name": self.p.name}), n)

    def test_ac03_monthly_log(self):
        base = add_to_date(now_datetime(), hours=-1)
        self._read(5, 60, at=base)
        self._read(9, 60, action="z", at=add_to_date(base, minutes=-5))
        month = base.strftime("%Y-%m")
        data = em.monthly_log(self.p.name, month)
        self.assertEqual(data.total, 2)
        self.assertEqual(len(data.out), 1)
        html = em.monthly_log_html(self.p.name, month)
        self.assertIn("PF-23", html)
        self.assertIn("oor", html)

    def test_e2_sensor_push(self):
        from supplycore.api import env
        from frappe.utils.password import set_encrypted_password
        set_encrypted_password("SupplyCore Settings", "SupplyCore Settings", "s3cret-token", "env_sensor_token")
        with self.assertRaises(frappe.AuthenticationError):
            env.push("_T-SENSOR-1", 5, token="bad")
        res = env.push("_T-SENSOR-1", 12, 50, token="s3cret-token")
        self.assertTrue(res["out_of_range"] and res["incident"])  # cảm biến: không bắt buộc hành động

    def test_e3_quarantine_decision(self):
        r = self._read(12, action="x")
        inc = frappe.get_doc("SC Environment Incident", r.incident)
        inc.decision, inc.assessment = "Biệt trữ", "Vượt 2–8 °C trong 3 giờ"
        inc.submit()
        self.assertEqual(inc.status, "Đã xử lý")
        for row in inc.affected_items:
            if row.batch and row.status_change:
                self.assertEqual(frappe.db.get_value("SC Batch Status Change", row.status_change, "to_status"), "Biệt trữ")
