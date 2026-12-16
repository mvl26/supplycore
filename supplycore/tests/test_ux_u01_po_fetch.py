import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.api.fetch_upstream import fetch


class TestUxU01PoFetch(FrappeTestCase):
    """UX-U01/U-09/V-01: lấy dòng từ HĐ khung gắn nguồn + dòng hợp đồng, không điền sẵn toàn bộ SL còn lại."""

    def test_fc_rows_carry_source_and_remaining(self):
        fc = frappe.db.get_value("Framework Contract", {"docstatus": 1, "status": "Active"}, "name")
        if not fc:
            self.skipTest("Không có HĐ khung hiệu lực")
        data = fetch("Framework Contract", fc, "SC Purchase Order")
        self.assertTrue(data["items"])
        for r in data["items"]:
            self.assertEqual(r["sc_source_type"], "Hợp đồng")
            self.assertEqual(r["sc_framework_contract"], fc)
            self.assertTrue(r.get("sc_fc_item"))
            self.assertNotIn("qty", r)
            self.assertEqual(frappe.db.get_value("FC Item", r["sc_fc_item"], "parent"), fc)
