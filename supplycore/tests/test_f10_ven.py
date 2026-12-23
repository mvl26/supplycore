"""F10 — Phân loại VEN. bench --site <site> run-tests --module supplycore.tests.test_f10_ven"""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.utils import ven


class TestF10VEN(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        # bỏ qua vật tư thử của tester (TEST-UX-…, có thể thiếu nhóm hàng)
        self.item = frappe.db.get_value("SC Item", {"disabled": 0, "is_stock_item": 1, "item_group": ["is", "set"],
                                                    "name": ["not like", "TEST-UX%"]}, ["name", "item_group"], as_dict=True)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _review(self, cls, item=None, days=None):
        r = frappe.get_doc({"doctype": "SC VEN Review", "title": "Rà soát thử", "filter_only_unclassified": 0,
                            "lines": [{"item": item or self.item.name, "proposed_class": cls, "safety_stock_days": days}]}).insert()
        r.submit()
        return r

    def test_ac01_review_updates_item(self):
        self._review("N")
        r = self._review("V")
        it = frappe.db.get_value("SC Item", self.item.name, ["sc_ven_class", "sc_safety_stock_days", "sc_ven_review"], as_dict=True)
        self.assertEqual((it.sc_ven_class, it.sc_safety_stock_days, it.sc_ven_review), ("V", 30, r.name))
        self.assertEqual(r.lines[0].current_class, "N")
        self.assertEqual(r.status, "Đã áp dụng")

    def test_br01_no_direct_edit(self):
        doc = frappe.get_doc("SC Item", self.item.name)
        doc.sc_ven_class = "V" if doc.sc_ven_class != "V" else "N"
        with self.assertRaises(frappe.ValidationError):
            doc.save()

    def test_ac02_v_below_safety_alert(self):
        self._review("V")
        with patch.object(ven, "avg_daily_use", return_value=10), patch.object(ven, "total_stock", return_value=250):
            ven.daily_check()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "low_stock", "reference_name": self.item.name, "severity": "Critical"}))

    def test_ac02_enough_stock_no_alert(self):
        self._review("V")
        frappe.db.delete("SC Alert", {"alert_type": "low_stock", "reference_name": self.item.name})
        with patch.object(ven, "avg_daily_use", return_value=10), patch.object(ven, "total_stock", return_value=400):
            ven.daily_check()
        self.assertFalse(frappe.db.exists("SC Alert", {"alert_type": "low_stock", "reference_name": self.item.name}))

    def test_e2_no_contract(self):
        self._review("V")
        # UX-R7-TEST: vật tư có thể là mã cỡ (F39, FC Item Size) → hết hạn mọi hợp đồng khớp theo match_sql như daily_check
        from supplycore.utils.contract_rows import match_sql
        frappe.db.sql(f"""UPDATE `tabFramework Contract` SET status = 'Expired' WHERE name IN (
            SELECT parent FROM (SELECT fi.parent FROM `tabFC Item` fi WHERE {match_sql("fi")}) t)""", {"item": self.item.name})
        with patch.object(ven, "avg_daily_use", return_value=0):
            ven.daily_check()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "ven_no_contract", "reference_name": self.item.name}))

    def test_br02_day_based_reorder(self):
        self._review("E", days=15)
        frappe.db.set_value("SC Item", self.item.name, {"reorder_level": 0, "is_purchase_item": 1})
        frappe.db.sql("UPDATE `tabSC Item Reorder` SET reorder_level = 0 WHERE parent = %s", self.item.name)
        wh = frappe.db.get_value("SC Stock Ledger Entry", {"item": self.item.name, "is_cancelled": 0}, "warehouse")
        if not wh:
            self.skipTest("vật tư chưa có giao dịch kho")
        with patch.object(ven, "avg_daily_use", return_value=4), \
                patch("supplycore.m2_planning.tasks._get_current_qty", return_value=50):
            rows = [r for r in ven.day_based_candidates() if r["item"] == self.item.name]
        self.assertTrue(rows)
        self.assertEqual(rows[0]["reorder_level"], 60)

    def test_load_items_suggests_v(self):
        grp = self.item.item_group
        frappe.db.set_single_value("SupplyCore Settings", "ven_v_keywords", (grp or "").lower())
        r = frappe.get_doc({"doctype": "SC VEN Review", "title": "Gợi ý", "filter_item_group": grp, "filter_only_unclassified": 0}).insert()
        r.load_items()
        r.reload()
        line = next(x for x in r.lines if x.item == self.item.name)
        self.assertEqual(line.suggested_class, "V")
