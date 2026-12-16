"""UX vòng 12 — vật tư BHYT cũ, định dạng mã dễ đọc, kiểm tra trùng đề nghị mã, VEN.
bench --site <site> run-tests --module supplycore.tests.test_ux_v12"""

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.utils import bhyt_catalog as bc
from supplycore.utils import item_request as ir


class TestUxV12(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()
        frappe.cache.delete_value("supplycore:code_rules")

    def test_pattern_text_and_hint(self):
        self.assertEqual(bc.pattern_text(r"N\d{2}\.\d{2}\.\d{3}\.\d{4}\.\d{3}\.\d{4}"), "Nxx.xx.xxx.xxxx.xxx.xxxx")
        self.assertEqual(bc.pattern_text(r"^[A-Z]{2}\d+$"), r"^[A-Z]{2}\d+$")  # phức tạp → giữ nguyên
        frappe.db.sql("UPDATE `tabSC Code Format Rule` SET enabled = 0")
        frappe.cache.delete_value("supplycore:code_rules")
        self.assertIn("Chưa bật", bc.format_rule_hint("common_code"))

    def test_format_error_is_readable(self):
        frappe.cache.set_value("supplycore:code_rules", [{"name": "R", "code_field": "common_code",
                                                         "regex": r"N\d{2}\.\d{2}", "effective_from": None, "effective_to": None}])
        ok, msg = bc.check_format("common_code", "abc")
        self.assertFalse(ok)
        self.assertIn("Nxx.xx", msg)
        self.assertNotIn("\\d", msg)

    def test_matched_on_name_only_without_brand(self):
        it = frappe.db.get_value("SC Item", {"disabled": 0, "name": ["not like", "TEST-UX%"]}, ["name", "item_name"], as_dict=True)
        rows = ir.find_similar(it.item_name)
        self.assertEqual(rows[0]["item"], it.name)
        self.assertEqual(rows[0]["matched_on"], "Tên")
