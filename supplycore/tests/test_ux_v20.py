"""UX vòng 20–21. bench --site <site> run-tests --module supplycore.tests.test_ux_v20"""

import frappe
from frappe.tests.utils import FrappeTestCase

from supplycore.api import approval as api
from supplycore.tests import test_f15_award_decision as f15
from supplycore.utils import approval as eng
from supplycore.utils import tender as t


def _mr_item():
    from supplycore.supplycore.doctype.sc_material_request.sc_material_request import SCMaterialRequest
    for i in frappe.get_all("SC Item", filters={"disabled": 0}, pluck="name", limit=200):
        if SCMaterialRequest._item_has_supplier(i):
            return [i]
    return []


def _dr(qty=2, approved=None):
    # vật tư + kho còn tồn đủ (dữ liệu tester trên site local thay đổi liên tục)
    row = frappe.db.sql("""SELECT sle.item, sle.warehouse FROM `tabSC Stock Ledger Entry` sle
        JOIN `tabSC Item` i ON i.name = sle.item AND i.disabled = 0
        JOIN `tabSC Warehouse` w ON w.name = sle.warehouse AND w.is_group = 0 AND w.sc_is_usable = 1
        WHERE sle.is_cancelled = 0 GROUP BY sle.item, sle.warehouse HAVING SUM(sle.qty_change) >= %s
        ORDER BY SUM(sle.qty_change) DESC LIMIT 1""", (max(qty, 10),), as_dict=True)
    if row:
        item = frappe._dict(name=row[0].item, uom=frappe.db.get_value("SC Item", row[0].item, "uom"))
        wh = row[0].warehouse
    else:
        item = frappe.get_all("SC Item", filters={"disabled": 0}, fields=["name", "uom"], limit=1)[0]
        wh = frappe.get_all("SC Warehouse", filters={"is_group": 0, "sc_is_usable": 1}, pluck="name", limit=1)[0]
    dept = frappe.get_all("SC Department", pluck="name", limit=1)[0]
    return frappe.get_doc({"doctype": "SC Dispensing Request", "department": dept, "from_warehouse": wh,
                           "purpose": "Routine", "request_date": frappe.utils.today(),
                           "items": [{"item": item.name, "uom": item.uom, "requested_qty": qty,
                                      "approved_qty": approved}]})


class TestUxV20(FrappeTestCase):
    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    def test_v20_01_material_request_can_submit_for_approval(self):
        """Yêu cầu vật tư nháp có nút Trình duyệt; trình duyệt = gửi phiếu, chuyển Chờ duyệt / duyệt theo quy tắc."""
        item = _mr_item()
        wh = frappe.get_all("SC Warehouse", filters={"is_group": 0, "sc_is_usable": 1}, pluck="name", limit=1)[0]
        mr = frappe.get_doc({"doctype": "SC Material Request", "request_type": "Purchase", "warehouse": wh,
                             "transaction_date": frappe.utils.today(), "schedule_date": frappe.utils.add_days(frappe.utils.today(), 5),
                             "items": [{"item": item[0], "qty": 10, "estimated_unit_cost": 1000}]}).insert()
        self.assertTrue(eng.summary(mr)["can_submit_for_approval"])
        # Ngày cần từng dòng theo đầu phiếu
        self.assertEqual(str(mr.items[0].schedule_date), str(mr.schedule_date))
        info = api.submit_for_approval("SC Material Request", mr.name)
        self.assertEqual(frappe.db.get_value("SC Material Request", mr.name, "docstatus"), 1)
        self.assertIn(info["status"], ("Chờ duyệt", "Đã duyệt"))

    def test_v20_07_mr_line_date_before_request_date(self):
        item = _mr_item()
        mr = frappe.get_doc({"doctype": "SC Material Request", "request_type": "Purchase",
                             "transaction_date": frappe.utils.today(), "schedule_date": frappe.utils.add_days(frappe.utils.today(), 5),
                             "items": [{"item": item[0], "qty": 1, "estimated_unit_cost": 1000,
                                        "schedule_date": frappe.utils.add_days(frappe.utils.today(), -3)}]})
        self.assertRaisesRegex(frappe.ValidationError, "trước ngày yêu cầu", mr.insert)

    def test_v20_02_dispensing_request_goes_through_approval(self):
        dr = _dr()
        dr.insert()
        self.assertEqual(dr.approval_status, "Nháp")
        rule = eng.find_rule(dr)
        self.assertTrue(rule)
        self.assertEqual(eng.start(dr), "Chờ duyệt")
        dr.reload()
        ok, _b, reason = eng.check_can_approve(dr, user=dr.owner if dr.owner != "Administrator" else "test.ward@sc.local")
        self.assertFalse(ok)

    def test_v20_02_approved_qty_not_above_requested(self):
        dr = _dr(qty=2, approved=10)
        self.assertRaisesRegex(frappe.ValidationError, "lớn hơn SL yêu cầu", dr.insert)

    def test_v20_04_cancel_resolves_alerts(self):
        dr = _dr()
        dr.insert()
        a = frappe.get_doc({"doctype": "SC Alert", "alert_type": "approval_overdue", "severity": "Warning",
                            "alert_date": frappe.utils.now(), "title": "_t ux20", "reference_doctype": dr.doctype,
                            "reference_name": dr.name}).insert(ignore_permissions=True)
        from supplycore.utils.alerts_cleanup import resolve_for_doc
        resolve_for_doc(dr, "on_cancel")
        self.assertEqual(frappe.db.get_value("SC Alert", a.name, "resolved"), 1)


