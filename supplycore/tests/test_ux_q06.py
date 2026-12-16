"""UX-Q06: dòng dự trù mới lấy số tham chiếu khi lưu và qua API khi chọn vật tư."""
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.utils import dept_forecast as df


class TestUxQ06(FrappeTestCase):
    def tearDown(self):
        frappe.db.rollback()

    def test_new_row_gets_reference_on_save(self):
        dept = frappe.db.get_value("SC Department", {"disabled": 0})
        item = frappe.db.get_value("SC Item", {"disabled": 0, "name": ["not like", "TEST-UX%"], "item_group": ["is", "set"]})
        fake = frappe._dict({item: frappe._dict(consumed_qty=6)})
        with patch.object(df, "_usage", return_value=fake), patch.object(df, "_dept_stock", return_value={item: 143}):
            d = frappe.get_doc({"doctype": "SC Department Forecast", "department": dept, "period_type": "Bổ sung",
                                "fiscal_year": 2031, "items": [{"item": item, "requested_qty": 10}]}).insert()
            self.assertEqual(d.items[0].used_last_period, 6)
            self.assertEqual(d.items[0].stock_on_hand, 143)
            self.assertAlmostEqual(d.items[0].variance_pct, 66.7)
            ref = df.row_reference(item, dept, "Bổ sung")
            self.assertEqual(ref["used_last_period"], 6)
