"""F14 — Kế hoạch lựa chọn nhà thầu. bench --site <site> run-tests --module supplycore.tests.test_f14_tender_plan"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from supplycore.utils import tender as t


class TestF14TenderPlan(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.set_single_value("SupplyCore Settings", "apply_procurement_law", 1)
        frappe.cache.delete_value("supplycore:settings")
        self.items = frappe.get_all("SC Item", filters={"disabled": 0, "is_discontinued": 0}, fields=["name", "uom", "item_group"],
                                    limit=3)

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        frappe.cache.delete_value("supplycore:settings")

    def _plan(self, total=5_000_000_000):
        return frappe.get_doc({"doctype": "SC Tender Plan", "plan_name": "_T KHLCNT", "fiscal_year": 2027,
                               "funding_source": "Quỹ BHYT", "total_value": total}).insert()

    def _pkg(self, plan, code, rate, qty=1000, basis="Báo giá", ref="BG-01"):
        it = self.items[0]
        return frappe.get_doc({"doctype": "SC Tender Package", "tender_plan": plan.name, "package_code": code,
                               "package_name": f"Gói {code}", "lots": [{"lot_no": "1", "item": it.name, "uom": it.uom, "qty": qty,
                                                                        "est_rate": rate, "price_basis": basis, "price_ref": ref}]}).insert()

    def test_ac01_packages_exceed_plan(self):
        plan = self._plan()
        self._pkg(plan, "G01", 3_000_000)  # 3 tỷ
        with self.assertRaises(frappe.ValidationError):
            self._pkg(plan, "G02", 2_500_000)  # +2,5 tỷ > 5 tỷ
        plan.reload()
        self.assertEqual(plan.packages_value, 3_000_000_000)
        self.assertEqual(len(plan.packages), 1)

    def test_ac02_from_procurement_plan(self):
        pp = frappe.get_doc({"doctype": "Procurement Plan", "plan_date": today(), "period_type": "Yearly", "from_date": today(),
                             "to_date": add_days(today(), 365), "required_by": add_days(today(), 30),
                             "warehouse": _purchase_wh(),  # UX-R7-G1-04: kế hoạch chỉ lập cho kho mua hàng
                             "budget_acknowledged": 1,
                             "items": [{"item_code": i.name, "uom": i.uom, "planned_qty": 100 * (k + 1), "estimated_unit_cost": 10000}
                                       for k, i in enumerate(self.items)]})
        pp.insert()
        pp.submit()
        name = t.make_from_procurement_plan(pp.name)
        plan = frappe.get_doc("SC Tender Plan", name)
        lots = [l for p in plan.packages for l in frappe.get_doc("SC Tender Package", p.package).lots]
        self.assertEqual(sorted(l.item for l in lots), sorted(i.name for i in self.items))
        self.assertEqual(sorted(l.qty for l in lots), [100, 200, 300])
        self.assertTrue(all(l.est_rate == 10000 for l in lots))
        self.assertEqual(plan.total_value, 600 * 10000)
        self.assertEqual(frappe.db.get_value("Procurement Plan", pp.name, "tender_plan"), plan.name)

    def test_ac03_lot_without_basis_blocked(self):
        plan = self._plan()
        self._pkg(plan, "G01", 1000, basis="", ref="")
        plan.reload()
        with self.assertRaises(frappe.ValidationError) as cm:
            plan.submit()
        self.assertIn("G01 phần 1", str(cm.exception))

    def test_submit_locks_packages(self):
        plan = self._plan()
        pkg = self._pkg(plan, "G01", 1000)
        plan.reload()
        plan.submit()  # Administrator bỏ qua bước duyệt
        pkg.reload()
        self.assertEqual(pkg.status, t.APPROVED_PKG)
        pkg.lots[0].qty = 5
        with self.assertRaises(frappe.ValidationError):  # BR04
            pkg.save()
        pkg.reload()
        with self.assertRaises(frappe.ValidationError):  # cần số QĐ
            pkg.advance(t.ISSUED, "IB2600001")
        frappe.db.set_value("SC Tender Plan", plan.name, "decision_no", "123/QĐ-BV")
        pkg.advance(t.ISSUED, "IB2600001")
        self.assertEqual(pkg.status, t.ISSUED)

    def test_br03_shortened_limit(self):
        frappe.db.set_single_value("SupplyCore Settings", "shortened_appointment_limit", 500_000_000)
        frappe.cache.delete_value("supplycore:settings")
        plan = self._plan()
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({"doctype": "SC Tender Package", "tender_plan": plan.name, "package_code": "G09", "package_name": "x",
                            "selection_method": t.SHORT, "lots": [{"lot_no": "1", "item": self.items[0].name, "qty": 1000,
                                                                    "est_rate": 600_000}]}).insert()

    def test_e2_partial_cancel(self):
        plan = self._plan()
        it = self.items
        pkg = frappe.get_doc({"doctype": "SC Tender Package", "tender_plan": plan.name, "package_code": "G01", "package_name": "Gói 1",
                              "lots": [{"lot_no": str(k + 1), "item": i.name, "qty": 10, "est_rate": 1000, "price_basis": "Báo giá",
                                        "price_ref": "BG"} for k, i in enumerate(it[:2])]}).insert()
        new = pkg.cancel_tender("Không có nhà thầu tham dự", ["2"])
        pkg.reload()
        self.assertEqual(pkg.package_value, 10_000)
        self.assertEqual(frappe.db.get_value("SC Tender Package", new, "status"), t.DRAFT_PKG)

    def test_e4_law_off_hidden(self):
        frappe.db.set_single_value("SupplyCore Settings", "apply_procurement_law", 0)
        frappe.cache.delete_value("supplycore:settings")
        with self.assertRaises(frappe.ValidationError):
            self._plan()


def _purchase_wh():
    from supplycore.m2_planning.reorder import is_purchase_warehouse
    return next((w for w in frappe.get_all("SC Warehouse", filters={"is_group": 0, "sc_warehouse_role": "Bình thường"},
                                            pluck="name", order_by="name") if is_purchase_warehouse(w)), None)