class TestUxV21(FrappeTestCase):
    setUp = f15.TestF15AwardDecision.setUp
    tearDown = f15.TestF15AwardDecision.tearDown

    def _draft_plan_pkg(self):
        plan = frappe.get_doc({"doctype": "SC Tender Plan", "plan_name": "_T UX21", "fiscal_year": 2027,
                               "funding_source": "Quỹ BHYT", "total_value": 1_000_000_000}).insert()
        i = self.items[0]
        pkg = frappe.get_doc({"doctype": "SC Tender Package", "tender_plan": plan.name, "package_code": "G01",
                              "package_name": "Gói UX21", "option_pct": 0, "duration_months": 12,
                              "lots": [{"lot_no": "1", "item": i.name, "uom": i.uom, "qty": 10, "est_rate": 50000,
                                        "price_basis": "Khác"}]}).insert()
        return plan, pkg

    def test_v21_01_package_locked_while_plan_pending(self):
        plan, pkg = self._draft_plan_pkg()
        frappe.db.set_value("SC Tender Plan", plan.name, "approval_status", "Chờ duyệt")
        pkg.reload()
        pkg.lots[0].qty = 12
        self.assertRaisesRegex(frappe.ValidationError, "đang trình duyệt", pkg.save)
        new = frappe.get_doc({"doctype": "SC Tender Package", "tender_plan": plan.name, "package_code": "G02",
                              "package_name": "Gói thêm", "lots": []})
        new.flags.allow_empty = True
        self.assertRaisesRegex(frappe.ValidationError, "không thêm gói", new.insert)

    def test_v21_02_rejected_plan_package_editable(self):
        plan, pkg = self._draft_plan_pkg()
        frappe.db.set_value("SC Tender Plan", plan.name, "approval_status", "Từ chối")
        frappe.db.set_value("SC Tender Package", pkg.name, "status", t.EVALUATING)  # dữ liệu cũ lệch trạng thái
        pkg.reload()
        pkg.lots[0].price_ref = "BG-01"
        pkg.lots[0].qty = 11
        pkg.save()
        self.assertEqual(pkg.lots[0].qty, 11)

    def test_v21_03_price_basis_message_names_missing_field(self):
        plan, pkg = self._draft_plan_pkg()
        gaps = t.lot_basis_gaps(pkg)
        self.assertTrue(gaps and "Số tham chiếu" in gaps[0])

    def test_v21_04_manager_cannot_change_roles(self):
        from supplycore.api import users

        frappe.set_user("test.manager@sc.local")
        self.assertRaises(frappe.PermissionError, users.update_user_roles, "test.manager@sc.local",
                          '["SupplyCore Executive"]')
        self.assertRaises(frappe.PermissionError, users.set_user_enabled, "test.ward@sc.local", 0)
