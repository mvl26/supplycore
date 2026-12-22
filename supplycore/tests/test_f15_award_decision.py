"""F15 — Kết quả trúng thầu và tạo hợp đồng. bench --site <site> run-tests --module supplycore.tests.test_f15_award_decision"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import today

from supplycore.utils import award as aw
from supplycore.utils import tender as t


class TestF15AwardDecision(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.set_single_value("SupplyCore Settings", "apply_procurement_law", 1)
        frappe.cache.delete_value("supplycore:settings")
        self.items = frappe.get_all("SC Item", filters={"disabled": 0, "is_discontinued": 0}, fields=["name", "uom"], limit=3)
        self.sups = frappe.get_all("SC Supplier", filters={"sc_supplier_status": "Đã duyệt", "disabled": 0, "blacklist_flag": 0}, pluck="name", limit=2)
        plan = frappe.get_doc({"doctype": "SC Tender Plan", "plan_name": "_T F15", "fiscal_year": 2027, "funding_source": "Quỹ BHYT",
                               "total_value": 1_000_000_000}).insert()
        self.pkg = frappe.get_doc({"doctype": "SC Tender Package", "tender_plan": plan.name, "package_code": "G01", "package_name": "Gói F15",
                                   "option_pct": 20, "duration_months": 12,
                                   "lots": [{"lot_no": str(k + 1), "item": i.name, "uom": i.uom, "qty": 100, "est_rate": 10000,
                                             "price_basis": "Báo giá", "price_ref": "BG"} for k, i in enumerate(self.items)]}).insert()
        plan.reload()
        plan.submit()
        frappe.db.set_value("SC Tender Plan", plan.name, "decision_no", "1/QĐ")
        self.pkg.reload()
        self.pkg.advance(t.ISSUED, "IB01")
        self.pkg.advance(t.EVALUATING)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        frappe.cache.delete_value("supplycore:settings")

    def _decision(self, rates=(9000, 9500, 9800)):
        d = frappe.get_doc("SC Award Decision", aw.make_from_package(self.pkg.name))
        d.decision_no = "15/QĐ-BV"
        d.signed_by, d.attachment = "Giám đốc", "/files/_t_qd15.pdf"  # UX-V14-02: bắt buộc khi ghi nhận
        for k, r in enumerate(d.awards):
            r.supplier = self.sups[0] if k < 2 else self.sups[1]  # 3 phần, 2 nhà thầu
            r.rate = rates[k]
        d.save()
        return d

    def test_ac01_contracts_per_supplier(self):
        d = self._decision()
        d.submit()
        self.assertEqual(frappe.db.get_value("SC Tender Package", self.pkg.name, "status"), t.AWARDED)
        fcs = d.make_contracts()
        self.assertEqual(len(fcs), 2)
        fc1 = frappe.get_doc("Framework Contract", fcs[0])
        self.assertEqual(fc1.supplier, self.sups[0])
        self.assertEqual(len(fc1.items), 2)
        self.assertEqual([r.unit_price for r in fc1.items], [9000, 9500])
        self.assertTrue(all(r.option_pct == 20 and r.award_row for r in fc1.items))
        self.assertEqual(fc1.award_decision, d.name)

    def test_ac02_over_estimate_needs_justification(self):
        d = self._decision(rates=(9000, 10500, 9000))
        with self.assertRaises(frappe.ValidationError):
            d.submit()
        d.reload()
        d.price_justification = "Giá nguyên liệu tăng, đã thẩm định"
        d.save()
        d.submit()
        self.assertEqual(d.status, "Đã ghi nhận")

    def test_ac03_cancel_blocked_with_po(self):
        d = self._decision()
        d.submit()
        fcs = d.make_contracts()
        po = frappe.get_last_doc("SC Purchase Order", filters={"docstatus": 1})
        frappe.db.set_value("SC Purchase Order", po.name, "framework_contract", fcs[0])
        d.reload()
        with self.assertRaises(frappe.ValidationError):
            d.cancel()

    def test_br01_one_supplier_per_lot(self):
        d = frappe.get_doc("SC Award Decision", aw.make_from_package(self.pkg.name))
        d.awards[0].supplier, d.awards[0].rate, d.awards[0].qty = self.sups[0], 9000, 50
        d.append("awards", {"lot_no": "1", "supplier": self.sups[1], "item": self.items[0].name, "qty": 50, "rate": 9000})
        with self.assertRaises(frappe.ValidationError):
            d.save()

    def test_br02_total_le_package(self):
        d = frappe.get_doc("SC Award Decision", aw.make_from_package(self.pkg.name))
        for r in d.awards:
            r.supplier, r.rate = self.sups[0], 40000  # 3 × 100 × 40.000 > 3.000.000
        with self.assertRaises(frappe.ValidationError):
            d.save()

    def test_e1_no_result_retender(self):
        d = self._decision()
        d.awards[2].no_result = 1
        d.save()
        d.submit()
        new = d.retender()
        self.assertEqual([l.item for l in frappe.get_doc("SC Tender Package", new).lots], [self.items[2].name])
        self.assertEqual(frappe.db.get_value("SC Tender Package", new, "status"), t.DRAFT_PKG)

    def test_new_supplier_quick_approved(self):
        d = self._decision()
        d.awards[2].supplier, d.awards[2].supplier_name_new = None, "_T Nhà thầu mới F15"
        d.save()
        d.submit()
        sup = frappe.db.get_value("SC Award Decision Item", d.awards[2].name, "supplier")
        self.assertEqual(frappe.db.get_value("SC Supplier", sup, "sc_supplier_status"), "Đã duyệt")

    def test_price_history_and_publication(self):
        d = self._decision()
        d.submit()
        rows = aw.price_history(self.items[0].name)
        self.assertTrue(any(r.decision == d.name for r in rows))
        aw.export_publication(d.name)
        self.assertTrue(frappe.response.get("filecontent"))

    def test_f06_br04_central_items(self):
        from supplycore.utils import legal
        it = self.items[0].name
        frappe.db.set_value("SC Item", it, "is_central_procurement", "Quốc gia")
        q = frappe._dict(items=[frappe._dict(item=it)])
        with self.assertRaises(frappe.ValidationError):
            legal.block_central_quotation(q)
        d = self._decision()
        d.is_central = 1
        d.save()
        d.submit()
        fc = d.make_contracts()[0]
        self.assertEqual(frappe.db.get_value("Framework Contract", fc, "award_decision_no"), "15/QĐ-BV")
        ok = frappe._dict(framework_contract=None, items=[frappe._dict(item=it, sc_framework_contract=fc)])
        legal.check_central_po(ok)
        other = frappe.db.get_value("Framework Contract", {"name": ["!=", fc], "docstatus": 1})
        bad = frappe._dict(framework_contract=None, items=[frappe._dict(item=it, sc_framework_contract=other)])
        with self.assertRaises(frappe.ValidationError):
            legal.check_central_po(bad)
