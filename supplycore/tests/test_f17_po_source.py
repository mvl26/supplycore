"""F17 — PO theo hợp đồng / báo giá. bench --site <site> run-tests --module supplycore.tests.test_f17_po_source"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from supplycore.utils import po_source as ps


class TestF17POSource(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.set_single_value("SupplyCore Settings", "require_supplier_docs", 0)
        r = frappe.db.sql("""SELECT fi.name, fi.parent, fi.item_code, fi.uom, fc.supplier FROM `tabFC Item` fi
            JOIN `tabFramework Contract` fc ON fc.name = fi.parent WHERE fc.docstatus = 1 AND fc.status = 'Active'
            AND fc.valid_from <= CURDATE() AND fc.valid_to >= CURDATE()
            AND IFNULL(fc.contract_number, '') NOT LIKE 'TEST-UX%%'  -- bỏ dữ liệu thử của tester
            AND NOT EXISTS (SELECT 1 FROM `tabFC Item` o JOIN `tabFramework Contract` ofc ON ofc.name = o.parent
                            WHERE o.item_code = fi.item_code AND o.parent != fi.parent AND ofc.docstatus = 1 AND ofc.status = 'Active')
            ORDER BY fc.name LIMIT 1""", as_dict=True)
        if not r:
            self.skipTest("Không có hợp đồng hiệu lực")
        self.fi = r[0]
        done, opt = ps.ordered_elsewhere(self.fi.name)
        self.base = done - opt
        frappe.db.set_value("FC Item", self.fi.name, {"contract_qty": self.base + 100, "option_pct": 0})
        ps.recalc_fc(self.fi.parent)
        self.wh = frappe.get_all("SC Warehouse", filters={"is_group": 0}, pluck="name", limit=1)[0]

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def _po(self, qty, use_option=0, submit=False, **row):
        d = {"item": self.fi.item_code, "qty": qty, "uom": self.fi.uom, "rate": 1, "warehouse": self.wh,
             "sc_use_option": use_option}
        d.update(row)
        po = frappe.get_doc({"doctype": "SC Purchase Order", "supplier": self.fi.supplier, "transaction_date": today(),
                             "schedule_date": add_days(today(), 5), "to_warehouse": self.wh, "items": [d]}).insert()
        if submit:
            po.submit()
        return po

    def test_suggest_and_lock_rate(self):
        po = self._po(5, rate=999999)
        r = po.items[0]
        self.assertEqual(r.sc_fc_item, self.fi.name)
        self.assertEqual(flt(r.rate), flt(frappe.db.get_value("FC Item", self.fi.name, "unit_price")))  # BR02 / AC03

    def test_ac01_block_over_remaining(self):
        self._po(90, submit=True)
        with self.assertRaises(frappe.ValidationError) as cm:
            self._po(15)
        self.assertIn("còn 10", str(cm.exception))

    def test_ac02_option_needs_executive_and_counts(self):
        frappe.db.set_value("FC Item", self.fi.name, "option_pct", 20)
        self._po(90, submit=True)
        po = self._po(15, use_option=1)
        self.assertEqual(po.sc_requires_executive, 1)
        self.assertEqual(flt(po.items[0].sc_option_qty), 5)
        from supplycore.utils import approval

        rule, steps = approval._plan(po)
        if rule:
            self.assertIn("SupplyCore Executive", [s["role"] for s in steps])
        po.submit()
        self.assertEqual(flt(frappe.db.get_value("FC Item", self.fi.name, "option_qty_used")), 5)

    def test_option_cap(self):
        frappe.db.set_value("FC Item", self.fi.name, "option_pct", 1000 / (self.base + 100))  # tùy chọn = 10
        self._po(95, submit=True)
        with self.assertRaises(frappe.ValidationError):
            self._po(20, use_option=1)  # còn 5 + tùy chọn 10 < 20

    def test_ac04_cancel_reduces_ordered(self):
        po = self._po(30, submit=True)
        self.assertEqual(flt(frappe.db.get_value("FC Item", self.fi.name, "ordered_qty")), self.base + 30)
        po.cancel()
        self.assertEqual(flt(frappe.db.get_value("FC Item", self.fi.name, "ordered_qty")), self.base)

    def test_br01_unsourced_cannot_submit(self):
        po = self._po(1)
        frappe.db.set_value("SC Purchase Order Item", po.items[0].name, "sc_source_type", "Chưa xác định nguồn")
        po.reload()
        with self.assertRaises(frappe.ValidationError):
            ps.before_submit_po(po)

    def test_emergency_requires_reason_and_alert(self):
        with self.assertRaises(frappe.ValidationError):
            self._po(1, sc_source_type="Khẩn cấp")
        po = self._po(1, sc_source_type="Khẩn cấp", sc_emergency_reason="Cấp cứu hàng loạt", submit=True)
        self.assertEqual(po.sc_requires_executive, 1)
        frappe.db.set_value("SC Purchase Order", po.name, "transaction_date", add_days(today(), -16))
        ps.daily_check()
        self.assertTrue(frappe.db.exists("SC Alert", {"alert_type": "po_emergency_unsourced", "reference_name": po.name}))
        ps.attach_source(po.name, po.items[0].name, sc_fc_item=self.fi.name)
        self.assertFalse(frappe.db.exists("SC Alert", {"alert_type": "po_emergency_unsourced", "reference_name": po.name,
                                                       "resolved": 0}))

    def test_quotation_source_and_expiry(self):
        q = frappe.get_doc({"doctype": "SC Supplier Quotation", "supplier": self.fi.supplier, "quotation_date": add_days(today(), -10),
                            "valid_till": add_days(today(), 10), "purchase_method": "Mua lẻ", "attachment": "/private/files/bg.pdf",
                            "items": [{"item": self.fi.item_code, "uom": self.fi.uom, "qty": 10, "rate": 1234}]}).insert()
        with self.assertRaises(frappe.ValidationError):  # chưa duyệt
            self._po(2, sc_source_type="Báo giá", sc_supplier_quotation=q.name)
        q.submit()
        po = self._po(2, sc_source_type="Báo giá", sc_supplier_quotation=q.name, rate=1)
        self.assertEqual(flt(po.items[0].rate), 1234)
        frappe.db.set_value("SC Supplier Quotation", q.name, "valid_till", add_days(today(), -1))
        with self.assertRaises(frappe.ValidationError):  # BR06
            self._po(2, sc_source_type="Báo giá", sc_supplier_quotation=q.name)

    def test_comparison_needs_three(self):
        frappe.db.set_single_value("SupplyCore Settings", "quotation_compare_threshold", 1000)
        frappe.cache.delete_value("supplycore:settings")
        q = frappe.get_doc({"doctype": "SC Supplier Quotation", "supplier": self.fi.supplier, "quotation_date": today(),
                            "valid_till": add_days(today(), 10), "purchase_method": "Chào hàng cạnh tranh",
                            "attachment": "/private/files/bg.pdf",
                            "items": [{"item": self.fi.item_code, "uom": self.fi.uom, "qty": 10, "rate": 5000}]}).insert()
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({"doctype": "SC Quotation Comparison", "title": "Mua găng", "selection_reason": "Giá thấp",
                            "quotations": [{"supplier_quotation": q.name, "selected": 1}]}).insert()
