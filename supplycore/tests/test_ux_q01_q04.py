"""UX-Q01..Q04: thêm gói từ kế hoạch, chặn trình kế hoạch thiếu căn cứ giá, xóa kế hoạch nháp kèm gói, bỏ đo hôm qua."""
from datetime import datetime, timedelta

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import now_datetime

from supplycore.utils import approval


class TestUxQ01Q04(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        from supplycore.utils.tender import law_on
        if not law_on():
            self.skipTest("bệnh viện không áp dụng Luật Đấu thầu")
        self.plan = frappe.get_doc({"doctype": "SC Tender Plan", "plan_name": "UX Q test", "fiscal_year": "2027",
                                    "total_value": 100_000_000}).insert()
        self.item = frappe.db.get_value("SC Item", {"disabled": 0, "name": ["not like", "TEST-UX%"], "item_group": ["is", "set"]}, "name")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_q01_add_package_without_lots(self):
        name = self.plan.add_package("Gói thử")
        self.assertTrue(frappe.db.exists("SC Tender Package", name))
        self.plan.reload()
        self.assertEqual([r.package for r in self.plan.packages], [name])

    def test_q02_submit_blocked_without_price_basis(self):
        name = self.plan.add_package("Gói thử")
        pkg = frappe.get_doc("SC Tender Package", name)
        pkg.append("lots", {"lot_no": "1", "lot_name": "Phần 1", "item": self.item, "qty": 100, "est_rate": 5000})
        pkg.save()
        self.plan.reload()
        with self.assertRaises(frappe.ValidationError):
            approval.start(self.plan)

    def test_q03_delete_plan_with_draft_package(self):
        name = self.plan.add_package("Gói thử")
        frappe.delete_doc("SC Tender Package", name)  # xóa riêng gói
        self.assertFalse(frappe.db.exists("SC Tender Package", name))
        name2 = self.plan.add_package("Gói thử 2")
        frappe.delete_doc("SC Tender Plan", self.plan.name)  # xóa kế hoạch kéo theo gói nháp
        self.assertFalse(frappe.db.exists("SC Tender Plan", self.plan.name))
        self.assertFalse(frappe.db.exists("SC Tender Package", name2))


class TestUxQ04MissedYesterday(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_missed_yesterday_caught_after_restart(self):
        from supplycore.utils import env_monitor as em
        p = frappe.get_all("SC Monitoring Point", filters={"is_active": 1, "reading_times": ["is", "set"]}, pluck="name", limit=1)
        if not p:
            self.skipTest("không có điểm đo")
        frappe.db.set_value("SC Monitoring Point", p[0], "creation", now_datetime() - timedelta(days=5))
        frappe.db.delete("SC Environment Reading", {"point": p[0]})
        frappe.db.delete("SC Alert", {"alert_type": "env_missed_reading", "reference_name": p[0]})
        at = datetime.combine(now_datetime().date(), datetime.min.time()).replace(hour=0, minute=30)
        em.hourly_check(at)
        titles = frappe.get_all("SC Alert", filters={"alert_type": "env_missed_reading", "reference_name": p[0]}, pluck="title")
        y = (at - timedelta(days=1)).strftime("%d/%m/%Y")
        self.assertTrue(any(y in t for t in titles), titles)
