import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.utils import stock_levels as sl


class TestUxB05Dedup(FrappeTestCase):
    """UX-B05: nơi tạo cảnh báo insert một bản cho mỗi người nhận → chỉ còn một thẻ, người nhận gộp."""

    def tearDown(self):
        frappe.db.rollback()

    def _mk(self, user, severity="Warning", title="UXB05 thử", message=None):
        return frappe.get_doc({"doctype": "SC Alert", "alert_type": "uxb05_test", "severity": severity,
                               "reference_doctype": "SC Item", "reference_name": frappe.db.get_value("SC Item", {}, "name"),
                               "title": title, "assigned_to": user, "message": message,
                               "alert_date": frappe.utils.now()}).insert(ignore_permissions=True)

    def test_one_alert_per_object(self):
        users = frappe.get_all("User", filters={"name": ["not in", ["Administrator", "Guest"]], "enabled": 1}, pluck="name", limit=3)
        docs = [self._mk(u, "Critical" if i == 2 else "Warning", message=f"m{i}") for i, u in enumerate(users)]
        self.assertEqual(len({d.name for d in docs}), 1)
        self.assertEqual(frappe.db.count("SC Alert", {"alert_type": "uxb05_test", "resolved": 0}), 1)
        a = frappe.get_doc("SC Alert", docs[0].name)
        self.assertEqual([u.strip() for u in a.sc_recipients.split(",")], users)
        self.assertEqual(a.severity, "Critical")
        self.assertIn("m2", a.message)

    def test_different_title_or_resolved_is_new(self):
        u = frappe.get_all("User", filters={"name": ["not in", ["Administrator", "Guest"]]}, pluck="name", limit=1)[0]
        a = self._mk(u)
        b = self._mk(u, title="UXB05 sự việc khác")
        self.assertNotEqual(a.name, b.name)
        frappe.db.set_value("SC Alert", a.name, "resolved", 1)
        self.assertNotEqual(self._mk(u).name, a.name)


class TestUxB06LowStock(FrappeTestCase):
    """UX-B06: Tổng quan, quét cảnh báo và tự đóng dùng cùng tồn khả dụng; nhập kho đủ → cảnh báo tự đóng."""

    def tearDown(self):
        frappe.db.rollback()

    def _item_with_stock(self):
        r = frappe.db.sql("""SELECT sle.item, SUM(sle.qty_change) q FROM `tabSC Stock Ledger Entry` sle
            JOIN `tabSC Warehouse` w ON w.name = sle.warehouse AND w.sc_is_usable = 1
            JOIN `tabSC Item` i ON i.name = sle.item AND i.disabled = 0 AND i.is_stock_item = 1
            WHERE sle.is_cancelled = 0 AND NOT EXISTS (SELECT 1 FROM `tabSC Item Reorder` r WHERE r.parent = i.name
                  AND COALESCE(r.safety_stock, 0) > 0)
            GROUP BY sle.item HAVING q > 10 LIMIT 1""", as_dict=True)
        if not r:
            self.skipTest("Không có vật tư có tồn")
        return r[0].item, r[0].q

    def test_dashboard_matches_rows(self):
        item, q = self._item_with_stock()
        frappe.db.set_value("SC Item", item, "safety_stock", q + 5)
        rows = sl.below_safety_rows()
        self.assertIn(item, {r.item for r in rows})
        self.assertEqual(sl.count_below_safety(), len({r.item for r in rows}))
        frappe.db.set_value("SC Item", item, "safety_stock", q - 5)
        self.assertNotIn(item, {r.item for r in sl.below_safety_rows()})

    def test_alert_auto_resolves(self):
        from supplycore.m11_dashboard.tasks import _is_condition_lifted
        item, q = self._item_with_stock()
        frappe.db.set_value("SC Item", item, "safety_stock", q + 5)
        a = frappe.get_doc({"doctype": "SC Alert", "alert_type": "low_stock", "severity": "Warning", "title": "uxb06",
                            "reference_doctype": "SC Item", "reference_name": item}).insert(ignore_permissions=True)
        self.assertFalse(_is_condition_lifted(frappe._dict(alert_type="low_stock", reference_doctype="SC Item", reference_name=item)))
        sl.resolve_low_stock(item)
        self.assertIn("tồn khả dụng", frappe.db.get_value("SC Alert", a.name, "message"))
        self.assertEqual(frappe.db.get_value("SC Alert", a.name, "resolved"), 0)
        frappe.db.set_value("SC Item", item, "safety_stock", q - 5)
        sl.resolve_low_stock(item)
        self.assertEqual(frappe.db.get_value("SC Alert", a.name, "resolved"), 1)
