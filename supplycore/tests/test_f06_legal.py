"""F06 — Hồ sơ pháp lý vật tư. bench --site <site> run-tests --module supplycore.tests.test_f06_legal"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.utils import legal


class TestF06Legal(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        self.src = frappe.get_last_doc("SC Purchase Order", filters={"docstatus": 1})

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _item(self, **kw):
        code = "_T-F06-" + frappe.generate_hash(length=5)
        d = {"doctype": "SC Item", "item_code": code, "item_name": code, "uom": self.src.items[0].uom,
             "item_group": frappe.db.get_value("SC Item", self.src.items[0].item, "item_group")}
        d.update(kw)
        return frappe.get_doc(d).insert()

    def _po(self, item):
        return frappe.get_doc({"doctype": "SC Purchase Order", "supplier": self.src.supplier, "transaction_date": today(),
                               "schedule_date": add_days(today(), 7),
                               "items": [{"item": item, "qty": 1, "uom": self.src.items[0].uom, "rate": 1000}]})

    def test_ac03_ivd_requires_registration(self):
        with self.assertRaises(frappe.ValidationError) as cm:
            self._item(item_type="Hóa chất IVD")
        self.assertIn("Số lưu hành", str(cm.exception))
        it = self._item(item_type="Hóa chất IVD", registration_no="2600123ĐKLH/BYT-HTTB",
                        registration_type="Số lưu hành", risk_class="C")
        self.assertEqual(it.registration_status, "Còn hiệu lực")

    def test_item_type_defaults_from_group(self):
        g = frappe.get_doc({"doctype": "SC Item Group", "group_name": "_T F06 nhóm", "is_group": 1,
                            "default_item_type": "Hóa chất thí nghiệm"}).insert()
        sub = frappe.get_doc({"doctype": "SC Item Group", "group_name": "_T F06 con", "parent_group": g.name}).insert()
        self.assertEqual(self._item(item_group=sub.name).item_type, "Hóa chất thí nghiệm")

    def test_status_change_needs_reference(self):
        it = self._item(item_type="Vật tư khác")
        it.registration_status = "Bị thu hồi"
        with self.assertRaises(frappe.ValidationError):
            it.save()

    def test_ac01_revoked_item_blocked_on_po(self):
        it = self._item(item_type="Vật tư khác")
        it.registration_status, it.registration_status_ref = "Bị thu hồi", "QĐ 123/QĐ-BYT"
        it.save()
        with self.assertRaises(frappe.ValidationError) as cm:
            self._po(it.name).insert()
        self.assertIn("QĐ 123/QĐ-BYT", str(cm.exception))

    def test_br03_emergency_expired_treated_as_revoked(self):
        it = self._item(item_type="Vật tư khác", registration_type="Cấp khẩn cấp",
                        registration_expiry=add_days(today(), -1))
        ok, why = legal.effective_status(it.name)
        self.assertFalse(ok)
        with self.assertRaises(frappe.ValidationError):
            self._po(it.name).insert()

    def test_br02_import_license_expired_blocks_po(self):
        it = self._item(item_type="Vật tư khác", import_license_no="GPNK-01", import_license_expiry=add_days(today(), -2))
        with self.assertRaises(frappe.ValidationError) as cm:
            self._po(it.name).insert()
        self.assertIn("GPNK-01", str(cm.exception))

    def test_ac02_import_license_expiring_alert(self):
        it = self._item(item_type="Vật tư khác", import_license_no="GPNK-89", import_license_expiry=add_days(today(), 89))
        legal.daily_check()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "import_license_expiring", "reference_name": it.name}))
        n = frappe.db.count("SC Alert", {"alert_type": "import_license_expiring", "reference_name": it.name})
        legal.daily_check()  # không lặp
        self.assertEqual(n, frappe.db.count("SC Alert", {"alert_type": "import_license_expiring", "reference_name": it.name}))

    def test_e1_revoked_with_stock_alert_and_recall(self):
        row = frappe.db.sql("""SELECT item, batch FROM `tabSC Stock Ledger Entry` WHERE is_cancelled=0 AND IFNULL(batch,'')!=''
            GROUP BY item, batch HAVING SUM(qty_change) > 0 LIMIT 1""", as_dict=True)
        if not row:
            self.skipTest("Không có tồn kho theo lô")
        item = row[0].item
        frappe.db.set_value("SC Item", item, {"registration_status": "Bị thu hồi", "registration_status_ref": "CV 9/TBYT"})
        legal.daily_check()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "registration_revoked", "reference_name": item}))
        rn = legal.make_recall(item)
        rec = frappe.get_doc("SC Recall Notice", rn)
        self.assertEqual(rec.docstatus, 0)
        self.assertEqual(rec.item, item)

    def test_missing_report(self):
        frappe.db.set_value("SC Item", self.src.items[0].item, {"item_type": "VTYT tiêu hao", "registration_no": ""})
        rows = legal.missing_report()
        self.assertIn(self.src.items[0].item, [r["item"] for r in rows])
