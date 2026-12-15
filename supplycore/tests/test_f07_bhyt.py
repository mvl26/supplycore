"""F07 — Mã dùng chung, danh mục BHYT. bench --site <site> run-tests --module supplycore.tests.test_f07_bhyt"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, now_datetime, today

from supplycore.utils import bhyt_catalog as bc

RULE = r"N\d{2}\.\d{2}\.\d{3}\.\d{4}\.\d{3}\.\d{4}"


class TestF07Bhyt(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.get_doc({"doctype": "SC Code Format Rule", "rule_name": "_T mã dùng chung", "code_field": "common_code",
                        "regex": RULE, "enabled": 1}).insert()
        frappe.cache.delete_value("supplycore:code_rules")
        self.fc = frappe.get_all("Framework Contract", filters={"docstatus": 1, "status": "Active",
                                                                "valid_from": ["<=", today()], "valid_to": [">=", today()]},
                                 fields=["name", "contract_number"], limit=1)

    def tearDown(self):
        frappe.db.rollback()
        frappe.cache.delete_value("supplycore:code_rules")

    def _item(self, code="N03.01.010.0001.000.0001", **kw):
        name = "_T-F07-" + frappe.generate_hash(length=5)
        src = frappe.get_all("SC Item", fields=["uom", "item_group"], limit=1)[0]
        d = {"doctype": "SC Item", "item_code": name, "item_name": name, "uom": src.uom, "item_group": src.item_group,
             "item_type": "Vật tư khác", "has_bhyt": 1, "bhyt_code": "BH-" + name, "common_code": code,
             "bhyt_name": "Tên BHYT " + name, "bhyt_list_type": bc.LIST_TYPES["04"]}
        d.update(kw)
        return frappe.get_doc(d).insert()

    def test_ac01_wrong_format_rejected(self):
        with self.assertRaises(frappe.ValidationError) as cm:
            self._item(code="ABC-123")
        self.assertIn("_T mã dùng chung", str(cm.exception))
        self.assertTrue(self._item().name)

    def test_required_when_bhyt(self):
        with self.assertRaises(frappe.ValidationError):
            self._item(common_code=None)

    def test_no_active_rule_means_no_check(self):
        frappe.db.set_value("SC Code Format Rule", "_T mã dùng chung", "enabled", 0)
        frappe.cache.delete_value("supplycore:code_rules")
        self.assertTrue(self._item(code="BAT-KY").name)

    def test_br03_errors_block_export(self):
        it = self._item()  # chưa có hợp đồng
        rows, errors = bc.catalog_rows("04")
        self.assertIn(it.name, [e["item"] for e in errors])
        with self.assertRaises(frappe.ValidationError):
            bc.export_xlsx("04")

    def _attach_contracts(self, it, n=1):
        if not self.fc:
            self.skipTest("Không có hợp đồng khung hiệu lực")
        fcs = frappe.get_all("Framework Contract", filters={"docstatus": 1, "status": "Active", "valid_from": ["<=", today()],
                                                            "valid_to": [">=", today()]}, pluck="name", limit=n)
        if len(fcs) < n:
            self.skipTest("Không đủ hợp đồng hiệu lực")
        for i, fc in enumerate(fcs):
            frappe.get_doc({"doctype": "FC Item", "parent": fc, "parenttype": "Framework Contract", "parentfield": "items",
                            "item_code": it.name, "item_name": it.item_name, "uom": it.uom, "contract_qty": 100,
                            "unit_price": 1000 * (i + 1), "idx": 999}).db_insert()

    def test_ac02_export_xlsx(self):
        frappe.db.sql("UPDATE `tabSC Item` SET has_bhyt=0 WHERE name NOT LIKE '\\_T-F07-%%'")
        items = [self._item(code=f"N03.01.010.0001.000.{i:04d}") for i in range(1, 4)]
        for it in items:
            self._attach_contracts(it)
        r = bc.check("04")
        self.assertEqual(r["errors"], [])
        self.assertEqual(r["items"], 3)
        bc.export_xlsx("04")
        from io import BytesIO
        from openpyxl import load_workbook

        ws = load_workbook(BytesIO(frappe.local.response.filecontent)).active
        self.assertEqual([c.value for c in ws[1]], [c[0] for c in bc.COLUMNS])
        self.assertEqual(ws.max_row, 4)

    def test_e1_multiple_contracts_multiple_rows(self):
        it = self._item()
        self._attach_contracts(it, n=2)
        rows = [r for r in bc.catalog_rows("04")[0] if r["item"] == it.name]
        self.assertEqual(len(rows), 2)
        self.assertEqual(len({r["contract_number"] for r in rows}), 2)

    def test_ac03_item_catalog_modified_since(self):
        from supplycore.api.his import item_catalog

        old = self._item()
        frappe.db.set_value("SC Item", old.name, "modified", add_to_date(now_datetime(), days=-10), update_modified=False)
        new = self._item(code="N03.01.010.0001.000.0002")
        since = add_to_date(now_datetime(), days=-1)
        names = [r["item"] for r in item_catalog(modified_since=str(since))["items"]]
        self.assertIn(new.name, names)
        self.assertNotIn(old.name, names)

    def test_br02_duplicate_common_code_warns(self):
        self._item()
        frappe.message_log = []
        self._item()
        self.assertTrue(any("đang gắn với" in str(m) for m in frappe.message_log))

    def test_e2_code_expiring_alert(self):
        it = self._item()
        cfg = frappe.get_doc({"doctype": "SC BHYT Code Config", "bhyt_code": "BH-X", "bhyt_name": "x", "bhyt_group": "N03",
                              "payment_rate": 100, "item": it.name, "is_active": 1, "effective_from": add_days(today(), -100),
                              "effective_to": add_days(today(), 20)}).insert(ignore_mandatory=True)
        bc.daily_check()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "bhyt_code_expiring", "reference_name": cfg.name}))
